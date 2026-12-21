"""
M-061: Unified money_ready_verdict() — wires DSR + PBO/CSCV + SPA into one per-class verdict.

Returns a per-asset-class readiness dict:
    {
        "COMMODITY": {
            "dsr_ok": True,
            "pbo_ok": True,
            "spa_ok": True,
            "n_ok": True,
            "n_resolved": 750,
            "verdict": "MONEY_READY",   # MONEY_READY | WATCH | NOT_READY | INSUFFICIENT_DATA
            "details": {...}
        },
        ...
    }

Verdicts:
    MONEY_READY     — all applicable gates pass (n_ok + at least dsr_ok or spa_ok)
    WATCH           — enough data, mixed signals (e.g. n_ok but pbo failed)
    NOT_READY       — enough data, edge not confirmed
    INSUFFICIENT_DATA — too few resolved picks for statistical testing

Usage:
    python alpha_engine/money_ready_verdict.py               # print report
    python alpha_engine/money_ready_verdict.py --json        # JSON output
    python alpha_engine/money_ready_verdict.py --class COMMODITY
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
# Repo root must be on sys.path before alpha_engine.* imports (script invocation).
for _p in (str(REPO_ROOT), str(Path(__file__).resolve().parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore[assignment]
    print("WARN: numpy unavailable; statistical gates degraded", file=sys.stderr)

# Every PF this module publishes carries its denominator and cost treatment
# (2026-11-20): CRYPTO was quoted as 0.26 / 0.83 / 1.31 from three populations
# and no reader could tell which was the class figure.
try:
    from alpha_engine.pf_basis import format_pf as _pf_label
except Exception:  # pragma: no cover - optional import
    def _pf_label(value, n=None, **_kw):
        return f"PF {value} (n={n})" if value is not None else f"PF n/a (n={n})"

# Lazy imports to avoid ModuleNotFoundError when ci_gate scripts import this
# module from a different sys.path context (e.g. GHA runners).
def _get_eagle_gates():
    from alpha_engine.eagle_gates import passes_recency_gate
    return passes_recency_gate

def _get_fundamental_macro_gates():
    from alpha_engine.fundamental_macro_gates import (
        passes_high_conviction_gate,
        passes_long_term_stability_gate,
    )
    return passes_high_conviction_gate, passes_long_term_stability_gate

# P1/#7 — Net-of-cost slippage / expectancy promotion gate.
# ENFORCED by default (2026-05-19, swarm-settled Q1 verdict): the net-of-slippage
# expectancy gate is now the real money-ready promotion gate — a negative
# expectancy hard-downgrades MONEY_READY -> NOT_READY. Set
# SLIPPAGE_PROMOTION_GATE_ENABLED=0 to disable. Monotone-conservative: only ever
# downgrades, never promotes.
_SLIPPAGE_GATE_ENABLED: bool = (
    os.environ.get("SLIPPAGE_PROMOTION_GATE_ENABLED", "1").strip().lower()
    in ("1", "true", "yes", "on")
)

# M-105 — ml_enhanced family quarantine for CRYPTO.
# Default shadow (OFF): stamps `_ml_enhanced_quarantine_recommend` on CRYPTO verdict.
# The ml_enhanced family has 112+ variants; only 4 have n>=20 for per-variant SPA.
# Aggregate PF=2.83 on surviving 281 picks is selection-biased (blocked bad actors).
# Set ML_ENHANCED_CRYPTO_QUARANTINE=1 to exclude the entire ml_enhanced family from
# CRYPTO money_ready_verdict until each variant passes per-variant SPA (n>=20).
# Downgrade effect: CRYPTO → NOT_READY (only 10 non-ml picks remaining).
# Needs operator go/no-go before enforcing — see MASTER_ACTION_PLAN M-105.
_ML_ENHANCED_CRYPTO_QUARANTINE: bool = (
    os.environ.get("ML_ENHANCED_CRYPTO_QUARANTINE", "0").strip().lower()
    in ("1", "true", "yes", "on")
)
# Prefix used to identify the ml_enhanced family
_ML_ENHANCED_PREFIX = "ml_enhanced_"

# I-3 — MDD ≤ 20% + CVaR tail-risk gate.
# Default shadow (OFF): stamps `_mdd_cvar_recommend` on verdicts that fail this gate.
# Hard lesson: 1 bad trade at rapid_fire → 69% MDD — positive Kelly does NOT protect
# against catastrophic runs. This gate downgrades MONEY_READY → NOT_READY when the
# class's resolved-pick equity curve has a rolling MDD > MDD_GATE_THRESHOLD or
# CVaR-95% tail loss > CVAR_GATE_THRESHOLD_PCT.
# Set MDD_GATE_ENFORCE=0 to disable.  Enforced by default since 2026-05-19.
# 3-engine swarm (DeepSeek/Mercury-2/Ring-2.6-1T) unanimous: enforce with per-class caps.
_MDD_GATE_ENFORCE: bool = (
    os.environ.get("MDD_GATE_ENFORCE", "1").strip().lower()
    in ("1", "true", "yes", "on")
)
MDD_GATE_THRESHOLD: float = 0.20   # 20% max drawdown per charter (default)
# Per-class MDD overrides: CTA-style trend-following funds have structurally higher
# drawdown profiles (SocGen CTA Index historical MDD: 30-50%).  COMMODITY=55% is the
# institutional CTA band ceiling; still acts as a meaningful guardrail vs 100% free-run.
MDD_GATE_THRESHOLD_BY_CLASS: dict[str, float] = {
    "COMMODITY": 0.55,   # CTA institutional norm; confirmed by 3-engine swarm 2026-05-19
}
CVAR_GATE_THRESHOLD_PCT: float = 10.0  # CVaR-95% must be < 10% absolute loss

CLOSED_PATH = REPO_ROOT / "alpha_engine/data/closed_picks.json"
DASHBOARD_PATH = REPO_ROOT / "audit_dashboard/data/dashboard_data.json"
GATES_PATH = REPO_ROOT / "audit_trail/quality_gates.py"

# ---------------------------------------------------------------------------
# Canonical row pipeline (2026-05-19, swarm-debated — deepseek/xai 3-round).
#
# The Money-Ready verdict MUST read the same deduped, policy-clean per-pick
# rows that feed audit_dashboard/data/pf_registry.json. Previously this file
# read closed_picks.json directly with its own strategy filter, producing a
# small non-representative subset (CRYPTO n=292, PF 2.61) that contradicted
# the canonical registry (CRYPTO n=1673, PF 1.21) — a live falsehood on the
# /audit Money-Ready surface (caught by tools/ci_gate_money_ready_vs_registry).
#
# build_pf_registry exposes the exact pipeline:
#   load_rows()        -> all SOURCE_FILES raw rows (wider than closed_picks)
#   classify_rows()    -> dedup re-emissions + drop flicker + closed-only
#   _is_policy_excluded-> Layer 1/2/3 exclusion (PERMANENTLY_KILLED,
#                         BLOCKED_SOURCE_SYSTEMS, PF_REGISTRY_POLICY_EXCLUDED,
#                         BLOCKED_DIRECTION_TRIPLES, BLOCKED_ASSET_STRATEGY_PAIRS).
# Layer 3 already applies the 119 BLOCKED_ASSET_STRATEGY_PAIRS, so this file's
# old per-class strategy filter was redundant and has been removed.
# build_pf_registry is imported lazily inside _load_picks() — a module-level
# import here triggers a circular import (build_pf_registry -> audit_trail
# -> ... chain). Lazy import runs after every module is fully initialized.
sys.path.insert(0, str(REPO_ROOT / "tools"))


def _canonical_pipeline():
    """Lazily import the build_pf_registry pipeline. Returns the 4-tuple of
    callables, or None if unavailable (caller falls back to the legacy loader)."""
    try:
        from build_pf_registry import (  # type: ignore
            load_rows, classify_rows, _is_policy_excluded, _asset_class,
        )
        return load_rows, classify_rows, _is_policy_excluded, _asset_class
    except Exception as exc:  # noqa: BLE001 — fail-open to the legacy loader
        print(f"WARN: build_pf_registry pipeline unavailable ({exc}); "
              f"money_ready_verdict falling back to closed_picks.json",
              file=sys.stderr)
        return None

# Tier-2 floors per PERFORMANCE_CHARTER.md
MIN_N_CLASS = 100         # minimum resolved picks for a class verdict (T2 charter n>=100; was 50)
MIN_WR = 0.55             # win-rate floor (default fallback only — all real asset
                          # classes now have an explicit lower per-class sanity
                          # floor in CLASS_WR_FLOORS below)
MIN_PF = 1.5              # profit-factor floor
DSR_THRESHOLD = 0.95      # DSR probability threshold
PBO_THRESHOLD = 0.55      # PBO ≤ threshold means edge likely real (low overfit prob)
# PBO/CSCV requires ≥5 strategies to have meaningful overfit detection power
# (Bailey et al., 2016 — with <5 strategies the stat is essentially random)
MIN_STRATEGIES_FOR_PBO = 5
SPA_ALPHA = 0.10          # family-wise alpha for SPA (looser than per-strategy 0.05)
MIN_N_STRATEGY = 20       # minimum per-strategy picks for SPA inclusion

# ENHANCEMENT_OVERALL #64 (2026-06-02): multiple-testing pre-gate.
# The repo tests ~dozens of strategy x class cells with no per-strategy
# multiplicity control before promotion — finding 1-2 "PF>1" sleeves at
# alpha=0.05 across that many cells is chance-level (EAGLE2 synthesis
# 2026-06-02). This gate runs a per-strategy one-sided test of mean pnl > 0
# and applies Benjamini-Hochberg FDR (+ reports Bonferroni) across the
# strategy family. If ZERO strategies survive FDR, the class edge is not
# multiplicity-robust and cannot be MONEY_READY.
# ENFORCED BY DEFAULT (2026-11-19): the gate was shadow-only, so a MONEY_READY
# verdict could be issued with zero multiplicity control while the docstring said
# otherwise. Set MONEY_READY_FDR_GATE=0 to go back to shadow mode (stamps
# `_fdr_recommend` only). Every existing consumer already reads the stamped
# recommendation, so turning it on can only downgrade, never promote.
FDR_Q = 0.10              # Benjamini-Hochberg false-discovery-rate level
_FDR_GATE_ENFORCE: bool = (
    os.environ.get("MONEY_READY_FDR_GATE", "1").strip().lower()
    in ("1", "true", "yes", "on")
)

# ENHANCEMENT_OVERALL #65 (2026-06-02): hard-reject single-source-artifact edge.
# The only 2 CRYPTO sleeves with PF>1 (crypto_liquidity_wick_reversal,
# atr_percentile_gate) are 100% single-source (pf_registry
# is_single_source_artifact). A class whose ENTIRE profitable edge rests on
# single-source strategies is a feed idiosyncrasy, not a class-level edge.
# This gate checks whether any *profitable* strategy (mean pnl>0, n>=
# MIN_N_STRATEGY) draws from >=2 source_systems. ENFORCED BY DEFAULT
# (2026-11-19): hard-downgrades MONEY_READY -> NOT_READY when every profitable
# sleeve is single-source. Set MONEY_READY_SINGLE_SOURCE_GATE=0 for shadow mode.
# The default flipped because the two sleeves that carried the CRYPTO "edge"
# were 100% single-source, i.e. the shipped default promoted feed idiosyncrasies.
_SINGLE_SOURCE_GATE_ENFORCE: bool = (
    os.environ.get("MONEY_READY_SINGLE_SOURCE_GATE", "1").strip().lower()
    in ("1", "true", "yes", "on")
)

# MEASUREMENT-LAYER P0 (2026-12-19): a MONEY_READY verdict must rest on
# forward-only resolutions. `forward_test_only` marks picks that were measured
# in the forward lane and never sized; until 2026-12-19 the resolver did not
# even persist the flag (alpha_engine/outcome_resolver.py UPSERT now writes it),
# and no gate consumed it. Counted over the same clean population as the sleeve
# query (WON/LOST, resolved_at present, no backfill_* resolver label), a class
# with fewer than MIN_N_CLASS forward-only rows cannot be MONEY_READY.
# Monotone-conservative and fail-open: None (DB unavailable / CI mode) never
# blocks; only an explicit False downgrades. Set
# MONEY_READY_FORWARD_ONLY_GATE=0 for shadow mode (stamps the fields only).
_FORWARD_ONLY_GATE_ENFORCE: bool = (
    os.environ.get("MONEY_READY_FORWARD_ONLY_GATE", "1").strip().lower()
    in ("1", "true", "yes", "on")
)
# M-070: a class whose resolved picks are dominated by ONE symbol is not a
# class-level edge — it is a single-name bet. When the top symbol exceeds this
# share of resolved picks, the verdict is capped at WATCH (cannot be
# MONEY_READY). The dashboard's own concentration disclosure WARNs at 0.70.
MAX_SYMBOL_CONCENTRATION = 0.60

# Per-class overrides for MAX_SYMBOL_CONCENTRATION.
# COMMODITY=0.85: CT=F promoted PROBATION→FULL (2026-05-18, n=77, WR=78%, PF=4.73).
# Genuine concentrated edge in a single elite futures contract is NOT a data problem.
# Threshold 0.85 retains protection against >85% single-name dominance while
# allowing a proven T1 symbol to represent the COMMODITY class at its current n.
# Review: lower back to 0.60 if CT=F WR drops below 60% on n>=20.
MAX_SYMBOL_CONCENTRATION_BY_CLASS: dict[str, float] = {
    "COMMODITY": 0.85,
}

# 2026-05-28 Tier-0 fix: also cap source_system concentration. The CRYPTO
# Smart-Picks 78.9% WR cell was driven by a single source (claude_gainer_st
# 91.7% of cohort) which then EXPIRED→WON mislabeled. CT=F COT pilot DSR=1.0
# was driven by `multi_asset_cot_positioning` over-emitting one CFTC release
# ~6× (falsified 2026-05-13). When a single source dominates the resolved
# sample, the DSR/SPA result reflects that source's idiosyncrasies, not a
# class-level edge — cap at WATCH to require source diversification before
# any MONEY_READY verdict.
# Ref: reports/ASSET_CLASS_EDGE_FIX_PLAN_2026-05-27.md action #3.
# 2026-05-28 Tier-1: the full set of asset classes /audit tracks. Every one
# must appear in money_ready_verdict.json even at n=0 (as INSUFFICIENT_DATA)
# so downstream consumers never assume a class is absent. Ref: action #9.
CANONICAL_ASSET_CLASSES = ("CRYPTO", "EQUITY", "COMMODITY", "ETF", "FOREX", "BOND", "FUTURES", "MUTUAL_FUND")


def _is_class_policy_frozen(asset_class: str) -> bool:
    """Return True if asset_class is in BLOCKED_ASSET_CLASSES from quality_gates.

    Used to stamp `policy_frozen=true` on the verdict so the dashboard can
    distinguish operator-imposed class freezes (lift via operator decision)
    from genuinely data-thin classes (lift via more picks). Both classes
    surface as INSUFFICIENT_DATA today which is misleading.
    """
    # Skip in CI mode: the import triggers audit_trail.__init__ which transitively
    # pulls in dashboard_generator (MySQL-heavy deps) and hangs on GHA runners.
    if _CI_MODE:
        return False
    try:
        from audit_trail.quality_gates import BLOCKED_ASSET_CLASSES
        return (asset_class or "").upper() in BLOCKED_ASSET_CLASSES
    except Exception:
        return False


MAX_SOURCE_CONCENTRATION = 0.40
MAX_SOURCE_CONCENTRATION_BY_CLASS: dict[str, float] = {
    # COMMODITY 0.60: CT=F edge is genuinely concentrated in one
    # source-system (cftc_socrata) by design; raise the ceiling here to
    # match the symbol-level COMMODITY exception. Still strict vs 1.0.
    "COMMODITY": 0.60,
}

# Per-class post-cost slippage estimates (bps, basis points)
SLIPPAGE_BPS: dict[str, float] = {
    "CRYPTO": 15.0,   # ~10-20bps taker
    "EQUITY": 10.0,   # market impact + spread
    "COMMODITY": 12.0,
    "ETF": 8.0,
    "FOREX": 5.0,     # tight spreads
    "BOND": 8.0,
    "MUTUAL_FUND": 8.0,
    "FUTURES": 10.0,
}
DEFAULT_SLIPPAGE_BPS: float = 10.0

# Per-class WR SANITY floor for _verdict() (2026-05-19, swarm-settled Q1 verdict).
# These are low gross statistical-validity SANITY floors — NOT the promotion gate.
# A hard 55% WR AND-term structurally under-ranked valid trend/carry sleeves that
# legitimately win <50% of the time (e.g. COMMODITY trend books). The real
# money-ready promotion gate is now the net-of-slippage EXPECTANCY gate
# (_SLIPPAGE_GATE_ENABLED, ENFORCED by default) — WR is demoted to a per-class
# sanity floor so a pathological low-WR book still cannot sneak through.
# COMMODITY/FOREX/FUTURES: 40% — trend/carry signature; WR<50% with PF>=1.5 is the
#   NORMAL payoff profile for CTAs / commodity trend-following (9/9 engine
#   consensus, reports/multi_engine_institutional_strategies_2026_05_19.md).
# ETF/BOND: 45%
# EQUITY: 52% (hedge-fund T2 floor per PERFORMANCE_CHARTER.md)
# CRYPTO: 50% (high-volume, lower margin strategies — compensated by PF threshold)
CLASS_WR_FLOORS: dict[str, float] = {
    "COMMODITY": 0.40,
    "FOREX": 0.40,
    "FUTURES": 0.40,
    "ETF": 0.45,
    "BOND": 0.45,
    "MUTUAL_FUND": 0.45,
    "EQUITY": 0.52,
    "CRYPTO": 0.50,
}
# Alias for backwards compat with older callers that referenced MIN_WR_BY_CLASS
MIN_WR_BY_CLASS = CLASS_WR_FLOORS
DEFAULT_WR_FLOOR: float = MIN_WR

# M-061a: DSR multiple-testing correction per asset class.
# nb_trials must reflect the actual number of independent strategies/systems
# tested per class.  nb_trials=1 applies zero correction and is statistically
# meaningless for real-money readiness.
# Values derived from live closed-picks source-system counts (2026-05-17).
# 2026-11-21: EQUITY / ETF / BOND / FUTURES were absent, so their DSR was
# SKIPPED (never passed) after the missing-baseline fix earlier the same day.
# The values below are measured, not assumed: the number of distinct strategy
# cells the class has been tested on in the canonical registry view
# `by_asset_class_strategy_policy_clean_net` (refresh + drift report:
# `python3 tools/dsr_trial_baseline_report.py --strict`). A baseline must be
# >= 2 (1 applies no correction) and <= the number of tested cells (more trials
# than were run over-deflates). MUTUAL_FUND has no tested cell, so it stays
# absent and its DSR stays explicitly skipped.
# The three original values predate that measurement and are LOWER bounds on the
# current search space (the registry now shows COMMODITY 9, CRYPTO 629, FOREX 18
# cells); they are left unchanged here because raising them would flip live
# verdicts and needs its own sign-off. The report tool prints the gap.
NB_TRIALS_BY_CLASS: dict[str, int] = {
    "COMMODITY": 3,   # 3 eligible source systems with >=20 picks (legacy lower bound)
    "CRYPTO": 14,     # per verdict JSON n_strategies_tested: 14 (legacy lower bound)
    "FOREX": 6,       # 6 eligible source systems with >=20 picks (legacy lower bound)
    "EQUITY": 19,     # measured 2026-11-21: 19 strategy cells
    "ETF": 12,        # measured 2026-11-21: 12 strategy cells
    "BOND": 2,        # measured 2026-11-21: 2 strategy cells
    "FUTURES": 3,     # measured 2026-11-21: 3 strategy cells
    "PENNY_STOCK": 2, # measured 2026-12-16: 2 strategy cells (penny_stock_picks n=87, institutional_picks_engine n=4)
    "MEME": 2,        # measured 2026-12-21: 2 strategy cells in the policy-unfiltered book
                      # (UNKNOWN n=10, academic_meme_momentum_squeeze n=1); no audit3 ledger cells.
                      # Without it the DSR gate skipped MEME entirely (test_dsr_trial_baselines
                      # failed MISSING on main, CI Tests run 50702659132).
}


# ---------------------------------------------------------------------------
# Data loading (shared with whites_reality_check.py, deflated_sharpe.py)
# ---------------------------------------------------------------------------

_CI_MODE: bool = False  # set by money_ready_verdict() when ci_mode=True.
# NOTE: In CI mode, PBO/SPA/FDR/single-source/bootstrap gates are all skipped
# (return ok=None).  Since _verdict() requires (pbo_ok or spa_ok) == True for
# MONEY_READY, CI verdicts are always NOT_READY/WATCH — the CI gate is a
# syntax/import/smoke test only, not a full verdict-vs-registry audit.


def _load_blocked(asset_class: str = "") -> set[str]:
    """Return set of blocked strategy names.

    Reads from:
    - BLOCKED_SOURCE_SYSTEMS / BLOCKED_STRATEGIES (global strategy blocks)
    - BLOCKED_ASSET_STRATEGY_PAIRS (per-class blocks, filtered by asset_class when given)
    - PF_REGISTRY_POLICY_EXCLUDED (data-accuracy exclusions: strategies already
      gate-blocked whose historical picks would distort PF/WR verdicts)

    Including BLOCKED_ASSET_STRATEGY_PAIRS prevents closed historical picks from
    killed strategies inflating gross_loss in per-class PF/WR calculations.
    """
    blocked: set[str] = set()
    if not GATES_PATH.exists():
        return blocked
    text = GATES_PATH.read_text(encoding="utf-8", errors="replace")

    # Pass 1: global blocks (BLOCKED_SOURCE_SYSTEMS, BLOCKED_STRATEGIES)
    in_block = False
    for line in text.splitlines():
        s = line.strip()
        if ("BLOCKED_SOURCE_SYSTEMS" in s or "BLOCKED_STRATEGIES" in s) and "=" in s:
            in_block = True
        elif in_block:
            if s.startswith("}"):
                in_block = False
                continue
            if s.startswith('"') or s.startswith("'"):
                name = s.split('"')[1] if '"' in s else s.split("'")[1]
                if name:
                    blocked.add(name)

    # Pass 2: BLOCKED_ASSET_STRATEGY_PAIRS — tuples of (asset_class, strategy)
    # Include strategies blocked for this specific asset class.
    in_pairs = False
    ac_upper = asset_class.upper() if asset_class else ""
    for line in text.splitlines():
        s = line.strip()
        if "BLOCKED_ASSET_STRATEGY_PAIRS" in s and "=" in s:
            in_pairs = True
        elif in_pairs:
            if s.startswith("}") or (s.startswith("]") and "BLOCKED" not in s):
                in_pairs = False
                continue
            # Match lines like: ("CRYPTO", "ml_enhanced_APEUSDT_1d_D_ensemble_stack"),
            if s.startswith("(") and ',' in s:
                parts = [p.strip().strip("\"'(),") for p in s.split(",")]
                if len(parts) >= 2:
                    pair_ac = parts[0].strip("(\"'")
                    pair_strat = parts[1].strip("\"')")
                    if pair_strat and (not ac_upper or pair_ac.upper() == ac_upper):
                        blocked.add(pair_strat)

    # Pass 3: PF_REGISTRY_POLICY_EXCLUDED — strategies whose historical picks are
    # data-accuracy exclusions (gate-blocked via BLOCKED_DIRECTION_TRIPLES for ALL
    # directions, but not in BLOCKED_ASSET_STRATEGY_PAIRS). Importing directly avoids
    # text parsing of the set literal.
    # Skip in CI mode: the import triggers audit_trail.__init__ which transitively
    # pulls in dashboard_generator (MySQL-heavy deps) and hangs on GHA runners.
    if not _CI_MODE:
        try:
            from audit_trail.quality_gates import PF_REGISTRY_POLICY_EXCLUDED
            for name in PF_REGISTRY_POLICY_EXCLUDED:
                blocked.add(str(name))
        except Exception:
            pass  # fail-open: never break verdict on import error

    return blocked


def _load_blocked_symbols() -> set[str]:
    """Return the set of blocked symbols from BLOCKED_SYMBOLS in quality_gates.py.

    Picks for these symbols are excluded from per-class PF/WR calculations
    even when the pick's strategy name is not in the strategy-level blocklists.
    """
    syms: set[str] = set()
    if not GATES_PATH.exists():
        return syms
    text = GATES_PATH.read_text(encoding="utf-8", errors="replace")
    in_block = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("BLOCKED_SYMBOLS") and "=" in s and "BY_CLASS" not in s and "PAIRS" not in s:
            if "{" in s:
                in_block = True
        elif in_block:
            if s.startswith("}"):
                in_block = False
                continue
            if s.startswith('"') or s.startswith("'"):
                sym = s.split('"')[1] if '"' in s else s.split("'")[1]
                if sym:
                    syms.add(sym)
    return syms


def _load_picks_legacy() -> list[dict]:
    """Legacy loader — closed_picks.json only. Kept as the fail-open fallback."""
    if not CLOSED_PATH.exists():
        return []
    return json.loads(CLOSED_PATH.read_text())


def _load_picks(*, ci_mode: bool = False) -> list[dict]:
    """Canonical pick loader — the deduped, policy-clean per-pick rows that
    feed pf_registry.json (by_asset_class_policy_clean_net).

    Falls back to the legacy closed_picks.json loader if the build_pf_registry
    pipeline is unavailable.

    ci_mode: when True, skip the build_pf_registry pipeline entirely and use
    the legacy closed_picks.json path.  This avoids importing
    audit_trail.dashboard_generator (which transitively pulls in MySQL-heavy
    deps) that hangs on GHA runners with no DB access.
    """
    if ci_mode:
        return _load_picks_legacy()
    pipeline = _canonical_pipeline()
    if pipeline is None:
        return _load_picks_legacy()
    _bpr_load_rows, _bpr_classify_rows, _bpr_is_policy_excluded, _bpr_asset_class = pipeline
    try:
        rows, _meta = _bpr_load_rows()
        res = _bpr_classify_rows(rows)
        kept_policy = [r for r in res["kept"] if not _bpr_is_policy_excluded(r)]
        # Normalize each row so the existing _class_stats / gate code consumes
        # it unchanged: `asset_class` to the registry-normalized class,
        # `pnl_pct` to the sanitized `_pnl_pct`, `status` so _resolved() keeps
        # every closed row (win/loss is recomputed NET downstream anyway).
        for r in kept_policy:
            r["asset_class"] = _bpr_asset_class(r)
            r["pnl_pct"] = r.get("_pnl_pct", r.get("pnl_pct"))
            r["status"] = "WON" if (r.get("pnl_pct") or 0) > 0 else "LOST"
        return kept_policy
    except Exception as exc:  # noqa: BLE001 — fail-open to legacy
        print(f"WARN: canonical pick pipeline failed ({exc}); "
              f"falling back to closed_picks.json", file=sys.stderr)
        return _load_picks_legacy()


PF_REGISTRY_PATH = REPO_ROOT / "audit_dashboard/data/pf_registry.json"
AUDIT3_LEDGER_PATH = REPO_ROOT / "audit_dashboard/data/audit3_ledger.json"


# Sleeve plausibility guard (2026-11-16 audit). A profit factor this high on a
# small cohort is almost always a resolution artifact rather than edge: the
# registry carried "ADX Trend Confirmation" at PF 56.7 (BTCUSDT 91 wins / 0
# losses) and the resolver ledger carried "GainerPredictor1hStrategy" at PF 120
# (48/49 wins, all AVAXUSDT). Both reached the top of the Money-Ready sleeve
# list as if actionable. Flag them as policy_blocked so the UI can never
# promote them, and rank non-blocked sleeves first.
_PF_IMPLAUSIBLE = 5.0
_PLAUSIBLE_MIN_N = 100
# A >=95% win rate on a directional trade is a labeling signature (TP-first or
# untouched-SL fills), not an edge, regardless of cohort size. The resolver
# sleeve path below hardcodes is_single_source=False, so it needs this guard
# independently of the registry's single-source flag.
_WR_IMPLAUSIBLE_PCT = 95.0
_WR_PLAUSIBLE_MIN_N = 1000


def _is_implausible(n: int, pf: float, wr: float) -> bool:
    """True when PF/WR is too extreme for the cohort size to be credible."""
    if pf > _PF_IMPLAUSIBLE and n < _PLAUSIBLE_MIN_N:
        return True
    return wr >= _WR_IMPLAUSIBLE_PCT and n < _WR_PLAUSIBLE_MIN_N


def _top_money_ready_sleeves(reg: dict, asset_class: str, min_n: int = 30) -> list[dict]:
    """T2+ individual sleeves from strategy-level policy-clean net.

    Surfaces actionable per-strategy candidates even when the aggregate class
    verdict is still NOT_READY / INSUFFICIENT_DATA.
    """
    rows = reg.get("by_asset_class_strategy_policy_clean_net", [])
    if not rows:
        return []
    ac = asset_class.upper()
    sleeves: list[dict] = []
    for r in rows:
        if str(r.get("asset_class", "")).upper() != ac:
            continue
        n = int(r.get("n", 0) or 0)
        wr = float(r.get("win_rate_pct", 0) or 0)
        pf_raw = r.get("profit_factor")
        pf = float(pf_raw) if pf_raw is not None else 0.0
        single = bool(r.get("is_single_source_artifact", False))
        implausible = _is_implausible(n, pf, wr)
        if n >= min_n and wr >= 50.0 and pf >= 1.5:
            note_parts = []
            if single:
                note_parts.append("single-source")
            if implausible:
                note_parts.append("implausible-stats")
            sleeves.append({
                "strategy": r.get("strategy", "unknown"),
                "n": n,
                "wr": round(wr, 2),
                "pf": round(pf, 4),
                "is_single_source": single,
                "implausible_pf": implausible,
                "source": "policy_clean",
                "policy_blocked": single or implausible,
                "note": r.get("note", "") or "; ".join(note_parts),
            })
    sleeves.sort(key=lambda s: (s["policy_blocked"], -s["pf"]))
    return sleeves[:5]


def _top_sleeves_from_outcomes(asset_class: str, min_n: int = 30) -> list[dict]:
    """T2+ sleeves from resolver-grade at_pick_outcomes (WON+LOST only).

    Surfaces sleeves proven in MySQL but absent from pf_registry closed_picks
    ingest (e.g. MeanReversionBB). Fail-open on DB errors.
    """
    ac = asset_class.upper()
    try:
        import pymysql
        from tools.db_env import get_stocks_creds

        creds = {
            k: v for k, v in get_stocks_creds().items()
            if k not in ("cursorclass", "connect_timeout")
        }
        conn = pymysql.connect(
            **creds, connect_timeout=10, cursorclass=pymysql.cursors.DictCursor,
        )
        cur = conn.cursor()
        # Intrabar-truth COALESCE: at_pick_outcomes.pnl_pct is the CANONICAL
        # resolver value, which mislabels first-touch (it tags ~58% of CRYPTO
        # TIME_EXIT as SL_HIT and produces single-snapshot WR/PF artifacts).
        # Where reresolve_intrabar wrote an *unambiguous* intrabar_pnl_pct to
        # trading_picks (joined on trading_picks.id = at_pick_outcomes.pick_id;
        # 3215/9874 WON-LOST rows covered, 616 clean win/loss flips measured
        # 2026-06-09), prefer the intrabar value. Ambiguous SL-first ties
        # (intrabar_ambiguous=1, 10 rows) fall back to canonical. Net effect is
        # conservative: it deflated prediction_market_consensus PF 13.2->2.0,
        # ml_enhanced_DYDXUSDT_15m 8.87->1.91, and surfaced DYDXUSDT 0.13->1.67.
        cur.execute(
            """
            SELECT strategy,
                   COUNT(*) AS n,
                   SUM(CASE WHEN eff_pnl > 0 THEN 1 ELSE 0 END) AS wins,
                   SUM(CASE WHEN eff_pnl > 0 THEN eff_pnl ELSE 0 END) AS gw,
                   SUM(CASE WHEN eff_pnl < 0 THEN ABS(eff_pnl) ELSE 0 END) AS gl
            FROM (
                SELECT apo.strategy AS strategy,
                       COALESCE(
                         CASE WHEN tp.intrabar_ambiguous = 0 THEN tp.intrabar_pnl_pct END,
                         apo.pnl_pct
                       ) AS eff_pnl
                FROM at_pick_outcomes apo
                LEFT JOIN trading_picks tp ON tp.id = apo.pick_id
                WHERE apo.asset_class = %s
                  AND apo.status IN ('WON', 'LOST')
                  AND apo.pnl_pct IS NOT NULL
                  -- BACKFILL QUARANTINE (2026-12-19): same rule as
                  -- tools/build_pf_registry.py (2026-06-06). Retroactive backfill_*
                  -- resolver labels were never validated against live price and
                  -- the same rows yield a 4-6x PF spread by resolver version, so
                  -- including them launders measurement artifacts into a
                  -- money-ready verdict. Measured 2026-12-19 on live
                  -- at_pick_outcomes: 7,669 of 36,388 resolved WON/LOST rows
                  -- (21.1%) carry a backfill_* label or a NULL resolved_at.
                  AND apo.resolved_at IS NOT NULL
                  AND (apo.resolver_version IS NULL OR apo.resolver_version NOT LIKE 'backfill%%')
            ) z
            GROUP BY strategy
            HAVING n >= %s
            """,
            (ac, min_n),
        )
        rows = cur.fetchall()
        conn.close()
    except Exception:
        return []

    blocked = _load_blocked(ac)
    _OUTCOMES_ARTIFACT_STRATEGIES = frozenset({
        "prediction_market_consensus",  # backfill WR≈0% artifact
        "hs_lb_None",  # BLOCKED_SOURCE_SYSTEMS
    })
    sleeves: list[dict] = []
    for r in rows:
        strat = str(r.get("strategy") or "unknown")
        if strat in _OUTCOMES_ARTIFACT_STRATEGIES:
            continue
        if ac == "CRYPTO" and strat.startswith("ml_enhanced"):
            continue  # M-105 family — per-variant SPA required before promotion
        n = int(r.get("n", 0) or 0)
        wins = int(r.get("wins", 0) or 0)
        gl = float(r.get("gl") or 0)
        gw = float(r.get("gw") or 0)
        if gl <= 0:
            continue
        wr = wins / n * 100.0
        pf = gw / gl
        if n < min_n or wr < 50.0 or pf < 1.5:
            continue
        implausible = _is_implausible(n, pf, wr)
        note_parts = ["resolver_grade"]
        if strat in blocked:
            note_parts.append("policy-blocked")
        if implausible:
            note_parts.append("implausible-stats")
        if strat.startswith("ml_enhanced") and ac == "CRYPTO":
            note_parts.append("ml_enhanced-family")
        sleeves.append({
            "strategy": strat,
            "n": n,
            "wr": round(wr, 2),
            "pf": round(pf, 4),
            "is_single_source": False,
            "implausible_pf": implausible,
            "source": "resolver_grade",
            "policy_blocked": (strat in blocked) or implausible,
            "note": "; ".join(note_parts),
        })
    sleeves.sort(key=lambda s: (s["policy_blocked"], -s["pf"]))
    return sleeves[:5]


def _forward_only_census(asset_class: str) -> dict | None:
    """Count clean at_pick_outcomes rows and how many are forward-only.

    Same clean population as the sleeve query above (WON/LOST, pnl present,
    resolved_at present, no backfill_* resolver label) so the forward-only
    count can never be inflated by quarantined rows. Returns
    {"n_clean": int, "n_forward": int} or None on any DB error (fail-open:
    callers treat None as "unknown", which never blocks a verdict).
    """
    ac = asset_class.upper()
    try:
        import pymysql
        from tools.db_env import get_stocks_creds

        creds = {
            k: v for k, v in get_stocks_creds().items()
            if k not in ("cursorclass", "connect_timeout")
        }
        conn = pymysql.connect(
            **creds, connect_timeout=10, cursorclass=pymysql.cursors.DictCursor,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*) AS n_clean,
                           SUM(CASE WHEN COALESCE(apo.forward_test_only, 0) = 1
                                    THEN 1 ELSE 0 END) AS n_forward
                    FROM at_pick_outcomes apo
                    WHERE apo.asset_class = %s
                      AND apo.status IN ('WON', 'LOST')
                      AND apo.pnl_pct IS NOT NULL
                      AND apo.resolved_at IS NOT NULL
                      AND (apo.resolver_version IS NULL
                           OR apo.resolver_version NOT LIKE 'backfill%%')
                    """,
                    (ac,),
                )
                row = cur.fetchone() or {}
        finally:
            conn.close()
    except Exception:
        return None
    return {
        "n_clean": int(row.get("n_clean") or 0),
        "n_forward": int(row.get("n_forward") or 0),
    }


def _merge_top_sleeves(
    registry_sleeves: list[dict], outcome_sleeves: list[dict],
) -> list[dict]:
    """Merge pf_registry and resolver-grade sleeves; registry wins on name clash."""
    seen = {s.get("strategy") for s in registry_sleeves}
    merged = list(registry_sleeves)
    for s in outcome_sleeves:
        if s.get("strategy") not in seen:
            merged.append(s)
            seen.add(s.get("strategy"))
    merged.sort(
        key=lambda x: (
            x.get("policy_blocked", False),
            x.get("implausible_pf", False),
            -x.get("pf", 0),
        ),
    )
    return merged[:5]


_AUDIT3_CELL_INDEX: dict[str, dict[tuple[str, str], str]] | None = None


def _audit3_cell_index(ledger_path: Path | None = None) -> dict[tuple[str, str], str]:
    """(asset_class, strategy) -> tribunal verdict from the audit3 ledger.

    The /audit3 tribunal is the only surface that scores sleeves with DSR,
    FDR multiplicity, cost stress and split-half stability. Fail-open: a
    missing/corrupt ledger returns {} and sleeves are marked NOT_SCORED.
    """
    global _AUDIT3_CELL_INDEX
    path = ledger_path or AUDIT3_LEDGER_PATH
    cache_key = str(path)
    if _AUDIT3_CELL_INDEX is not None and cache_key in _AUDIT3_CELL_INDEX:
        return _AUDIT3_CELL_INDEX[cache_key]
    index: dict[tuple[str, str], str] = {}
    try:
        with open(path, encoding="utf-8") as f:
            ledger = json.load(f)
        for cell in ledger.get("cells") or []:
            ac = str(cell.get("asset_class") or "").upper()
            strat = str(cell.get("strategy") or "")
            verdict = str(cell.get("verdict") or "")
            if not (ac and strat and verdict):
                continue
            prev = index.get((ac, strat))
            # Keep the strongest claim per (class, strategy) across directions
            # so a LONG CANDIDATE is not hidden by a SHORT INSUFFICIENT_N.
            rank = {"PROVEN_T2": 5, "CANDIDATE": 4, "WEAK": 3, "KILL": 2,
                    "INSUFFICIENT_N": 1}
            if prev is None or rank.get(verdict, 0) > rank.get(prev, 0):
                index[(ac, strat)] = verdict
    except Exception:
        index = {}
    if _AUDIT3_CELL_INDEX is None:
        _AUDIT3_CELL_INDEX = {}
    _AUDIT3_CELL_INDEX[cache_key] = index
    return index


def _audit3_cross_mark(
    sleeves: list[dict], asset_class: str, ledger_path: Path | None = None,
) -> list[dict]:
    """Stamp each sleeve with the audit3 tribunal's independent verdict.

    Root cause this fixes (2026-11-19): resolver-grade sleeves are selected
    post-hoc from MySQL at_pick_outcomes with a WR>=50 & PF>=1.5 filter over
    ~277 strategies — survivorship display with no multiplicity correction.
    Several headline sleeves (Multi-Timeframe Trend Alignment PF 11.8,
    AuditEnsemble PF 10.1) never appear in the audit3 payload at all, so
    nothing independent ever scored them. A sleeve is only
    `tribunal_corroborated` when audit3 rates it PROVEN_T2 or CANDIDATE.
    """
    index = _audit3_cell_index(ledger_path)
    ac = asset_class.upper()
    for s in sleeves:
        verdict = index.get((ac, str(s.get("strategy") or ""))) or "NOT_SCORED"
        s["audit3_verdict"] = verdict
        s["tribunal_corroborated"] = verdict in ("PROVEN_T2", "CANDIDATE")
        note = s.get("note") or ""
        tag = f"audit3:{verdict}"
        if tag not in note:
            s["note"] = f"{note}; {tag}" if note else tag
    return sleeves


def _load_dashboard_health() -> dict[str, dict]:
    """Per-class n/wr/pf used as a display fallback when a class has fewer
    than MIN_N_CLASS resolved picks.

    Reads the CANONICAL pf_registry (by_asset_class_policy_clean_net) so the
    fallback is consistent with the verdict-grade ledger — NOT the /audit
    dashboard tiles, which can be inflated (2026-05-19, swarm-debated: the
    Money-Ready surface must read one source of truth). Falls back to
    dashboard_data.json::asset_class_health only if pf_registry is missing.
    """
    if PF_REGISTRY_PATH.exists():
        try:
            reg = json.loads(PF_REGISTRY_PATH.read_text())
            canon_key = reg.get("canonical_view", "by_asset_class_policy_clean_net")
            rows = reg.get(canon_key) or []
            out: dict[str, dict] = {}
            for r in rows:
                if not isinstance(r, dict) or "asset_class" not in r:
                    continue
                out[str(r["asset_class"]).upper()] = {
                    "n": r.get("n", 0),
                    "win_rate": r.get("win_rate_pct") or 0,
                    "pf": r.get("profit_factor") or 0,
                    # Q2 (2026-05-19): class-level max drawdown persisted in
                    # pf_registry.json (fraction). None on older registries.
                    "max_drawdown_pct": r.get("max_drawdown_pct"),
                    "_health_source": "pf_registry",
                }
            if out:
                return out
        except Exception:
            pass
    # Legacy fallback — only if pf_registry is unavailable.
    if not DASHBOARD_PATH.exists():
        return {}
    try:
        dd = json.loads(DASHBOARD_PATH.read_text())
        return dd.get("performance", {}).get("asset_class_health", {})
    except Exception:
        return {}


def _resolved(picks: list[dict]) -> list[dict]:
    """Closed rows with sign-coherent status vs pnl (drops resolver mislabels)."""
    out: list[dict] = []
    for p in picks:
        st = str(p.get("status", "")).upper()
        if st not in ("WON", "LOST"):
            continue
        try:
            pnl = float(p.get("pnl_pct") or 0)
        except (TypeError, ValueError):
            continue
        if st == "WON" and pnl <= 0:
            continue
        if st == "LOST" and pnl >= 0:
            continue
        out.append(p)
    return out


# ---------------------------------------------------------------------------
# Per-class aggregation
# ---------------------------------------------------------------------------

def _net_pnl(pick: dict) -> float:
    """Per-pick NET return = gross pnl_pct minus per-class round-trip slippage.

    M-069 (2026-05-17): a function named `money_ready_verdict` MUST judge
    edge net of execution cost — the charter_slippage rationale is exactly
    that the "REAL gross" verdict can survive while the "real money" verdict
    does not (a 7bp gross COMMODITY win is a net loss after the 12bp
    round-trip). `deduct_slippage` is the M-069-corrected fraction-unit
    deduction. Fail SAFE: if the import is unavailable, deduct the widest
    charter round-trip (12bp) rather than falling back to gross.
    """
    gross = float(pick.get("pnl_pct") or 0)
    try:
        from alpha_engine.charter_slippage import deduct_slippage
        return deduct_slippage(gross, pick.get("asset_class"))
    except Exception:
        # Fail SAFE (2026-11-16 audit): an unavailable slippage model must never
        # silently promote a gross-only verdict. Deduct the widest round-trip in
        # the charter table (COMMODITY 6bp one-way -> 12bp round-trip = 0.0012).
        print(
            "WARN: charter_slippage unavailable; applying conservative "
            "12bp round-trip deduction",
            file=sys.stderr,
        )
        return gross - 0.0012


def _class_stats(picks: list[dict]) -> dict[str, dict]:
    # Picks arrive deduped + policy-clean from _load_picks() (the canonical
    # build_pf_registry pipeline). The strategy filtering below is therefore a
    # redundant no-op on the canonical path — kept only as defense-in-depth for
    # the legacy fail-open path (closed_picks.json). NOTE: blocked-symbol
    # filtering was REMOVED here (2026-05-19) — pf_registry's policy-clean view
    # excludes by strategy/source, never by symbol, so a symbol filter here put
    # money_ready's CRYPTO n below the canonical registry n (1365 vs 1673).
    global_blocked = _load_blocked()
    by_class: dict[str, list[dict]] = defaultdict(list)
    for p in _resolved(picks):
        strat = p.get("strategy") or p.get("source_system") or ""
        ac = str(p.get("asset_class") or "UNKNOWN").upper()
        if strat in global_blocked:
            continue
        by_class[ac].append(p)

    # Second pass: filter per-class blocks from BLOCKED_ASSET_STRATEGY_PAIRS
    class_blocked: dict[str, set[str]] = {}
    filtered_by_class: dict[str, list[dict]] = defaultdict(list)
    for ac, ps in by_class.items():
        if ac not in class_blocked:
            class_blocked[ac] = _load_blocked(asset_class=ac)
        for p in ps:
            strat = p.get("strategy") or p.get("source_system") or ""
            if strat not in class_blocked[ac]:
                filtered_by_class[ac].append(p)
    by_class = filtered_by_class

    # M-105: ml_enhanced family quarantine for CRYPTO.
    # When ML_ENHANCED_CRYPTO_QUARANTINE=1, exclude all ml_enhanced_* picks from
    # CRYPTO verdict (shadow mode: count excluded picks and stamp on verdict).
    _ml_enhanced_quarantine_n_by_class: dict[str, int] = {}
    if "CRYPTO" in by_class:
        ml_count = sum(
            1 for p in by_class["CRYPTO"]
            if (p.get("strategy") or p.get("source_system") or "").startswith(_ML_ENHANCED_PREFIX)
        )
        _ml_enhanced_quarantine_n_by_class["CRYPTO"] = ml_count
        if _ML_ENHANCED_CRYPTO_QUARANTINE:
            by_class["CRYPTO"] = [
                p for p in by_class["CRYPTO"]
                if not (p.get("strategy") or p.get("source_system") or "").startswith(_ML_ENHANCED_PREFIX)
            ]

    stats: dict[str, dict] = {}
    for ac, ps in by_class.items():
        n = len(ps)
        # M-069: judge win/loss by NET return (after slippage), not the stored
        # status field. A status=WON pick whose gross edge is below the
        # round-trip cost is a real-money LOSS — counting it as a win is how
        # the gross verdict overstates the edge (e.g. the CT=F COMMODITY leak:
        # ~7bp gross wins that are net-negative after the 12bp round-trip).
        nets = [_net_pnl(p) for p in ps]
        wins = sum(1 for v in nets if v > 0)
        wr = wins / n if n else 0.0
        gross_win = sum(v for v in nets if v > 0)
        gross_loss = abs(sum(v for v in nets if v < 0))
        pf = gross_win / gross_loss if gross_loss > 0 else float("inf")
        returns = nets
        # M-070: single-symbol concentration of the resolved sample.
        sym_counts: dict[str, int] = defaultdict(int)
        for p in ps:
            sym_counts[str(p.get("symbol") or "UNKNOWN")] += 1
        top_symbol, top_count = ("", 0)
        if sym_counts:
            top_symbol, top_count = max(sym_counts.items(), key=lambda kv: kv[1])
        top_symbol_share = (top_count / n) if n else 0.0
        # 2026-05-28 Tier-0: single-source concentration of the resolved sample.
        src_counts: dict[str, int] = defaultdict(int)
        for p in ps:
            src_counts[str(p.get("source_system") or "UNKNOWN")] += 1
        top_source, top_src_count = ("", 0)
        if src_counts:
            top_source, top_src_count = max(src_counts.items(), key=lambda kv: kv[1])
        top_source_share = (top_src_count / n) if n else 0.0
        win_vals = [v for v in nets if v > 0]
        loss_vals = [abs(v) for v in nets if v < 0]
        avg_win = sum(win_vals) / len(win_vals) if win_vals else 0.0
        avg_loss = sum(loss_vals) / len(loss_vals) if loss_vals else 0.0
        stats[ac] = {
            "n": n,
            "wr": round(wr, 4),
            # ENH#131 schema note: "wr" is a FRACTION (0.472); "wr_pct" is PERCENT (47.2) — matches pf_registry win_rate_pct units.
            "wr_pct": round(wr * 100, 2),
            "pf": round(pf, 4),
            "pf_n": n,
            "pf_basis": "net",
            "pf_label": _pf_label(pf, n, basis="net"),
            "returns": returns,
            "picks": ps,
            "top_symbol": top_symbol,
            "top_symbol_share": round(top_symbol_share, 4),
            "top_source": top_source,
            "top_source_share": round(top_source_share, 4),
            "avg_win": avg_win,
            "avg_loss": avg_loss,
            "_ml_enhanced_quarantine_n": _ml_enhanced_quarantine_n_by_class.get(ac, 0),
        }
    return stats


# ---------------------------------------------------------------------------
# Recency gate — ensures the class is still actively producing picks
# ---------------------------------------------------------------------------

def _recency_gate(ac_picks: list[dict]) -> dict[str, Any]:
    """Gate 0 (14-day) + Gate 0.5 (48-hour) recency check.

    Uses `closed_at` (most reliable for resolved picks) with fallbacks to
    `created_at` and `entry_date`. Returns ok=None when no date field is
    present in any pick — fail-open so this never blocks purely on missing
    schema; the dashboard surfaces it as UNKNOWN rather than FAIL.
    """
    from datetime import datetime, timezone, timedelta

    dates: list[datetime] = []
    for p in ac_picks:
        raw = (p.get("closed_at") or p.get("created_at")
               or p.get("entry_date") or p.get("timestamp"))
        if not raw:
            continue
        if isinstance(raw, datetime):
            dt = raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
        else:
            s = str(raw).strip()
            if not s or s in ("None", "null"):
                continue
            try:
                dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                continue
        dates.append(dt)

    if not dates:
        return {"ok": None, "note": "no date field found in picks", "most_recent": None,
                "days_since_last": None}

    now = datetime.now(timezone.utc)
    most_recent = max(dates)
    days_since = (now - most_recent).total_seconds() / 86400

    gate_14d = days_since <= 14
    gate_48h = days_since <= 2

    ok = gate_14d  # primary gate: at least one closed pick in last 14 days
    note_parts = []
    if not gate_14d:
        note_parts.append(f"no picks closed in last 14d (last={days_since:.1f}d ago)")
    elif not gate_48h:
        note_parts.append(f"no picks closed in last 48h (last={days_since:.1f}d ago)")

    return {
        "ok": ok,
        "gate_48h": gate_48h,
        "most_recent": most_recent.isoformat(),
        "days_since_last": round(days_since, 2),
        "note": "; ".join(note_parts) if note_parts else "ok",
    }


# ---------------------------------------------------------------------------
# Strict-JSON safety net (V2.1 P1, 2026-10-19)
# ---------------------------------------------------------------------------
def _json_safe(obj):
    """Recursively replace non-finite floats with None so the --as_json stdout
    artifact is always strict JSON.

    2026-10-19 incident: money_ready_verdict.json served HTTP 200 with four
    bare `"dsr_score": NaN` tokens. Python's json module accepts and EMITS NaN
    by default (so local tooling never noticed), but browser JSON.parse rejects
    it -- the Money Ready tab showed "No data available" despite a fresh
    timestamp. Using allow_nan=False alone would crash the generator
    mid-publish (artifact disappears); sanitizing FIRST keeps the artifact
    valid and renders unknowns as null per the measurement contract
    ("report null plus reason, not 999/infinity/proven").
    """
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    # np.float64 subclasses float; np.float32/np.longdouble are np.floating.
    if isinstance(obj, (float, np.floating)) and not np.isfinite(obj):
        return None
    return obj


# ---------------------------------------------------------------------------
# DSR gate (per-class aggregate — treat all class picks as one strategy)
# ---------------------------------------------------------------------------

# Classes already warned about a missing trial-count baseline (once per
# process, so a per-class loop does not repeat the same line six times).
_DSR_BASELINE_WARNED: set[str] = set()


def _dsr_gate(returns: list[float], asset_class: str = "") -> dict[str, Any]:
    # M-061a / P0.5 (2026-11-20): the class aggregate is not one trial. It is the
    # best of NB_TRIALS_BY_CLASS evaluated systems, and that count can only grow.
    _cls = str(asset_class or "").upper()
    _local_trials = NB_TRIALS_BY_CLASS.get(_cls)
    if _local_trials is None:
        # No recorded trial count for this class means no baseline to deflate
        # against. Before 2026-11-21 this lookup defaulted to 1, which applies
        # ZERO multiple-testing correction -- so EQUITY/ETF/BOND (no entry in
        # NB_TRIALS_BY_CLASS) published a confident-looking DSR that had never
        # been deflated, and the classes with no trial accounting were the ones
        # most likely to look clean. A missing baseline is not a pass.
        if _cls not in _DSR_BASELINE_WARNED:
            _DSR_BASELINE_WARNED.add(_cls)
            print(
                "[money_ready_verdict] WARNING: DSR gate SKIPPED for "
                f"{_cls or '(no asset_class)'} -- no n_trials baseline in "
                "NB_TRIALS_BY_CLASS. Add the class's real trial count to assess it.",
                file=sys.stderr,
            )
        return {
            "ok": None,
            "skipped": True,
            "note": (
                f"no n_trials baseline for {_cls or '(no asset_class)'} in "
                "NB_TRIALS_BY_CLASS -- DSR skipped (defaulting to nb_trials=1 "
                "would report an undeflated number as a pass)"
            ),
            "dsr_score": None,
            "nb_trials": None,
        }
    try:
        from alpha_engine.trial_counter import effective_n_trials
    except ImportError:
        try:
            sys.path.insert(0, str(REPO_ROOT / "alpha_engine"))
            from trial_counter import effective_n_trials
        except ImportError:
            def effective_n_trials(local, family="GLOBAL"):
                return max(int(local or 0), 1)
    nb_trials = effective_n_trials(_local_trials, family=_cls or "GLOBAL")

    try:
        try:
            from alpha_engine.deflated_sharpe import returns_stats, sharpe_variance, deflated_sharpe_ratio
        except ImportError:
            from deflated_sharpe import returns_stats, sharpe_variance, deflated_sharpe_ratio
    except ImportError:
        return {"ok": None, "note": "deflated_sharpe not importable", "dsr_score": None,
                "nb_trials": nb_trials}

    arr = np.array(returns, dtype=float)
    if len(arr) < 10:
        return {"ok": None, "note": f"n={len(arr)} too small for DSR", "dsr_score": None,
                "nb_trials": nb_trials}

    mu, sd = arr.mean(), arr.std()
    if sd == 0:
        return {"ok": False, "note": "zero variance returns", "dsr_score": 0.0,
                "nb_trials": nb_trials}

    sr = mu / sd * np.sqrt(252)  # annualised daily SR approximation
    stats = returns_stats(list(returns))
    horizon = len(arr)
    sr_var = sharpe_variance(sr, horizon, stats["skewness"], stats["kurtosis"])
    # nb_trials was hoisted above; the old code passed nb_trials=1 (zero correction).
    dsr = deflated_sharpe_ratio(
        estimated_sharpe=sr,
        sr_variance=sr_var,
        nb_trials=nb_trials,
        backtest_horizon=horizon,
        skew=stats["skewness"],
        kurtosis=stats["kurtosis"],
    )
    # NaN guard (2026-10-19, V2.1 P1): degenerate sr_variance/skew/kurtosis
    # inputs make deflated_sharpe_ratio return NaN, which json.dumps would
    # serialize as a bare NaN token that browsers reject (Money Ready tab
    # "No data available"). Contract: unknown evidence fails CLOSED -- null
    # score + reason, never NaN/Infinity.
    dsr_f = float(dsr)
    if not np.isfinite(dsr_f):
        return {
            "ok": None,
            "note": "deflated_sharpe non-finite (degenerate sr_variance/moments inputs)",
            "dsr_score": None,
            "nb_trials": nb_trials,
        }
    return {"ok": dsr_f >= DSR_THRESHOLD, "dsr_score": round(dsr_f, 4), "note": "",
            "nb_trials": nb_trials}


# ---------------------------------------------------------------------------
# PBO gate (per-class aggregate: build strategy columns from top strategies)
# ---------------------------------------------------------------------------

def _pbo_gate(picks: list[dict]) -> dict[str, Any]:
    try:
        from tools.pbo_cscv import compute_pbo
    except ImportError:
        try:
            sys.path.insert(0, str(REPO_ROOT / "tools"))
            from pbo_cscv import compute_pbo
        except ImportError:
            return {"ok": None, "note": "pbo_cscv not importable", "pbo": None}

    blocked = _load_blocked()
    by_strat: dict[str, list[float]] = defaultdict(list)
    for p in picks:
        strat = p.get("strategy") or p.get("source_system") or ""
        if not strat or strat in blocked:
            continue
        try:
            by_strat[strat].append(float(p.get("pnl_pct") or 0))
        except (TypeError, ValueError):
            pass

    eligible = {k: v for k, v in by_strat.items() if len(v) >= MIN_N_STRATEGY}
    if len(eligible) < 2:
        return {"ok": None, "note": f"need ≥2 strategies with n≥{MIN_N_STRATEGY}, got {len(eligible)}", "pbo": None}
    # PBO/CSCV has near-zero power with <MIN_STRATEGIES_FOR_PBO strategies
    if len(eligible) < MIN_STRATEGIES_FOR_PBO:
        return {
            "ok": None,
            "note": f"n_strategies={len(eligible)} < {MIN_STRATEGIES_FOR_PBO} — PBO statistically unreliable (N/A)",
            "pbo": None,
            "n_strategies": len(eligible),
        }

    T_max = max(len(v) for v in eligible.values())
    rng = np.random.default_rng(42)
    mat = np.zeros((T_max, len(eligible)))
    for j, (_, rets) in enumerate(eligible.items()):
        r = np.array(rets, dtype=float)
        if len(r) < T_max:
            idx = rng.integers(0, len(r), size=T_max)
            r = r[idx]
        mat[:, j] = r

    result = compute_pbo(mat)
    pbo = result.get("pbo")
    ok = (pbo is not None) and (pbo <= PBO_THRESHOLD)
    return {"ok": ok, "pbo": round(pbo, 4) if pbo is not None else None, "n_strategies": len(eligible), "note": result.get("note", "")}


# ---------------------------------------------------------------------------
# SPA gate (family-wise — delegates to whites_spa_test)
# ---------------------------------------------------------------------------

def _spa_gate(picks: list[dict]) -> dict[str, Any]:
    try:
        tools_dir = str(REPO_ROOT / "tools")
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        from whites_reality_check import whites_spa_test
    except ImportError:
        return {"ok": None, "note": "whites_reality_check not importable", "spa_p": None}

    blocked = _load_blocked()
    by_strat: dict[str, list[float]] = defaultdict(list)
    for p in picks:
        strat = p.get("strategy") or p.get("source_system") or ""
        if not strat or strat in blocked:
            continue
        try:
            by_strat[strat].append(float(p.get("pnl_pct") or 0))
        except (TypeError, ValueError):
            pass

    eligible = {k: v for k, v in by_strat.items() if len(v) >= MIN_N_STRATEGY}
    if not eligible:
        return {"ok": None, "note": f"no strategies with n≥{MIN_N_STRATEGY}", "spa_p": None, "n_spa_pass": 0}

    result = whites_spa_test(eligible, n_boot=500, alpha=SPA_ALPHA)
    spa_p = result.get("family_p_spa")
    ok = (spa_p is not None) and (spa_p <= SPA_ALPHA)
    return {
        "ok": ok,
        "spa_p": round(spa_p, 4) if spa_p is not None else None,
        "n_spa_pass": result.get("n_spa_pass", 0),
        "n_strategies_tested": result.get("n_strategies", 0),
        "note": "",
    }


def _one_sided_t_pvalue(pnls: list[float]) -> float | None:
    """One-sided p-value for H1: mean(pnl) > 0, normal approx of the t-stat.

    Returns None when the sample is too small or has zero variance.
    n>=MIN_N_STRATEGY (20) makes the normal approximation of Student-t adequate
    and keeps the gate dependency-free (no scipy)."""
    arr = [float(p) for p in pnls if p is not None]
    n = len(arr)
    if n < MIN_N_STRATEGY:
        return None
    mean = sum(arr) / n
    var = sum((x - mean) ** 2 for x in arr) / (n - 1)
    if var <= 0:
        # zero variance: all-positive mean is a (degenerate) certain win, all
        # non-positive is a certain non-win.
        return 0.0 if mean > 0 else 1.0
    t = mean / math.sqrt(var / n)
    # one-sided upper-tail p of standard normal = 0.5 * erfc(t / sqrt(2))
    return 0.5 * math.erfc(t / math.sqrt(2.0))


def _fdr_gate(picks: list[dict]) -> dict[str, Any]:
    """Per-strategy multiple-testing pre-gate (ENHANCEMENT_OVERALL #64).

    Tests each eligible strategy (n>=MIN_N_STRATEGY) for mean pnl > 0, then
    applies Benjamini-Hochberg FDR at FDR_Q across the strategy family. Also
    reports the Bonferroni survivor count. ok semantics match the other gates:
      True  — >=1 strategy survives FDR (class edge is multiplicity-robust)
      False — >=2 strategies tested but 0 survive (chance-level edge)
      None  — <2 testable strategies (fail-open; never blocks on its own)"""
    blocked = _load_blocked()
    by_strat: dict[str, list[float]] = defaultdict(list)
    for p in picks:
        strat = p.get("strategy") or p.get("source_system") or ""
        if not strat or strat in blocked:
            continue
        try:
            by_strat[strat].append(float(p.get("pnl_pct") or 0))
        except (TypeError, ValueError):
            pass

    pvals: list[tuple[str, float]] = []
    for strat, pnls in by_strat.items():
        pv = _one_sided_t_pvalue(pnls)
        if pv is not None:
            pvals.append((strat, pv))

    m = len(pvals)
    if m < 2:
        return {"ok": None, "n_tested": m, "n_fdr_pass": 0,
                "n_bonferroni_pass": 0, "min_p": None, "fdr_q": FDR_Q,
                "note": f"need >=2 testable strategies (n>={MIN_N_STRATEGY}), got {m}"}

    pvals.sort(key=lambda kv: kv[1])
    # Benjamini-Hochberg: largest k with p_(k) <= (k/m) * q  (k is 1-indexed)
    n_fdr_pass = 0
    for k, (_, pv) in enumerate(pvals, start=1):
        if pv <= (k / m) * FDR_Q:
            n_fdr_pass = k
    bonf_thresh = FDR_Q / m
    n_bonf_pass = sum(1 for _, pv in pvals if pv <= bonf_thresh)
    return {
        "ok": n_fdr_pass >= 1,
        "n_tested": m,
        "n_fdr_pass": n_fdr_pass,
        "n_bonferroni_pass": n_bonf_pass,
        "min_p": round(pvals[0][1], 5),
        "fdr_q": FDR_Q,
        "bonferroni_threshold": round(bonf_thresh, 6),
        "note": "",
    }


def _single_source_gate(picks: list[dict]) -> dict[str, Any]:
    """Reject class edge that rests entirely on single-source sleeves (#65).

    For each strategy with n>=MIN_N_STRATEGY, count distinct source_systems and
    its mean pnl. A *profitable* strategy (mean>0) is an 'artifact' when it
    draws from exactly one source_system. ok semantics:
      True  — >=1 profitable strategy is multi-source (real class-level edge)
      False — >=1 profitable strategy exists and ALL are single-source
      None  — no profitable strategy / insufficient data (fail-open)"""
    blocked = _load_blocked()
    by_strat_pnl: dict[str, list[float]] = defaultdict(list)
    by_strat_src: dict[str, set] = defaultdict(set)
    for p in picks:
        strat = p.get("strategy") or p.get("source_system") or ""
        if not strat or strat in blocked:
            continue
        try:
            by_strat_pnl[strat].append(float(p.get("pnl_pct") or 0))
        except (TypeError, ValueError):
            continue
        by_strat_src[strat].add(str(p.get("source_system") or "UNKNOWN"))

    profitable_single, profitable_multi = [], []
    for strat, pnls in by_strat_pnl.items():
        if len(pnls) < MIN_N_STRATEGY:
            continue
        if (sum(pnls) / len(pnls)) <= 0:
            continue
        if len(by_strat_src[strat]) <= 1:
            profitable_single.append(strat)
        else:
            profitable_multi.append(strat)

    n_prof = len(profitable_single) + len(profitable_multi)
    if n_prof == 0:
        return {"ok": None, "n_profitable": 0, "n_profitable_single_source": 0,
                "n_profitable_multi_source": 0,
                "note": f"no profitable strategy with n>={MIN_N_STRATEGY}"}
    ok = len(profitable_multi) >= 1
    return {
        "ok": ok,
        "n_profitable": n_prof,
        "n_profitable_single_source": len(profitable_single),
        "n_profitable_multi_source": len(profitable_multi),
        "single_source_strategies": sorted(profitable_single)[:10],
        "note": "" if ok else "all profitable sleeves are single-source (artifact edge)",
    }


# ---------------------------------------------------------------------------
# Verdict logic
# ---------------------------------------------------------------------------

# P1-A (2026-06-12): when intrabar n>=30, promotion gates use honest ledger.
# Set MONEY_READY_INTRABAR_TRUTH=0 to judge strictly on the policy-clean rows
# (used by unit tests, which must not be gated on a live artifact).
_INTRABAR_TRUTH_ENABLED: bool = (
    os.environ.get("MONEY_READY_INTRABAR_TRUTH", "1").strip().lower()
    in ("1", "true", "yes", "on")
)
MIN_INTRABAR_N_FOR_SIZING = 30


def _sizing_metrics_from_intrabar(
    policy_n: int,
    policy_wr: float,
    policy_pf: float,
    intrabar_truth: dict | None,
) -> tuple[int, float, float, str]:
    """Return (n, wr, pf, sizing_source) for verdict gates."""
    src = os.environ.get("MONEY_READY_SIZING_SOURCE", "intrabar").strip().lower()
    if src == "policy_clean":
        return policy_n, policy_wr, policy_pf, "policy_clean"
    ib = intrabar_truth or {}
    ib_n = int(ib.get("n") or 0)
    if ib_n >= MIN_INTRABAR_N_FOR_SIZING and ib.get("wr") is not None:
        ib_wr = float(ib["wr"])
        ib_pf = float(ib["pf"]) if ib.get("pf") is not None else policy_pf
        return ib_n, ib_wr, ib_pf, "intrabar_truth"
    if ib_n > 0:
        return policy_n, policy_wr, policy_pf, "insufficient_intrabar"
    return policy_n, policy_wr, policy_pf, "legacy_fallback"


def _verdict(n: int, wr: float, pf: float, dsr: dict, pbo: dict, spa: dict,
             asset_class: str = "", top_symbol_share: float = 0.0,
             top_source_share: float = 0.0,
             avg_win: float = 0.0, avg_loss: float = 0.0,
             published_pf: float | None = None,
             mdd_cvar_gate_ok: bool | None = None,
             fdr_gate_ok: bool | None = None,
             single_source_gate_ok: bool | None = None,
             forward_only_ok: bool | None = None,
             recency_ok: bool = True) -> str:
    def _watch_label() -> str:
        # 2026-11-20: WATCH means "near miss", and a book whose PUBLISHED
        # profit factor is below 1.0 is not a near miss - it loses money
        # gross. COMMODITY was rendered WATCH next to "PF 0.29" because the
        # gates were fed the intrabar sizing PF (1.0306) while the page
        # printed the policy-clean one (0.2897). The label must agree with
        # the number the reader sees.
        if published_pf is not None and published_pf < 1.0:
            return "NOT_READY"
        return "WATCH"

    n_ok = n >= MIN_N_CLASS
    if not n_ok:
        return "INSUFFICIENT_DATA"

    if not recency_ok:
        return "NOT_READY"

    wr_floor = MIN_WR_BY_CLASS.get(asset_class.upper(), MIN_WR)
    wr_ok = wr >= wr_floor
    pf_ok = pf >= MIN_PF

    dsr_ok = dsr.get("ok") is True
    pbo_ok = pbo.get("ok") is True
    spa_ok = spa.get("ok") is True

    if wr_ok and pf_ok and (dsr_ok or spa_ok) and (pbo_ok or spa_ok):
        # M-070: a class edge concentrated in one symbol is a single-name bet,
        # not a class-level edge — cannot be MONEY_READY. Downgrade to WATCH.
        _conc_cap = MAX_SYMBOL_CONCENTRATION_BY_CLASS.get(
            asset_class.upper(), MAX_SYMBOL_CONCENTRATION
        )
        if top_symbol_share > _conc_cap:
            return _watch_label()
        # 2026-05-28 Tier-0: source-concentration cap (mirrors symbol cap).
        _src_conc_cap = MAX_SOURCE_CONCENTRATION_BY_CLASS.get(
            asset_class.upper(), MAX_SOURCE_CONCENTRATION
        )
        if top_source_share > _src_conc_cap:
            return _watch_label()
        # P1/#7: Net-of-cost slippage promotion gate.
        # When enabled, block MONEY_READY if post-slippage expectancy is negative.
        if _SLIPPAGE_GATE_ENABLED and avg_win > 0 and avg_loss > 0:
            slippage = SLIPPAGE_BPS.get(asset_class.upper(), DEFAULT_SLIPPAGE_BPS) / 10000.0
            expectancy = wr * (avg_win - slippage) - (1 - wr) * (avg_loss + slippage)
            if expectancy <= 0:
                return "NOT_READY"
        # I-3: MDD ≤ 20% + CVaR-95% < 10% tail-risk gate.
        # When MDD_GATE_ENFORCE is set, a failed tail-risk gate hard-downgrades
        # MONEY_READY → NOT_READY. Monotone-conservative: only ever downgrades,
        # and only when gate_ok is explicitly False (None = insufficient data,
        # leaves the verdict untouched). Default OFF (shadow) — no-op when unset.
        if _MDD_GATE_ENFORCE and mdd_cvar_gate_ok is False:
            return "NOT_READY"
        # ENHANCEMENT #64: multiple-testing pre-gate. When enforced, a class
        # whose strategy family has ZERO FDR survivors is not multiplicity-
        # robust -> NOT_READY. Monotone-conservative: only downgrades, and only
        # when fdr_gate_ok is explicitly False (None = insufficient strategies,
        # leaves the verdict untouched). Default OFF (shadow) — no-op when unset.
        if _FDR_GATE_ENFORCE and fdr_gate_ok is False:
            return "NOT_READY"
        # ENHANCEMENT #65: single-source-artifact pre-gate. When enforced, a
        # class whose entire profitable edge is single-source -> NOT_READY.
        # Monotone-conservative + fail-open (None never blocks). Default OFF.
        if _SINGLE_SOURCE_GATE_ENFORCE and single_source_gate_ok is False:
            return "NOT_READY"
        # MEASUREMENT-LAYER P0: no MONEY_READY label off rows that were never
        # forward-only resolutions. Fail-open: None (CI / DB unavailable) does
        # not block; only an explicit False (census ran, too few forward rows).
        if _FORWARD_ONLY_GATE_ENFORCE and forward_only_ok is False:
            return "NOT_READY"
        return "MONEY_READY"
    # A profit factor below 1.0 means the book loses money gross — never WATCH.
    # (2026-05-19 Q1 follow-up: lowering the per-class WR sanity floor lets a
    # money-losing class such as FOREX PF 0.27 satisfy wr_ok and fall into the
    # `wr_ok or pf_ok` WATCH branch alongside a profitable near-miss like
    # EQUITY PF 1.41. PF<1.0 must hard-route to NOT_READY regardless of WR.)
    if pf < 1.0:
        return "NOT_READY"
    if wr_ok or pf_ok:
        return _watch_label()
    return "NOT_READY"


def _expectancy_gate(wr: float, avg_win: float, avg_loss: float,
                     asset_class: str) -> dict[str, Any]:
    """Compute post-cost expectancy: E = WR*adj_win - (1-WR)*adj_loss.

    Warning-only; promote to hard gate after 30d shadow (2026-06-17).
    Returns a dict with keys: expectancy (float), expectancy_ok (bool|None).
    expectancy_ok is None when avg_win or avg_loss data is unavailable.
    """
    slippage = SLIPPAGE_BPS.get(asset_class.upper(), DEFAULT_SLIPPAGE_BPS) / 10000.0
    if avg_win <= 0 or avg_loss <= 0:
        return {"expectancy": None, "expectancy_ok": None,
                "note": "avg_win or avg_loss unavailable (no pick data)"}
    adj_win = avg_win - slippage
    adj_loss = avg_loss + slippage
    expectancy = wr * adj_win - (1 - wr) * adj_loss
    expectancy_ok = expectancy > 0
    return {
        "expectancy": round(expectancy, 6),
        "expectancy_ok": expectancy_ok,
        "adj_win": round(adj_win, 6),
        "adj_loss": round(adj_loss, 6),
        "slippage_bps": SLIPPAGE_BPS.get(asset_class.upper(), DEFAULT_SLIPPAGE_BPS),
        "note": "",
    }


# ---------------------------------------------------------------------------
# I-3 — MDD + CVaR tail-risk gate
# ---------------------------------------------------------------------------

def _rolling_mdd(returns: list[float]) -> float:
    """Compute max drawdown of the cumulative equity curve from a return series.

    Uses absolute (not percentage-of-peak) drawdown on the cumulative curve.
    Returns a non-negative float: 0.0 = no drawdown, 0.20 = 20% peak-to-trough.
    """
    if not returns:
        return 0.0
    # Build cumulative equity curve starting at 1.0
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for r in returns:
        equity *= (1.0 + r)
        if equity > peak:
            peak = equity
        dd = (peak - equity) / peak if peak > 0 else 0.0
        if dd > max_dd:
            max_dd = dd
    return max_dd


def _mdd_cvar_gate(returns: list[float], asset_class: str,
                   registry_mdd: float | None = None) -> dict[str, Any]:
    """I-3 tail-risk gate: MDD ≤ 20% + CVaR-95% < 10%.

    Q2 (2026-05-19): when `registry_mdd` is supplied (the persisted
    `max_drawdown_pct` from pf_registry.json::by_asset_class_policy_clean_net,
    a fraction), it is PREFERRED for the MDD leg over the ephemeral
    `_rolling_mdd(returns)` recompute — the registry value is computed from the
    canonical deduped policy-clean net series and is the single source of
    truth. The recompute remains the fallback for old registry files that
    predate the key (registry_mdd is None).

    Returns a dict with keys:
        mdd (float): max drawdown fraction (0.20 = 20%)
        mdd_ok (bool|None): True if mdd ≤ effective cap (MDD_GATE_THRESHOLD_BY_CLASS or default); None if n < 10
        cvar_95 (float): CVaR at 95% as a percentage (negative = loss)
        cvar_ok (bool|None): True if |cvar_95| < CVAR_GATE_THRESHOLD_PCT; None if n < 10
        gate_ok (bool|None): True if both mdd_ok and cvar_ok are True
        mdd_source (str): "registry" or "recompute" — which MDD was used
    """
    MIN_N_RISK = 10  # below this, skip the gate (insufficient data)
    if len(returns) < MIN_N_RISK:
        return {"mdd": None, "mdd_ok": None, "cvar_95": None, "cvar_ok": None,
                "gate_ok": None, "mdd_source": None}

    if registry_mdd is not None:
        mdd = float(registry_mdd)
        mdd_source = "registry"
    else:
        mdd = _rolling_mdd(returns)
        mdd_source = "recompute"
    effective_mdd_cap = MDD_GATE_THRESHOLD_BY_CLASS.get(
        (asset_class or "").upper(), MDD_GATE_THRESHOLD
    )
    mdd_ok = mdd <= effective_mdd_cap

    # CVaR-95%: expected loss in the worst 5% of outcomes
    sorted_r = sorted(returns)
    n_tail = max(1, int(len(sorted_r) * 0.05))
    tail = sorted_r[:n_tail]
    cvar_95_pct = (sum(tail) / len(tail)) * 100  # negative = loss
    cvar_ok = abs(cvar_95_pct) < CVAR_GATE_THRESHOLD_PCT

    return {
        "mdd": round(mdd, 4),
        "mdd_ok": mdd_ok,
        "cvar_95": round(cvar_95_pct, 4),
        "cvar_ok": cvar_ok,
        "gate_ok": mdd_ok and cvar_ok,
        "mdd_source": mdd_source,
    }


# ---------------------------------------------------------------------------
# Bootstrap CI + WF OOS (ported from xyzdrag worktree 2026-06-05 swarm research
# on money-ready essentials per docs/PERFORMANCE_CHARTER.md + MASTERPLAN). Both
# functions are SHADOW MODE only — stamp _bootstrap_ci + _wf_oos fields into
# results so dashboards can surface them, but do NOT change the verdict until
# an operator decides to enforce.
# ---------------------------------------------------------------------------

def _bootstrap_expectancy_ci(picks: list[dict], n_boot: int = 1000, ci: float = 0.95) -> dict[str, Any]:
    """Bootstrap 95% CI on net-of-slippage expectancy (lower>0 = stable edge)."""
    resolved = _resolved(picks)
    if len(resolved) < 20:
        return {"lower": None, "upper": None, "ok": None, "note": "n<20 for bootstrap"}
    exps = []
    for _ in range(n_boot):
        sample = [resolved[i] for i in np.random.choice(len(resolved), len(resolved), replace=True)]
        wr_s = sum(1 for p in sample if (p.get("pnl_pct") or 0) > 0) / max(1, len(sample))
        wins_s = [abs(_net_pnl(p)) for p in sample if (p.get("pnl_pct") or 0) > 0]
        losses_s = [abs(_net_pnl(p)) for p in sample if (p.get("pnl_pct") or 0) <= 0]
        aw = (sum(wins_s) / len(wins_s)) if wins_s else 0.0
        al = (sum(losses_s) / len(losses_s)) if losses_s else 0.0
        exps.append(wr_s * aw - (1 - wr_s) * al)
    lower = float(np.percentile(exps, (1 - ci) / 2 * 100))
    upper = float(np.percentile(exps, (1 + ci) / 2 * 100))
    return {
        "lower": round(lower, 6),
        "upper": round(upper, 6),
        "ok": lower > 0,
        "note": f"95% CI on net expectancy; n_boot={n_boot}",
    }


def _simple_wf_oos_ratio(picks: list[dict], train_frac: float = 0.6) -> dict[str, Any]:
    """Single-split walk-forward OOS PF ratio (target OOS_PF >= 0.85 * IS_PF per masterplan)."""
    resolved = sorted(
        _resolved(picks),
        key=lambda p: p.get("closed_at") or p.get("signal_timestamp") or p.get("entry_time") or "",
    )
    n = len(resolved)
    if n < 30:
        return {"ratio": None, "ok": None, "note": "n<30 for WF split"}
    split = max(10, int(n * train_frac))
    train = resolved[:split]
    oos = resolved[split:]

    def _pf(ps: list[dict]) -> float:
        gp = sum(max(0, _net_pnl(p)) for p in ps)
        gl = sum(abs(min(0, _net_pnl(p))) for p in ps)
        return (gp / gl) if gl > 0 else (float("inf") if gp > 0 else 0.0)

    is_pf = _pf(train)
    oos_pf = _pf(oos)
    ratio = (oos_pf / is_pf) if is_pf > 0 and is_pf != float("inf") else None
    # 2026-11-16 audit: a ratio >= 0.85 alone passes even when BOTH IS and OOS
    # are unprofitable (e.g. IS 0.5 / OOS 0.45). Require the OOS leg to be
    # actually profitable, not just "not much worse than IS".
    ok = (ratio is not None) and (ratio >= 0.85) and (oos_pf >= 1.0)
    return {
        "ratio": round(ratio, 4) if ratio is not None else None,
        "is_pf": round(is_pf, 4) if is_pf not in (0, float("inf")) else is_pf,
        "oos_pf": round(oos_pf, 4) if oos_pf not in (0, float("inf")) else oos_pf,
        "ok": ok,
        "note": f"train_frac={train_frac}; target OOS/IS >=0.85 and OOS PF >=1.0",
    }


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def _intrabar_truth_map() -> dict[str, dict]:
    """Honest per-class WR/PF from the at_signal_outcomes intrabar ledger.

    2026-06-10 wiring (master plan WS-B): the self-contained entry-anchored first-touch
    ledger (SL-wins-ties, bad-geometry-excluded) is the honest measurement source.
    Attached ADDITIVELY to each class verdict as `intrabar_truth` so /audit and the
    re-baseline can read honest numbers next to the legacy headline. Fail-open to {}.
    """
    try:
        import pymysql
        from tools.db_env import get_stocks_creds
        creds = {k: v for k, v in get_stocks_creds().items()
                 if k in ("host", "user", "password", "database", "port", "connect_timeout")}
        conn = pymysql.connect(**creds)
        cur = conn.cursor()
        cur.execute(
            """SELECT UPPER(COALESCE(asset_class,'UNKNOWN')),
                      COUNT(*),
                      SUM(intrabar_status='TP_HIT'),
                      SUM(CASE WHEN intrabar_pnl_pct > 0 THEN intrabar_pnl_pct ELSE 0 END),
                      SUM(CASE WHEN intrabar_pnl_pct < 0 THEN -intrabar_pnl_pct ELSE 0 END)
               FROM at_signal_outcomes
               WHERE intrabar_resolved_at IS NOT NULL
                 AND intrabar_status IN ('TP_HIT','SL_HIT')
               GROUP BY 1"""
        )
        out: dict[str, dict] = {}
        for ac, n, wins, gw, gl in cur.fetchall():
            n = int(n or 0)
            wins = int(wins or 0)
            gw = float(gw or 0.0)
            gl = float(gl or 0.0)
            out[ac] = {
                "n": n,
                "wr": round(wins / n, 4) if n else 0.0,
                "pf": round(gw / gl, 4) if gl > 0 else None,
                "source": "at_signal_outcomes.intrabar_*",
            }
        conn.close()
        # 2026-12-15: the DB enum value is MEMECOIN, but the verdict file's class
        # key is MEME, so the lookup missed and /audit4 printed a dash for a class
        # that has 104 resolved rows (wr 28.85%, pf 0.6222). Resolve the alias here
        # instead of renaming either side: the DB enum and the published key are
        # both owned elsewhere. Read-time only, never a rewrite of another file.
        for alias, canonical in (("MEME", "MEMECOIN"), ("PENNY", "PENNY_STOCK")):
            if alias not in out and canonical in out:
                out[alias] = dict(out[canonical], alias_of=canonical)
        return out
    except Exception:
        return {}


def money_ready_verdict(asset_class: str | None = None, n_boot: int = 500, ci_mode: bool = False) -> dict[str, dict]:
    """Return per-class readiness verdict dict.

    When closed_picks.json has <MIN_N_CLASS picks for an asset class, the n/wr/pf
    from dashboard_data.json::asset_class_health is used as a fallback for display.
    Statistical tests (DSR/PBO/SPA) still require actual pick-level data and will
    show N/A when the closed_picks sample is too small.
    """
    global _CI_MODE
    _CI_MODE = ci_mode
    picks = _load_picks(ci_mode=ci_mode)
    class_stats = _class_stats(picks)
    dash_health = _load_dashboard_health()
    full_reg: dict = {}
    if PF_REGISTRY_PATH.exists():
        try:
            full_reg = json.loads(PF_REGISTRY_PATH.read_text())
        except Exception:
            full_reg = {}

    # Include any classes in dashboard health that have no closed_picks data at all
    for ac_dash, health in dash_health.items():
        ac_up = ac_dash.upper()
        if ac_up not in class_stats:
            # M-080: dashboard stores WR as win_rate/wr_pct (percentage) not "wr" fraction.
            # "wr" key does not exist in asset_class_health — must use win_rate or wr_pct.
            _raw_wr = health.get("win_rate") or health.get("wr_pct") or health.get("wr") or 0
            _wr = float(_raw_wr) / 100 if float(_raw_wr or 0) > 1 else float(_raw_wr or 0)
            _pf = float(health.get("pf") or health.get("profit_factor") or 0)
            class_stats[ac_up] = {
                "n": health.get("n", 0),
                "wr": _wr,
                "pf": _pf,
                "returns": [],
                "picks": [],
                "_source": "dashboard_fallback",
            }

    # 2026-05-28 Tier-1 fix: force every canonical asset class to emit a row.
    # ETF + BOND were silently DROPPED from money_ready_verdict.json whenever
    # they had zero resolved picks AND no dashboard_health entry — downstream
    # consumers then assumed those classes don't exist. Backfill an empty
    # stats entry so they surface as INSUFFICIENT_DATA instead of vanishing.
    # Ref: reports/ASSET_CLASS_EDGE_FIX_PLAN_2026-05-27.md action #9.
    for _canon in CANONICAL_ASSET_CLASSES:
        if _canon not in class_stats:
            class_stats[_canon] = {
                "n": 0, "wr": 0.0, "pf": 0.0,
                "returns": [], "picks": [], "_source": "backfill_no_data",
            }

    results: dict[str, dict] = {}
    global _INTRABAR_TRUTH_CACHE
    # Escape hatch for unit tests and for a deliberately policy-only run: without
    # this, a synthetic fixture is judged against a live intrabar artifact and can
    # never produce the verdict its own numbers imply.
    _INTRABAR_TRUTH_CACHE = (
        {} if (ci_mode or not _INTRABAR_TRUTH_ENABLED) else _intrabar_truth_map()
    )
    for ac, stats in class_stats.items():
        if asset_class and ac != asset_class.upper():
            continue

        n = stats["n"]
        wr = stats["wr"]
        pf = stats["pf"]
        returns = stats["returns"]
        ac_picks = stats["picks"]
        data_source = stats.get("_source", "closed_picks")

        # Dashboard fallback: if closed_picks n < MIN_N_CLASS but dashboard has more data,
        # use ALL dashboard n/wr/pf for verdict display (statistical tests still need pick data)
        if n < MIN_N_CLASS and ac in dash_health:
            h = dash_health[ac]
            dash_n = h.get("n", 0)
            if dash_n > n:
                n = dash_n
                # dashboard stores wr as percentage (53.3) in win_rate/wr_pct, or fraction in wr
                raw_wr = h.get("win_rate") or h.get("wr_pct") or h.get("wr") or 0
                wr = float(raw_wr) / 100 if float(raw_wr or 0) > 1 else float(raw_wr or 0)
                pf = float(h.get("pf") or h.get("profit_factor") or 0)
                data_source = "dashboard_fallback"

        dsr = _dsr_gate(returns, asset_class=ac)
        pbo = _pbo_gate(ac_picks) if not _CI_MODE else {"ok": None, "note": "skipped in CI mode", "pbo": None}
        spa = _spa_gate(ac_picks) if not _CI_MODE else {"ok": None, "note": "skipped in CI mode", "spa_p": None, "n_spa_pass": 0}
        fdr = _fdr_gate(ac_picks) if not _CI_MODE else {"ok": None, "n_tested": 0, "n_fdr_pass": 0, "n_bonferroni_pass": 0, "min_p": None, "fdr_q": FDR_Q, "note": "skipped in CI mode"}
        single_src = _single_source_gate(ac_picks) if not _CI_MODE else {"ok": None, "n_profitable": 0, "n_profitable_single_source": 0, "n_profitable_multi_source": 0, "note": "skipped in CI mode"}
        recency = _recency_gate(ac_picks)
        top_symbol = stats.get("top_symbol", "")
        top_symbol_share = stats.get("top_symbol_share", 0.0)
        top_source = stats.get("top_source", "")
        top_source_share = stats.get("top_source_share", 0.0)
        avg_win = stats.get("avg_win", 0.0)
        avg_loss = stats.get("avg_loss", 0.0)
        # New Fundamental/Macro Gates (per-pick aggregation)
        passes_high_conviction_gate, passes_long_term_stability_gate = (
            _get_fundamental_macro_gates()
        )
        hc_passes = 0
        lt_passes = 0
        for p in ac_picks:
            hc_ok, _ = passes_high_conviction_gate(p)
            lt_ok, _ = passes_long_term_stability_gate(p)
            if hc_ok: hc_passes += 1
            if lt_ok: lt_passes += 1
        hc_rate = hc_passes / n if n > 0 else 0.0
        lt_rate = lt_passes / n if n > 0 else 0.0

        # Q2 (2026-05-19): prefer the persisted class-level MDD from
        # pf_registry.json over the ephemeral _rolling_mdd recompute.
        _registry_mdd = (dash_health.get(ac) or {}).get("max_drawdown_pct")
        mdd_cvar = _mdd_cvar_gate(returns, ac, registry_mdd=_registry_mdd)

        _policy_n, _policy_wr, _policy_pf = n, wr, pf
        _ib_row = _INTRABAR_TRUTH_CACHE.get(ac.upper())
        _sizing_n, _sizing_wr, _sizing_pf, _sizing_source = _sizing_metrics_from_intrabar(
            _policy_n, _policy_wr, _policy_pf, _ib_row
        )

        # MEASUREMENT-LAYER P0: forward-only census over the same clean rows.
        # ci_mode and DB failure both yield None -> gate is a no-op (fail-open).
        fo_census = _forward_only_census(ac) if not ci_mode else None
        forward_only_ok: bool | None = (
            None if fo_census is None
            else fo_census["n_forward"] >= MIN_N_CLASS
        )

        verdict = _verdict(_sizing_n, _sizing_wr, _sizing_pf, dsr, pbo, spa, asset_class=ac,
                           published_pf=pf,   # the PF the page prints (policy-clean)
                           top_symbol_share=top_symbol_share,
                           top_source_share=top_source_share,
                           avg_win=avg_win, avg_loss=avg_loss,
                           mdd_cvar_gate_ok=mdd_cvar.get("gate_ok"),
                           fdr_gate_ok=fdr.get("ok"),
                           single_source_gate_ok=single_src.get("ok"),
                           forward_only_ok=forward_only_ok,
                           recency_ok=recency.get("ok") is True)
        
        wr_floor = MIN_WR_BY_CLASS.get(ac.upper(), MIN_WR)
        exp_gate = _expectancy_gate(_sizing_wr, avg_win, avg_loss, asset_class=ac)

        # Shadow-mode gates (stamped but do NOT change verdict yet)
        bootstrap_ci = _bootstrap_expectancy_ci(ac_picks) if not _CI_MODE else {"lower": None, "upper": None, "ok": None, "note": "skipped in CI mode"}
        wf_oos = _simple_wf_oos_ratio(ac_picks) if not _CI_MODE else {"ratio": None, "ok": None, "note": "skipped in CI mode"}
        reg_sleeves = _top_money_ready_sleeves(full_reg, ac) if full_reg else []
        outcome_sleeves = _top_sleeves_from_outcomes(ac) if not ci_mode else []
        top_sleeves = _audit3_cross_mark(
            _merge_top_sleeves(reg_sleeves, outcome_sleeves), ac,
        )

        # OVERALL/110 transparency: machine-readable daily-vs-honest-intrabar divergence.
        # The verdict already GATES on honest intrabar via _sizing_metrics_from_intrabar
        # (MONEY_READY_SIZING_SOURCE='intrabar' default, gate uses _sizing_pf when intrabar
        # n>=MIN_INTRABAR_N_FOR_SIZING); this field merely EXPOSES the resolver-version
        # spread numerically so drift is auditable / CI-checkable. Pure metadata — it never
        # changes a verdict. Daily (policy_clean) systematically over-states vs honest
        # intrabar (incident OVERALL/110); flag=True when daily PF leads honest PF by >0.15.
        _ib_pf = (_ib_row or {}).get("pf")
        _ib_wr = (_ib_row or {}).get("wr")
        _daily_pf_fin = _policy_pf if _policy_pf != float("inf") else None
        _ib_div = {
            "daily_pf": round(_daily_pf_fin, 4) if _daily_pf_fin is not None else None,
            "daily_wr": round(_policy_wr, 4),
            "honest_pf": round(_ib_pf, 4) if _ib_pf is not None else None,
            "honest_wr": round(_ib_wr, 4) if _ib_wr is not None else None,
            "honest_n": (_ib_row or {}).get("n"),
            "pf_inflation_x": round(_daily_pf_fin / _ib_pf, 2) if (_daily_pf_fin and _ib_pf) else None,
            "wr_inflation_pp": round((_policy_wr - _ib_wr) * 100, 1) if _ib_wr is not None else None,
            "gate_source": _sizing_source,
            "flag": bool(_ib_pf is not None and _daily_pf_fin is not None and (_daily_pf_fin - _ib_pf) > 0.15),
        }

        results[ac] = {
            "intrabar_truth": _ib_row,
            "sizing_source": _sizing_source,
            "intrabar_daily_divergence": _ib_div,
            "policy_clean_n": _policy_n,
            "policy_clean_wr": round(_policy_wr, 4),
            "policy_clean_wr_pct": round(_policy_wr * 100, 2),
            "policy_clean_pf": round(_policy_pf, 4) if _policy_pf != float("inf") else None,
            "n_resolved": _sizing_n,
            # 2026-11-19 fix: this used to be `_sizing_wr`, i.e. the HONEST-INTRABAR
            # overlay, published under the name "wr". The persisted file showed
            # COMMODITY wr=0.4052 with sizing_source=intrabar_truth, so every reader
            # (and every unit test) got a number that belonged to a different row set
            # than the class being described — the same class of bug as the ETF
            # 1.9%-vs-43.1% contradiction. "wr" now means the class's own resolved
            # rows; the overlay is published separately and the basis is explicit.
            "wr": round(wr, 4),
            # ENH#131 schema note: "wr" is a FRACTION (0.472); "wr_pct" is PERCENT (47.2) — matches pf_registry win_rate_pct units.
            "wr_pct": round(wr * 100, 2),
            "pf": round(pf, 4) if pf != float("inf") else None,
            # PF alone cannot be compared across surfaces; these can.
            "pf_label": _pf_label(pf, n, basis="net"),
            "policy_clean_pf_label": _pf_label(
                _policy_pf if _policy_pf != float("inf") else None,
                _policy_n,
                basis="net",
            ),
            "n": n,
            "n_ok": _sizing_n >= MIN_N_CLASS,
            # Descriptive, matches `wr` above. The gate uses `sizing_wr_ok`.
            "wr_ok": wr >= wr_floor,
            "policy_wr_ok": wr >= wr_floor,
            "sizing_wr": round(_sizing_wr, 4),
            "sizing_pf": round(_sizing_pf, 4) if _sizing_pf != float("inf") else None,
            "sizing_wr_ok": _sizing_wr >= wr_floor,
            "verdict_basis": _sizing_source,
            "pf_ok": _sizing_pf >= MIN_PF,
            # MEASUREMENT-LAYER P0: forward-only census (same clean population).
            # None = not measured (CI mode / DB unavailable), never "0 forward".
            "forward_only_n": (fo_census or {}).get("n_forward"),
            "forward_only_clean_n": (fo_census or {}).get("n_clean"),
            "forward_only_ok": forward_only_ok,
            "forward_only_gate": "enforced" if _FORWARD_ONLY_GATE_ENFORCE else "shadow",
            "dsr_ok": dsr.get("ok"),
            "dsr_score": dsr.get("dsr_score"),
            "dsr_nb_trials": dsr.get("nb_trials"),
            "dsr_skipped": bool(dsr.get("skipped")),
            "dsr_note": dsr.get("note"),
            "pbo_ok": pbo.get("ok"),
            "pbo": pbo.get("pbo"),
            "spa_ok": spa.get("ok"),
            "spa_p": spa.get("spa_p"),
            "n_spa_pass": spa.get("n_spa_pass", 0),
            "expectancy": exp_gate.get("expectancy"),
            "expectancy_ok": exp_gate.get("expectancy_ok"),
            # P1/#7 shadow: when gate is OFF, stamp what the gate would have done
            "_slippage_gate_enabled": _SLIPPAGE_GATE_ENABLED,
            "_slippage_recommend": (
                "NOT_READY"
                if (not _SLIPPAGE_GATE_ENABLED
                    and exp_gate.get("expectancy_ok") is False
                    and verdict == "MONEY_READY")
                else None
            ),
            # M-105 shadow: stamp ml_enhanced quarantine impact on CRYPTO verdict
            "_ml_enhanced_quarantine_enabled": _ML_ENHANCED_CRYPTO_QUARANTINE,
            "_ml_enhanced_quarantine_n": stats.get("_ml_enhanced_quarantine_n", 0),
            "_ml_enhanced_quarantine_recommend": (
                "NOT_READY"
                if (ac == "CRYPTO"
                    and not _ML_ENHANCED_CRYPTO_QUARANTINE
                    and stats.get("_ml_enhanced_quarantine_n", 0) > 0
                    and verdict == "MONEY_READY")
                else None
            ),
            # I-3 shadow: MDD ≤ 20% + CVaR-95% < 10% tail-risk gate
            "_mdd_gate_enforce": _MDD_GATE_ENFORCE,
            "mdd": mdd_cvar.get("mdd"),
            "mdd_ok": mdd_cvar.get("mdd_ok"),
            "cvar_95": mdd_cvar.get("cvar_95"),
            "cvar_ok": mdd_cvar.get("cvar_ok"),
            "_mdd_cvar_gate_ok": mdd_cvar.get("gate_ok"),
            "_mdd_cvar_recommend": (
                "NOT_READY"
                if (not _MDD_GATE_ENFORCE
                    and mdd_cvar.get("gate_ok") is False
                    and verdict == "MONEY_READY")
                else None
            ),
            # ENHANCEMENT #64: multiple-testing (Bonferroni/BH-FDR) pre-gate
            "_fdr_gate_enforce": _FDR_GATE_ENFORCE,
            "fdr_ok": fdr.get("ok"),
            "n_fdr_pass": fdr.get("n_fdr_pass", 0),
            "n_bonferroni_pass": fdr.get("n_bonferroni_pass", 0),
            "n_fdr_tested": fdr.get("n_tested", 0),
            "_fdr_recommend": (
                "NOT_READY"
                if (not _FDR_GATE_ENFORCE
                    and fdr.get("ok") is False
                    and verdict == "MONEY_READY")
                else None
            ),
            # ENHANCEMENT #65: single-source-artifact pre-gate
            "_single_source_gate_enforce": _SINGLE_SOURCE_GATE_ENFORCE,
            "single_source_ok": single_src.get("ok"),
            "n_profitable_multi_source": single_src.get("n_profitable_multi_source", 0),
            "n_profitable_single_source": single_src.get("n_profitable_single_source", 0),
            "_single_source_recommend": (
                "NOT_READY"
                if (not _SINGLE_SOURCE_GATE_ENFORCE
                    and single_src.get("ok") is False
                    and verdict == "MONEY_READY")
                else None
            ),
            # Recency gate (shadow — informational only, does not change verdict)
            "recency_ok": recency.get("ok"),
            "recency_gate_48h": recency.get("gate_48h"),
            "recency_days_since_last": recency.get("days_since_last"),
            "recency_most_recent": recency.get("most_recent"),
            "recency_note": recency.get("note"),
            # Bootstrap CI + WF OOS (shadow — informational only, do not change verdict)
            "bootstrap_ci_lower": bootstrap_ci.get("lower"),
            "bootstrap_ci_upper": bootstrap_ci.get("upper"),
            "bootstrap_ci_ok": bootstrap_ci.get("ok"),
            "wf_oos_ratio": wf_oos.get("ratio"),
            "wf_oos_is_pf": wf_oos.get("is_pf"),
            "wf_oos_oos_pf": wf_oos.get("oos_pf"),
            "wf_oos_ok": wf_oos.get("ok"),
            "top_sleeves": top_sleeves,
            # Flag: class passed all hard gates but recency check says stale
            "_recency_warn": (
                verdict == "MONEY_READY" and recency.get("ok") is False
            ),
            "verdict": verdict,
            # 2026-06-04: surface BLOCKED_ASSET_CLASSES freeze status so the
            # dashboard can distinguish "policy-blocked" classes (FOREX,
            # COMMODITY, BOND, FUTURES — frozen by design until external
            # replication / source rehab) from "data-thin" classes (genuinely
            # n<MIN_N_CLASS). Both currently surface as INSUFFICIENT_DATA which
            # is technically correct but misleads operators into thinking
            # the fix is "collect more picks" when it's actually "operator
            # decision to lift freeze". Add the flag without changing verdict.
            "policy_frozen": _is_class_policy_frozen(ac),
            "data_source": data_source,
            "top_symbol": top_symbol,
            "top_symbol_share": round(top_symbol_share, 4),
            "concentration_capped": (
                top_symbol_share > MAX_SYMBOL_CONCENTRATION_BY_CLASS.get(
                    ac.upper(), MAX_SYMBOL_CONCENTRATION
                )
            ),
            "top_source": top_source,
            "top_source_share": round(top_source_share, 4),
            "source_concentration_capped": (
                top_source_share > MAX_SOURCE_CONCENTRATION_BY_CLASS.get(
                    ac.upper(), MAX_SOURCE_CONCENTRATION
                )
            ),
            "high_conviction_rate": round(hc_rate, 4),
            "long_term_stability_rate": round(lt_rate, 4),
            "details": {"dsr": dsr, "pbo": pbo, "spa": spa, "expectancy": exp_gate,
                        "mdd_cvar": mdd_cvar, "fdr": fdr, "single_source": single_src,
                        "recency": recency},
        }

    return results


def print_report(results: dict[str, dict]) -> None:
    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    print(f"# Money-Ready Verdict — {today}\n")
    print(f"{'Class':<12} {'n':>6} {'WR':>7} {'PF':>7} {'DSR':>6} {'PBO':>6} {'SPA':>6} {'Verdict':<18}")
    print("-" * 76)

    order = ["EQUITY", "COMMODITY", "CRYPTO", "ETF", "FOREX", "BOND", "FUTURES"]
    for ac in order + [k for k in results if k not in order]:
        if ac not in results:
            continue
        r = results[ac]
        dsr_str = "PASS" if r["dsr_ok"] is True else ("FAIL" if r["dsr_ok"] is False else "N/A")
        pbo_str = "PASS" if r["pbo_ok"] is True else ("FAIL" if r["pbo_ok"] is False else "N/A")
        spa_str = "PASS" if r["spa_ok"] is True else ("FAIL" if r["spa_ok"] is False else "N/A")
        pf_val = r["pf"]
        pf_str = f"{pf_val:7.2f}" if pf_val is not None else "    inf"
        src_tag = " [DASH]" if r.get("data_source") == "dashboard_fallback" else ""
        print(f"{ac:<12} {r['n_resolved']:>6} {r['wr']:>7.1%} {pf_str} {dsr_str:>6} {pbo_str:>6} {spa_str:>6} {r['verdict']:<18}{src_tag}")

    print("\n## Gate Thresholds")
    print(f"- n_ok: ≥{MIN_N_CLASS} resolved picks")
    _wr_floors = ", ".join(
        f"{k} {v:.0%}" for k, v in sorted(CLASS_WR_FLOORS.items())
    )
    print(f"- wr_ok: per-class SANITY floor (gross statistical-validity check, "
          f"not the promotion gate): {_wr_floors}; default {MIN_WR:.0%}")
    print(f"- expectancy_ok: net-of-slippage expectancy E > 0 — the real "
          f"money-ready promotion gate ({'ENFORCED' if _SLIPPAGE_GATE_ENABLED else 'shadow/OFF'})")
    print(f"- pf_ok: ≥{MIN_PF}")
    print(f"- DSR: probability ≥{DSR_THRESHOLD}")
    print(f"- PBO: overfit probability ≤{PBO_THRESHOLD}")
    print(f"- SPA: family-wise p ≤{SPA_ALPHA} (α={SPA_ALPHA})")

    money_ready = [ac for ac, r in results.items() if r["verdict"] == "MONEY_READY"]
    watch = [ac for ac, r in results.items() if r["verdict"] == "WATCH"]
    print(f"\n**MONEY_READY:** {', '.join(money_ready) or 'none'}")
    print(f"**WATCH:** {', '.join(watch) or 'none'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="M-061: Unified money_ready_verdict()")
    parser.add_argument("--class", dest="asset_class", help="Filter to one asset class")
    parser.add_argument("--json", dest="as_json", action="store_true")
    parser.add_argument("--ci", dest="ci_mode", action="store_true",
                        help="CI mode: skip MySQL-dependent queries (sleeves from outcomes)")
    args = parser.parse_args()

    results = money_ready_verdict(asset_class=args.asset_class, ci_mode=args.ci_mode)
    if args.as_json:
        # 2026-06-10: top-level meta — generated_at was MISSING from
        # money_ready_verdict.json (index.html + dashboard_freshness probe for it and
        # showed '?'/no-data). Verified no consumer iterates top-level keys as classes,
        # so adding meta strings is safe. JSON path only (print_report never sees it).
        from datetime import datetime as _dt, timezone as _tz
        out = {"generated_at": _dt.now(_tz.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "_intrabar_source": "at_signal_outcomes.intrabar_* (entry-anchored first-touch; PR2 default-ON 2026-06-10)",
               # ENH#131: explicit unit declarations — "wr" stays a fraction (existing
               # consumers depend on it); "wr_pct" is the additive percent twin matching
               # pf_registry's win_rate_pct convention.
               # 2026-11-16 audit: mdd/expectancy/bootstrap were bare numbers with no
               # unit contract (CRYPTO mdd=1.0009 read as "1.0%" by any naive renderer
               # when it is a 100.09% wipeout). Declare every non-wr unit explicitly;
               # additive only, no field values changed.
               "units": {
                   "wr": "fraction",
                   "wr_pct": "percent",
                   "mdd": "fraction (1.0 = 100% drawdown; >1 = compounding path hit 0)",
                   "cvar_95": "percent per trade (negative = loss)",
                   "expectancy": "percent per trade",
                   "bootstrap_ci_lower": "percent per trade",
                   "bootstrap_ci_upper": "percent per trade",
                   "policy_clean_wr_pct": "percent",
                   "pf": "ratio",
               }}
        out.update(results)
        print(json.dumps(_json_safe(out), indent=2, allow_nan=False))
    else:
        print_report(results)


if __name__ == "__main__":
    main()


def _population_invariant(n: int, n_resolved: int,
                          data_source: str, sizing_source: str) -> dict:
    """Publish (never hide) a cohort mismatch between `n` and `n_resolved`.

    `n` counts the class's own picks from the JSON source (closed_picks /
    dashboard_fallback). `n_resolved` counts the SIZING cohort — by default the
    `at_signal_outcomes` intrabar overlay. They are DIFFERENT POPULATIONS.

    A "resolved" subset can never exceed its parent, so `n_resolved > n` is
    arithmetically impossible and always means the two published numbers
    describe different row sets. Measured 2026-11-20 on the shipped ledger,
    5 of 11 classes violated it (EQUITY 257>213, FOREX 634>458, ETF 53>29,
    COMMODITY 234>27, FUTURES 62>17) while both fields were published side by
    side with no flag at all.

    Returns the two fields to merge into the class row. The verdict itself is
    unchanged — it already gates on `n_resolved`, which is the honest cohort.
    """
    mismatch = bool(n_resolved > n)
    return {
        "population_mismatch": mismatch,
        "population_note": (
            f"n={n} ({data_source}) vs n_resolved={n_resolved} "
            f"({sizing_source}); DIFFERENT COHORTS — do not compare"
            if mismatch else None
        ),
    }
