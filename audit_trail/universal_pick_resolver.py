#!/usr/bin/env python3
"""
Universal Pick Resolver — checks TP/SL/time exits for ALL systems.

This script runs as part of the audit trail pipeline and resolves active picks
across ALL trading systems by checking live prices against TP/SL levels.
Systems that already have their own tracker (rapid_fire, alpha_engine) are skipped
unless they have stale active picks.

The resolver writes resolved (closed) picks to a unified file that the
dashboard_generator reads during payload generation.

Usage:  python -m audit_trail.universal_pick_resolver
"""
import json
import logging
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from audit_trail.pnl_ingest_sanity import apply_pnl_clamp_to_pick

# 2026-11-16: mutual funds resolve on daily NAV instead of intraday OHLCV.
try:
    from alpha_engine.mutual_fund_nav import (
        fetch_nav as _mf_fetch_nav,
        is_mutual_fund as _mf_is_mutual_fund,
    )
except ImportError:  # pragma: no cover
    def _mf_is_mutual_fund(symbol):  # type: ignore[misc]
        return False

    def _mf_fetch_nav(symbol):  # type: ignore[misc]
        return None
# 2026-11-16: binary prediction-market contracts settle on outcome, not on a
# spot TP/SL (see audit_trail/pm_contract_resolver.py).
try:
    from audit_trail.pm_contract_resolver import (
        classify_pick_kind as _pm_classify_kind,
        is_contract_pick as _pm_is_contract_pick,
        load_market_outcomes as _pm_load_market_outcomes,
        resolve_contract_pick as _pm_resolve_contract_pick,
    )

    _PM_CONTRACT_RESOLVER = True
except ImportError:
    _PM_CONTRACT_RESOLVER = False

    def _pm_is_contract_pick(pick):  # type: ignore[misc]
        return False

    def _pm_classify_kind(pick):  # type: ignore[misc]
        return "spot_derived"

    def _pm_load_market_outcomes():  # type: ignore[misc]
        return {}

    def _pm_resolve_contract_pick(pick, markets=None):  # type: ignore[misc]
        return dict(pick)
from alpha_engine.asset_class import normalize_asset_class
from audit_trail.asset_classification import classify_asset
from audit_trail.reverse_split_symbols import should_adjust_for_split

MAX_HOLD_HOURS = 48  # Default auto-expire (CRYPTO; unchanged)
RESOLVER_VERSION = "universal_v2.1"  # EAGLE2 2026-06-02: provenance tracking
RESOLVER_SOURCE_ID = "universal_pick_resolver"  # EAGLE2 2026-06-02: source provenance tag
# 2026-05-03 (CLAUDE_DEBUGGING_GUIDE.MD Step 7): non-crypto markets resolve
# slower than crypto. 24-48h was biased against forex/bonds (5-14 days to
# resolve TP/SL). Per-class hold window prevents premature TIME_EXIT closes
# from masking true win rate on slow markets while preserving crypto cadence.
# 2026-11-16: mutual funds settle on daily NAV; allow a week before time-exit.
MAX_HOLD_HOURS_BY_CLASS = {
    "CRYPTO": 48,
    "EQUITY": 96,
    "ETF": 96,
    "COMMODITY": 96,
    "FUTURES": 96,
    "FOREX": 72,  # EAGLE2 2026-06-02: unified to 72h (was 120)
    "BOND": 120,
    "MUTUAL_FUND": 168,
}


_RESOLUTION_TS_KEYS = ("resolved_at", "closed_at", "exit_date", "exit_time", "close_time")


def _resolution_timestamp(pick: dict):
    """Resolution time for the outcome row, or None.

    NEVER falls back to ``timestamp``: that is the pick's ENTRY time, so
    stamping it as resolved_at made every outcome look resolved at entry
    (audit finding, resolver audit e1e0c57f). A missing resolution time stays
    NULL instead of being fabricated from the entry.
    """
    for ts_key in _RESOLUTION_TS_KEYS:
        ts_val = pick.get(ts_key)
        if ts_val:
            return str(ts_val).replace("T", " ").replace("Z", "")[:19]
    return None


TIME_EXPIRED_SHARE_WARN = 0.5  # visibility threshold only; any hard cap is owner policy
_TIME_EXIT_REASONS = ("TIME_EXIT", "EXPIRED", "TIME", "TIMEOUT", "MAX_HOLD")


def _is_time_exit_row(row: dict) -> bool:
    return (str(row.get("resolution_method") or "").upper() == "TIME_EXPIRED"
            or str(row.get("exit_reason") or "").upper() in _TIME_EXIT_REASONS)


def _time_expired_share(rows) -> tuple:
    """(n_time, n_total, share) of time-exit rows among resolved rows."""
    rows = [r for r in rows if isinstance(r, dict)]
    n_total = len(rows)
    n_time = sum(1 for r in rows if _is_time_exit_row(r))
    return n_time, n_total, (n_time / n_total if n_total else 0.0)


def _max_time_expired_share():
    """Env cap RESOLVER_MAX_TIME_EXPIRED_SHARE (0..1) or None (no cap)."""
    raw = os.environ.get("RESOLVER_MAX_TIME_EXPIRED_SHARE")
    if not raw:
        return None
    try:
        v = float(raw)
    except ValueError:
        return None
    return v if 0.0 <= v <= 1.0 else None


def _flag_time_expired_over_cap(rows):
    """Flag (never drop) time-exit rows when the run's share exceeds the env cap.

    A TIME_EXIT is a bookkeeping exit, not a measured outcome: uncapped it can
    swamp the ledger (audit finding, resolver audit e1e0c57f). The hard cap is
    owner policy, read from the environment, so the default run only warns.
    Returns (rows, n_time, share).
    """
    n_time, n_total, share = _time_expired_share(rows)
    if n_total and share >= TIME_EXPIRED_SHARE_WARN:
        log.warning("TIME_EXPIRED share %.0f%% (%d/%d) - bookkeeping exits are a "
                    "large share of this run", 100 * share, n_time, n_total)
    cap = _max_time_expired_share()
    if cap is not None and share > cap:
        for r in rows:
            if isinstance(r, dict) and _is_time_exit_row(r):
                r["_time_expired_over_cap"] = True
        log.warning("TIME_EXPIRED share %.0f%% exceeds cap %.0f%% - time-exit rows "
                    "flagged _time_expired_over_cap (not dropped)",
                    100 * share, 100 * cap)
    return rows, n_time, share


def _build_resolved_row(pick: dict, reason: str, exit_price: float, pnl_pct: float,
                        res_method: str | None, pp_price: float | None, now) -> dict:
    """The CLOSED row this resolver appends, from one resolution.

    ``current_price_at_resolve`` is the price the decision was taken at. Only the
    close-approx fallback knows a per-pick snapshot price; an intrabar hit resolves on
    the touched level, so the exit price is the honest value there. Passing the raw
    ``pp_price`` (assigned only in the close-approx branch) raised UnboundLocalError
    for every intrabar resolution and killed the whole "Resolve active picks" step
    (Unified Audit Dashboard runs 48091576125, 48063905477, 48064266803).
    """
    return {
        **pick,
        "exit_price": exit_price,
        "pnl_pct": pnl_pct,
        "exit_reason": reason,
        "status": "CLOSED",
        "resolution_method": res_method,  # "intrabar" (accurate) | "close_approx" (Bug 1B)
        # Public consumption key for the same-bar TP+SL flag: SL-first, so pnl_pct is a
        # LOWER bound. Downstream WR/PF can exclude or discount these rows.
        "intrabar_ambiguous": bool(pick.get("_intrabar_ambiguous")),
        "resolved_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "current_price_at_resolve": pp_price if pp_price is not None else exit_price,
        "_resolver_version": RESOLVER_VERSION,
        "_resolver_source": RESOLVER_SOURCE_ID,
    }


def _clamp_tp_sl(pick: dict) -> None:
    """Clamp a pick's own TP/SL into the 2-4% / 1-2.5% bands, in place.

    Same logic as the inline block it replaces (2026-12-19 refactor), with one
    addition: a rewrite is now recorded on the row as ``tp_sl_clamped`` plus
    the strategy's original levels under ``tp_sl_clamp_original``. Both resolved
    dicts spread ``**pick``, so the tags reach the closed row. Without them an
    outcome is indistinguishable from one traded at the levels the strategy
    actually specified - measured on the 2026-12-19 book, 25/40 TPs and 18/40
    SLs were rewritten before resolution.
    """
    try:
        entry = float(pick.get("entry_price") or 0)
        tp = float(pick.get("take_profit") or 0)
        sl = float(pick.get("stop_loss") or 0)
    except (TypeError, ValueError):
        return
    if not (entry > 0 and tp and sl):
        return
    direction = str(pick.get("direction") or "").upper()
    tp_pct = abs(tp - entry) / entry * 100
    sl_pct = abs(sl - entry) / entry * 100

    # Clamp TP to 2-4% range
    if tp_pct < 2.0:
        pick["take_profit"] = round(entry * (1.025 if direction == "LONG" else 0.975), 8)
    elif tp_pct > 4.0:
        pick["take_profit"] = round(entry * (1.035 if direction == "LONG" else 0.965), 8)

    # Clamp SL to 1-2.5% range
    if sl_pct < 1.0:
        pick["stop_loss"] = round(entry * (0.99 if direction == "LONG" else 1.01), 8)
    elif sl_pct > 2.5:
        pick["stop_loss"] = round(entry * (0.98 if direction == "LONG" else 1.02), 8)

    if pick["take_profit"] != tp or pick["stop_loss"] != sl:
        pick["tp_sl_clamped"] = True
        pick.setdefault("tp_sl_clamp_original", {"take_profit": tp, "stop_loss": sl})


def _max_hold_hours_for(pick: dict) -> int:
    """Return the per-asset-class TIME_EXIT window in hours.

    Bug fix 2026-05-04 (post-#745, swarm 6/7 R2 verdict): normalize_asset_class
    expects a pick dict, not a pre-extracted string. Passing the original `ac`
    string raised AttributeError silently swallowed by `except Exception`, so
    symbol-based classification (e.g. EURUSD=X with no `asset_class` field)
    fell back to MAX_HOLD_HOURS=48 instead of FOREX=120.
    """
    raw = str(pick.get("asset_class", "") or "").upper()
    try:
        normalized = normalize_asset_class(pick)
        ac = (normalized or raw).upper()
    except (AttributeError, TypeError):
        ac = raw
    default = MAX_HOLD_HOURS_BY_CLASS.get(ac, MAX_HOLD_HOURS)
    try:
        from alpha_engine.pick_failure_root_cause import explicit_hold_hours
        override = explicit_hold_hours(pick)
        if override is not None:
            return override
    except Exception:
        pass
    return default


RESOLVED_FILE = ROOT / "audit_trail" / "data" / "universal_resolved_picks.json"


def _resolve_log_level() -> int:
    """Read the log level from ``ALPHA_LOG_LEVEL`` (default ``INFO``).

    This module used to hardcode ``level=logging.INFO`` while emitting every
    per-symbol diagnostic at DEBUG, so in CI it could report
    "Intrabar OHLC cached for 12/57 symbols" and never name the 45 that failed
    or say why. Honour the environment so a debugging run can raise verbosity
    without a code change.
    """
    raw = (os.getenv("ALPHA_LOG_LEVEL") or "INFO").strip().upper()
    resolved = logging.getLevelName(raw)
    return resolved if isinstance(resolved, int) else logging.INFO


logging.basicConfig(
    level=_resolve_log_level(),
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger("universal_resolver")

# --- per-symbol failure observability -------------------------------------
# Answers "is a crypto being looked up against a stock database, or is the
# symbol name slightly wrong?". Each record carries symbol, provider, asset
# class and reason so the answer is in the log instead of in an investigation.
_SYMBOL_FAILURES: list = []


def _log_symbol_failure(symbol, provider, reason, asset_class=None):
    """Record and emit a per-symbol resolution failure at WARNING."""
    record = {
        "symbol": str(symbol),
        "provider": str(provider),
        "asset_class": str(asset_class or "unknown"),
        "reason": str(reason)[:200],
    }
    _SYMBOL_FAILURES.append(record)
    log.warning(
        "symbol resolution failed | symbol=%s provider=%s asset_class=%s reason=%s",
        record["symbol"], record["provider"], record["asset_class"], record["reason"],
    )
    return record


def _symbol_failure_summary():
    """Emit a NAMED summary of recorded failures, deduplicated by symbol."""
    if not _SYMBOL_FAILURES:
        log.info("symbol resolution: no per-symbol failures recorded")
        return
    by_symbol = {}
    for failure in _SYMBOL_FAILURES:
        prev = by_symbol.get(failure["symbol"])
        if prev is None:
            by_symbol[failure["symbol"]] = dict(failure, attempts=1)
        else:
            prev["attempts"] += 1
    providers = defaultdict(int)
    for failure in _SYMBOL_FAILURES:
        providers[failure["provider"]] += 1
    log.warning(
        "symbol resolution: %d failure(s) across %d distinct symbol(s); by provider=%s",
        len(_SYMBOL_FAILURES), len(by_symbol), dict(providers),
    )
    for sym, rec in list(by_symbol.items())[:50]:
        log.warning(
            "  failed symbol=%s provider=%s asset_class=%s attempts=%d reason=%s",
            sym, rec["provider"], rec["asset_class"], rec["attempts"], rec["reason"],
        )

# Systems that have their own tracker and should skip universal resolution
# (unless their picks are stale > 48h)
SELF_TRACKED_SYSTEMS = {"alpha_engine", "alpha_engine_fast", "rapid_fire", "paper_trading"}
CLOSED_STATUSES = {
    "CLOSED", "RESOLVED", "TIME_EXIT", "EXPIRED",
    "TP_HIT", "SL_HIT", "TRAIL", "MAX_HOLD",
    "FORCE_CLOSED", "WON", "LOST", "FLAT",
}

# All system JSON pick sources (system_name, active_path)
# Must mirror JSON_PICK_SOURCES in dashboard_generator.py so every system's
# picks get resolved (TP/SL checked).  Systems in SELF_TRACKED_SYSTEMS are
# still listed here so that stale picks (>48h) get time-exited.
SYSTEM_SOURCES = [
    # ── Core systems ──
    ("alpha_engine",             "alpha_engine/data/active_picks.json"),
    ("battleground",             "battleground/data/active_picks.json"),
    ("mercury2",                 "mercury2/data/active_picks.json"),
    ("paper_trading",            "paper_trading/data/active_picks.json"),
    ("crypto_signal_engine",     "crypto_signal_engine/data/active_picks.json"),
    ("coinglass",                "coinglass_strategies/data/active_picks.json"),
    ("crypto_ml_edge",           "crypto_ml_edge/data/active_picks.json"),
    ("rl_agent",                 "rl_agent/data/active_picks.json"),
    ("copy_trader_intel",        "copy_trader_intel/data/active_picks.json"),
    ("copy_trader_highscore",    "copy_trader_intel/data/highscore_active_picks.json"),
    ("copy_trader_clones",       "copy_trader_intel/data/clone_active_picks.json"),
    ("copy_trader_consensus",    "copy_trader_intel/data/consensus_active_picks.json"),
    ("genome",                   "genome/data/universal_picks.json"),
    ("predictions",              "predictions/data/active_predictions.json"),
    ("super_signals",            "cross_aggregation/data/super_signals.json"),
    ("regime_terminal",          "regime_terminal/data/active_signals.json"),
    ("quan_engine",              "quan_engine/data/active_signals.json"),
    ("ml_crypto_pred",           "ml_crypto_predictor/enhanced_models/live_picks/active_picks.json"),
    ("crypto_gainer_ml",         "crypto_gainer_ml/tracker/live_picks.json"),
    ("claude_gainer_st",         "claude_gainer_ml/tracker/short_term_active.json"),
    ("fc_crypto_pro",            "data/fc_crypto_pro_picks.json"),
    # ── ML Battleground systems ──
    ("ml_bg_system_a",           "ml_battleground/system_a_filter/data/active_picks.json"),
    ("ml_bg_system_b",           "ml_battleground/system_b_regime/data/active_picks.json"),
    ("ml_bg_system_c",           "ml_battleground/system_c_deeplearn/data/active_picks.json"),
    ("ml_bg_system_d",           "ml_battleground/system_d_carry/data/active_picks.json"),
    ("ml_bg_system_e",           "ml_battleground/system_e_momentum/data/active_picks.json"),
    ("ml_bg_system_f",           "ml_battleground/system_f_clawsofdoom/data/active_picks.json"),
    ("ml_bg_ensemble",           "ml_battleground/ensemble_data/active_picks.json"),
    # ── Breakout Arena ──
    ("breakout_a_sr",            "breakout_arena/approach_a_sr_breakout/data/active_picks.json"),
    ("breakout_b_ml",            "breakout_arena/approach_b_ml_breakout/data/active_picks.json"),
    ("breakout_c_spike",         "breakout_arena/approach_c_spike_reverse/data/active_picks.json"),
    # ── DARWIN ENGINE / Genome Evolution Systems ──
    ("genetic_programmer",       "genome/data/gp_active_picks.json"),
    ("audit_ensemble",           "genome/data/ae_active_picks.json"),
    ("mape_evolver",             "genome/data/mape_active_picks.json"),
    ("ensemble_evolver",         "genome/data/ensemble_active_picks.json"),
    ("neat_neural",              "genome/data/neat_active_picks.json"),
    ("hyperparam_dna",           "genome/data/hyperparam_active_picks.json"),
    ("failure_evolver",          "genome/data/failure_evolved_picks.json"),
    ("momentum_evolver",         "genome/data/momentum_active_picks.json"),
    ("multitf_evolver",          "genome/data/multitf_active_picks.json"),
    ("contrarian_evolver",       "genome/data/contrarian_active_picks.json"),
    ("macd_dna_mutations",       "genome/data/macd_mutation_picks.json"),
    ("mutation_lab",             "genome/data/mutation_lab_picks.json"),
    ("pumpwatch_mutations",      "genome/data/pumpwatch_mutation_picks.json"),
    ("signal_engine_mutations",  "genome/data/signal_engine_mutation_picks.json"),
    ("dna_winner_picks",         "genome/data/dna_winner_picks.json"),
    ("battleground_mutations",   "genome/data/battleground_mutation_picks.json"),
    ("mega_mutation",            "genome/data/mega_mutation_picks.json"),
    ("universal_picks",          "genome/data/universal_picks.json"),
    # ── Revival systems (stale-system reviver) ──
    ("revival_all",              "genome/data/revival_all_picks.json"),
    ("revival_battleground",     "genome/data/revival_battleground_picks.json"),
    ("revival_breakout_a",       "genome/data/revival_breakout_a_pure_sr_picks.json"),
    ("revival_breakout_b",       "genome/data/revival_breakout_b_ml_picks.json"),
    ("revival_signal_engine",    "genome/data/revival_crypto_signal_engine_picks.json"),
    ("revival_kimi",             "genome/data/revival_kimi_riseoftheclaw_picks.json"),
    ("revival_mercury2",         "genome/data/revival_mercury2_picks.json"),
    ("revival_paper_trading",    "genome/data/revival_paper_trading_picks.json"),
    ("revival_breakout_spike",   "genome/data/revival_breakout_spike_picks.json"),
    ("revival_crypto_gainer_ml", "genome/data/revival_crypto_gainer_ml_picks.json"),
    ("revival_ml_system_b_regime", "genome/data/revival_ml_system_b_regime_picks.json"),
    ("revival_ml_system_c_deeplearn", "genome/data/revival_ml_system_c_deeplearn_picks.json"),
    ("trusted_genome",           "genome/data/trusted_genome_picks_live.json"),
    ("dna_rapid_fire_mutations", "genome/data/rapid_fire_mutation_picks.json"),
    ("dna_confluence_mutations", "genome/data/confluence_mutation_picks.json"),
    # ── KIMI / Rise of the Claw ──
    ("kimi_live_signals",        "KIMI_RISEOFTHECLAW/data/live_signals_now.json"),
    ("riseoftheclaw",            "riseoftheclaw/data/active_picks.json"),
    ("kimi_signal_tracking",     "riseoftheclaw/data/signal_tracking.json"),
    ("kimi_claw_research",       "KIMI_CLAW_RESEARCH_FEB162026/data/active_picks.json"),
    ("deploy_riseoftheclaw",     "deploy_riseoftheclaw/riseoftheclaw/data/active_picks.json"),
    # ── Aggregators & Cross-System ──
    ("aggregated_picks",         "data/aggregated_picks.json"),
    ("signal_aggregator",        "signal_aggregator/data/master_picks_tracker.json"),
    ("incubator_gainer",         "incubator/agents/claude_code_01/data/gainer_scores_latest.json"),
    ("incubator_battleground",   "battleground/data/incubator_signals.json"),
    ("agreement_alpha",          "ml_battleground/ensemble_data/agreement_alpha_picks.json"),
    ("chatgpt_combined",         "battleground/data/chatgpt_combined_signals.json"),
    # ── LuxAlgo Filters ──
    ("luxalgo_filters",          "battleground/data/luxalgo_active_picks.json"),
    # ── Meme Scanner & Live Spike Trader ──
    ("meme_scanner",             "data/meme_scanner_active.json"),
    ("live_spike_trader",        "data/spike_trader_active.json"),
    # ── Prop Firm Strategies ──
    ("prop_firm_strategies",     "audit_trail/data/prop_firm_picks.json"),
    # ── Alpha Engine FAST ──
    ("alpha_engine_fast",        "alpha_engine/data/active_picks_fast.json"),
    # ── Multi-Asset (forex + equity + crypto institutional) ──
    ("multi_asset",              "multi_asset/data/active_picks.json"),
    ("multi_asset_institutional","multi_asset/data/institutional_picks.json"),
    # ── Multi-asset copytrader (forward-test, CTI) ──
    ("multi_asset_copytrader",   "copy_trader_intel/data/multi_asset_picks.json"),
    ("multi_asset_copytrader",   "copy_trader_intel/data/forex_copytrader_picks.json"),
    ("multi_asset_copytrader",   "copy_trader_intel/data/futures_copytrader_picks.json"),
    ("multi_asset_copytrader",   "copy_trader_intel/data/stocks_copytrader_picks.json"),
    ("multi_asset_copytrader",   "copy_trader_intel/data/commodity_copytrader_picks.json"),
    ("multi_asset_copytrader",   "copy_trader_intel/data/bond_copytrader_picks.json"),
    ("multi_asset_copytrader",   "multi_asset/data/multi_asset_picks.json"),
    # ── Rapid Fire (NOW.py) ──
    ("rapid_fire",               "rapid_fire_data/active_picks.json"),
    # ── Stock & Multi-Asset competitions ──
    ("stocks_competition",       "STOCKS/competition/forward_picks.json"),
    ("stocks_crypto_comp",       "STOCKS/competition/competition-crypto.json"),
    ("stocks_forex_comp",        "STOCKS/competition/competition-forex.json"),
    ("stocks_penny_comp",        "STOCKS/competition/competition-penny_stocks.json"),
    ("stocks_meme_comp",         "STOCKS/competition/competition-meme_coins.json"),
    ("goldmine_stocks",          "data/goldmine/stock_picks.json"),
    ("goldmine_meme",            "data/goldmine/meme_winners.json"),
    ("goldmine_unified",         "data/goldmine/unified_picks.json"),
    # ── ABC Forward Test ──
    ("abc_forward_a",            "ml_battleground/abc_forward_test/data/approach_a_picks.json"),
    ("abc_forward_b",            "ml_battleground/abc_forward_test/data/approach_b_picks.json"),
    ("abc_forward_c",            "ml_battleground/abc_forward_test/data/approach_c_picks.json"),
    # ── ML Crypto Predictor v1.2 archive ──
    ("ml_crypto_pred_v12",       "ml_crypto_predictor/enhanced_models/live_picks/archive_v1.2/active_picks.json"),
    # ── Signal Validation DB ──
    ("signal_validation",        "signals_database.json"),
    # ── Incubator forward signals ──
    ("incubator_fwd",            "incubator/backtest_results/forward_signals.json"),  # canonical label (refs #2472); JSON file name unchanged
    # ── Prediction market agents ──
    ("polymarket_signals",       "alpha_engine/data/polymarket_signals.json"),
    ("pm_momentum_signals",      "prediction_market_agents/data/momentum_signals.json"),
    ("pm_whale_signals",         "prediction_market_agents/data/whale_signals.json"),
    ("pm_kalshi_signals",        "prediction_market_agents/data/kalshi_signals.json"),
    ("pm_kalshi_re_signals",     "alpha_engine/data/kalshi_signals.json"),
    ("pm_polymarket_re_signals",  "alpha_engine/data/polymarket_signals.json"),
    # ── Kalshi + Polymarket macro contracts (Fed/GDP/CPI/indices/yields) ──
    # Binary contracts settle on outcome (pm_contract_resolver), not price TP/SL.
    # Read the tracked alpha_engine mirror: the agents/data envelope name matches
    # the `**/data/*_signals.json` gitignore and would not be committed by CI.
    ("pm_macro_expansion",       "alpha_engine/data/pm_macro_expansion_picks.json"),
    # ── AI Challenge Curators ──
    ("ai_challenge_claude",          "audit_dashboard/data/ai_challenge_claude_active_picks.json"),
    ("ai_challenge_grok",            "audit_dashboard/data/ai_challenge_grok_active_picks.json"),
    ("ai_challenge_kimi_moonshot",   "audit_dashboard/data/ai_challenge_kimi_moonshot_active_picks.json"),
    ("ai_challenge_antigravity",     "audit_dashboard/data/ai_challenge_antigravity_active_picks.json"),
    ("ai_challenge_mercury",         "audit_dashboard/data/ai_challenge_mercury_active_picks.json"),
    ("ai_challenge_predictable",     "audit_dashboard/data/ai_challenge_predictable_active_picks.json"),
    ("ai_challenge_scanner",         "audit_dashboard/data/ai_challenge_scanner_active_picks.json"),
    # ── Proven Strategies (backtested, research-backed) ──
    ("proven_strategies",            "proven_strategies/data/proven_strategy_picks.json"),
    # ── TradingAgents multi-role LLM consensus (B23 wireup, 2026-05-01)
    # PR #544 added the emitter; PR #582 registered ueps_picks.json in
    # JSON_PICK_SOURCES (dashboard) but tradingagents was never registered
    # here in SYSTEM_SOURCES (resolver).  Without this entry, the resolver
    # never tracks TP/SL/TIME_EXIT outcomes for tradingagents picks —
    # they would stay permanently OPEN.
    ("tradingagents",                "alpha_engine/data/tradingagents_picks.json"),
    # ── STOCKSUNIFY2 equity picks (top-7 swarm #1 2026-05-08) ──
    # Registered in dashboard_generator.py JSON_PICK_SOURCES since 2026-05-08
    # but was MISSING from SYSTEM_SOURCES — picks never got TP/SL/TIME_EXIT
    # resolution.  Fix: phase 1, 2026-05-09.
    ("stocksunify2",                   "audit_dashboard/data/stocksunify2_active_picks.json"),
    # ── Additional systems registered in JSON_PICK_SOURCES but missing here ──
    ("skyrocket_detector",             "data/skyrocket_active.json"),
    ("ueps",                            "audit_dashboard/data/ueps_picks.json"),
    ("penny_screener",                  "data/penny_screener_active.json"),
    ("cot_positioning",                 "data/cot_positioning_active.json"),
    # ── FOREX/FUTURES orphan-source retrofit (Tier-4 #10, 2026-05-19) ──
    # alpha_engine/outcome_resolver.py writes audit_dashboard/data/forex_futures_picks.json
    # on every resolver run, and dashboard_generator.py JSON_PICK_SOURCES reads it
    # (tagged orphan_emitter_forex_futures via ORPHAN_EMITTER_SOURCES) — but it was
    # MISSING from SYSTEM_SOURCES here, so the universal resolver never time-exited
    # its stale FUTURES picks (DB_PICK_TRACEBACK_2026-05-18.md §5: ~86% of FUTURES
    # rows from this file's emitter sat OPEN 17-37 days, far past the 96h FUTURES
    # max-hold). outcome_resolver resolves the TP/SL path; this entry adds the
    # universal resolver's no-live-price TIME_EXIT fallback as a backstop so the
    # past-max-hold OPEN backlog closes out. Mirrors the tradingagents/stocksunify2
    # retrofit pattern above.
    ("forex_futures_orphan",            "audit_dashboard/data/forex_futures_picks.json"),
    # ── ML Strategy Reviver inverse sleeve (2026-06-06) ──
    # Registered in JSON_PICK_SOURCES but was missing here — inverse_ml picks
    # never got TP/SL/TIME_EXIT resolution on the standalone reviver file.
    ("ml_strategy_reviver_inverse",     "alpha_engine/data/ml_reviver_picks.json"),
    # ── WIRED_IN childlike-airport shadow cards (2026-11-15) ──
    # Dashboard JSON_PICK_SOURCES reads the same active file. Without this
    # entry the cards stay OPEN forever (tradingagents/stocksunify2 pattern).
    ("wired_in_childlike",              "audit_dashboard/data/wired_in_childlike_active_picks.json"),
]


def _float(v):
    try:
        return float(v) if v else 0.0
    except (ValueError, TypeError):
        return 0.0


def _priceless_close(exit_price, entry=None) -> bool:
    """True when a close carries no trustworthy price and must NOT be published
    as a measured result.

    2026-10-18: 38 TIME_EXIT rows landed in recent_closed with
    ``exit_price=0.0`` + ``pnl_pct=0.0`` (29 FOREX, 9 EQUITY, all stocksunify2,
    all closed 02:01:53Z). A zero exit price means the price fetch failed, and a
    zero PnL alongside it is arithmetic on that failure — not a flat trade. Same
    class of defect the 2026-10-17 honesty fix addressed for the no-live-price
    path, but reachable whenever a caller passes a falsy price or a missing
    entry. Consumers must see ``None`` (unmeasured) instead of a fake 0%.
    """
    def _bad(v):
        if v is None:
            return True
        try:
            return float(v) <= 0
        except (TypeError, ValueError):
            return True
    return _bad(exit_price) or _bad(entry)


def _compute_pnl(entry: float, exit_price: float, direction: str) -> float:
    """Compute PnL % with zero-safeguard fallback.

    If the rounded PnL computes to exactly 0.0 for a resolved pick,
    fallback to the unrounded formula so that WON/LOST picks do not
    end up with zero PnL in at_pick_outcomes.
    """
    if not entry or entry <= 0:
        return 0.0
    mult = 1.0 if direction == "LONG" else -1.0
    pnl = round(((exit_price - entry) / entry) * 100 * mult, 2)
    if pnl == 0.0:
        fallback = ((exit_price - entry) / entry) * 100 * mult
        if fallback != 0.0:
            log.warning(
                "[ZERO-PNL-SAFEGUARD] PnL computed as 0.0 for %s pick "
                "(entry=%s exit=%s). Fallback recompute: %.4f%%",
                direction, entry, exit_price, fallback,
            )
            return fallback
    return pnl


_PREDICTION_MARKET_SYSTEMS = {
    "polymarket_signals",
    "pm_momentum_signals",
    "pm_whale_signals",
    "pm_kalshi_signals",
    "pm_macro_expansion",
}


# CoinGecko symbol mapping (for failover when Binance is geo-blocked)
_CG_MAP = {
    "BTCUSDT": "bitcoin", "ETHUSDT": "ethereum", "SOLUSDT": "solana",
    "BNBUSDT": "binancecoin", "XRPUSDT": "ripple", "DOGEUSDT": "dogecoin",
    "ADAUSDT": "cardano", "AVAXUSDT": "avalanche-2", "DOTUSDT": "polkadot",
    "LINKUSDT": "chainlink", "MATICUSDT": "matic-network", "LTCUSDT": "litecoin",
    "NEARUSDT": "near", "ATOMUSDT": "cosmos", "APTUSDT": "aptos",
    "ARBUSDT": "arbitrum", "OPUSDT": "optimism", "SUIUSDT": "sui",
    "TRXUSDT": "tron", "SHIBUSDT": "shiba-inu", "PEPEUSDT": "pepe",
    "RENDERUSDT": "render-token", "FETUSDT": "fetch-ai", "INJUSDT": "injective-protocol",
    "FILUSDT": "filecoin", "GALAUSDT": "gala", "WLDUSDT": "worldcoin-wld",
    "HBARUSDT": "hedera-hashgraph", "SEIUSDT": "sei-network", "KASUSDT": "kaspa",
    "WIFUSDT": "dogwifcoin", "BONKUSDT": "bonk", "FLOKIUSDT": "floki",
    "UNIUSDT": "uniswap", "AAVEUSDT": "aave",
}


def _fetch_prices_failover():
    """Fetch prices with multi-API failover chain.
    Order: Binance → Binance.us → data-api → Bybit, then backfill gaps with
    CoinGecko and CryptoCompare for symbols missing from the primary source.
    Returns {SYMBOL: price} dict."""
    prices = {}
    primary_source = None

    # 1. Binance (multiple hosts for region failover)
    for host in ("api.binance.com", "api1.binance.com", "api2.binance.com",
                 "api.binance.us", "data-api.binance.vision"):
        try:
            req = urllib.request.Request(
                f"https://{host}/api/v3/ticker/price",
                headers={"User-Agent": "UniversalResolver/1.0"}
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read())
            prices = {t["symbol"]: float(t["price"]) for t in data if "symbol" in t and "price" in t}
            if prices:
                primary_source = host
                break
        except Exception as e:
            log.warning("Binance %s failed: %s", host, e)

    # 2. Bybit (no geo-block issues)
    if not prices:
        try:
            req = urllib.request.Request(
                "https://api.bybit.com/v5/market/tickers?category=spot",
                headers={"User-Agent": "UniversalResolver/1.0"}
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read())
            for t in data.get("result", {}).get("list", []):
                sym = t.get("symbol", "")
                lp = t.get("lastPrice")
                if sym and lp:
                    prices[sym] = float(lp)
            if prices:
                primary_source = "Bybit"
        except Exception as e:
            log.warning("Bybit failed: %s", e)

    if primary_source:
        log.info("Primary prices from %s: %d tickers", primary_source, len(prices))

    # 3. CoinGecko backfill for symbols missing from the primary source.
    try:
        ids_str = ",".join(set(_CG_MAP.values()))
        url = f"https://api.coingecko.com/api/v3/simple/price?ids={ids_str}&vs_currencies=usd"
        req = urllib.request.Request(url, headers={"User-Agent": "UniversalResolver/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
        id_to_sym = {v: k for k, v in _CG_MAP.items()}
        cg_filled = 0
        for cg_id, price_data in data.items():
            sym = id_to_sym.get(cg_id)
            if sym and sym not in prices and "usd" in price_data:
                prices[sym] = float(price_data["usd"])
                cg_filled += 1
        if cg_filled:
            log.info("CoinGecko backfilled %d missing symbols", cg_filled)
        elif not primary_source and prices:
            log.info("Prices from CoinGecko: %d tickers", len(prices))
    except Exception as e:
        log.warning("CoinGecko failed: %s", e)

    # 4. CryptoCompare final backfill for any still-missing mapped symbols.
    try:
        bases = list({sym.replace("USDT", "") for sym in _CG_MAP.keys()})
        url = f"https://min-api.cryptocompare.com/data/pricemulti?fsyms={','.join(bases[:30])}&tsyms=USD"
        req = urllib.request.Request(url, headers={"User-Agent": "UniversalResolver/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
        cc_filled = 0
        for base, obj in data.items():
            if isinstance(obj, dict) and "USD" in obj:
                sym = base + "USDT"
                if sym not in prices:
                    prices[sym] = float(obj["USD"])
                    cc_filled += 1
        if cc_filled:
            log.info("CryptoCompare backfilled %d missing symbols", cc_filled)
        elif not primary_source and prices:
            log.info("Prices from CryptoCompare: %d tickers", len(prices))
    except Exception as e:
        log.warning("CryptoCompare failed: %s", e)

    if prices:
        return prices

    log.error("ALL price APIs failed — no live prices available")
    return prices


# ── Venue routing (FUP-10) ──────────────────────────────────────────────────
#
# HISTORY / WHY THIS EXISTS
# -------------------------
# Until this change, routing was a single boolean driven by
# ``_is_non_crypto_symbol()``, which returned True only for ``=F`` / ``=X``
# suffixed symbols or for membership in a hardcoded 64-ticker allowlist. Every
# symbol that failed that test -- INCLUDING every real equity, ETF, bond and
# spot-FX name not on the list -- silently fell through to the Binance/Bybit
# crypto path, where it could never resolve. The failure was swallowed by a
# ``log.debug`` inside the OHLC pre-fetch loop, so the only visible symptom was
# picks quietly never resolving.
#
# MEASURED REPAIR (2026-12-01, over all 97 live SYSTEM_SOURCES payloads,
# 5,286 pick rows): 646 rows across 46 distinct symbols were routed to Binance
# despite being non-crypto. Of those, 329 rows were spot-FX / currency-ETF
# proxies (UUP 74, FXA 63, FXC 56, FXY 26, FXF 26, CEW 25, FXE 24, UDN 19,
# FXB 16), 95 were hyphenated fiat pairs (GBP-USD, EUR-USD, USD-JPY, AUD-USD,
# USD-CHF), ~200 were ordinary US equities absent from the allowlist
# (LIN 42, ADBE 30, ACN 21, AVGO 19, COST 21, CRM 17, TMO 5, MCD 5, plus
# penny/equity names), 1 was a bond ETF (SHY), and 4 were prediction-market
# instruments that belong to neither venue.
#
# DESIGN
# ------
# Routing is now a positive VENUE decision, resolved in a fixed priority order.
# Two invariants hold: a crypto-shaped symbol never reaches a stock venue, and a
# non-crypto-shaped symbol never reaches Binance. Symbols we cannot classify
# resolve to ``VENUE_UNROUTABLE`` and are deliberately sent to NO venue rather
# than guessing (the old code guessed "crypto", which is how this whole class of
# defect stayed invisible).
VENUE_CRYPTO = "CRYPTO"                    # Binance / Bybit / CoinGecko family
VENUE_YFINANCE = "YFINANCE"                # equities, ETFs, bonds, FX, futures
VENUE_PREDICTION = "PREDICTION_MARKET"     # Polymarket / Kalshi -- no OHLC venue
VENUE_UNROUTABLE = "UNROUTABLE"            # not a priced instrument at all

_YFINANCE_SUFFIXES = {"=F", "=X"}

# ISO-4217 codes used to recognise spot-FX pairs written without a suffix.
_FIAT_CODES = {
    "USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD",
    "SEK", "NOK", "DKK", "SGD", "HKD", "MXN", "ZAR", "TRY",
}

# Quote assets that make a symbol unambiguously a crypto pair.
_CRYPTO_QUOTES = ("USDT", "BUSD", "USDC", "FDUSD", "TUSD", "USDP", "DAI")

# asset_class values that mean "resolvable via yfinance".
_YFINANCE_ASSET_CLASSES = {
    "STOCK", "STOCKS", "EQUITY", "EQUITIES", "PENNY_STOCK", "PENNY_STOCKS",
    "ETF", "ETFS", "BOND", "BONDS", "FIXED_INCOME", "COMMODITY",
    "COMMODITIES", "FOREX", "FX", "FUTURES", "FUTURE", "INDEX", "INDICES",
}

# Last-resort allowlist for non-crypto tickers whose payload carries NO
# asset_class. Expanded with the names measured as misrouted on 2026-12-01.
# TODO(FUP-14): delete this once the canonical symbol registry exists and is the
# only input to routing. This set exists purely because ~1% of rows are
# class-less; it is NOT the decision mechanism any more.
_FALLBACK_NON_CRYPTO_TICKERS = {
    # mega/large-cap equities
    "SPY", "QQQ", "IWM", "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META",
    "TSLA", "JPM", "V", "JNJ", "WMT", "PG", "XOM", "UNH", "HD", "KO", "PEP",
    "CVX", "MRK", "ABBV", "SOFI", "NIO", "PLTR", "MARA", "RIOT", "IONQ",
    "LCID", "RIVN", "HOOD", "OPEN", "CLOV", "BB", "NOK", "SNDL", "AMC",
    "COIN", "MSTR", "BA", "GS", "MA", "AMD", "NFLX", "DIS",
    # measured misses, 2026-12-01
    "LIN", "ADBE", "ACN", "AVGO", "COST", "CRM", "TMO", "MCD", "LLY",
    "PATH", "DNA", "JOBY", "CRIS", "JAGX", "SKLZ", "ATER", "WKHS", "WKSP",
    "ANY", "EBON", "CTRM", "GREE", "BNGO", "GME", "XBI",
    # sector / bond ETFs
    "XLK", "XLF", "XLE", "XLV", "XLP", "XLY", "XLI", "XLB", "XLC", "XLRE",
    "XLU", "GLD", "SLV", "TLT", "IEF", "SHY", "HYG", "LQD", "JNK", "TIP",
    "BND", "AGG", "DBC", "USO", "UNG", "SOXX", "SMH", "ARKK", "EEM", "EFA",
    # spot-FX / currency-ETF proxies
    "UUP", "UDN", "FXA", "FXB", "FXC", "FXD", "FXE", "FXF", "FXY", "CEW",
}

# Prediction-market instruments are priced on a venue we do not fetch from.
_PREDICTION_MARKET_CLASSES = {"PREDICTION_MARKET", "PREDICTION", "POLYMARKET", "KALSHI"}


def _symbol_core(sym: str) -> str:
    """Uppercase and strip separators, for shape tests only."""
    return sym.strip().upper().replace("-", "").replace("_", "").replace("/", "")


def _looks_like_crypto(sym: str) -> bool:
    """Shape test: is this unambiguously a crypto pair?

    Deliberately conservative. ``EURUSD`` must NOT match (fiat pair), while
    ``BTCUSD`` and ``SOLUSDT`` must.
    """
    core = _symbol_core(sym)
    if not core:
        return False
    if any(core.endswith(q) for q in _CRYPTO_QUOTES):
        return True
    if core.endswith("USD"):
        if len(core) == 6 and core[:3] in _FIAT_CODES and core[3:] in _FIAT_CODES:
            return False  # fiat/fiat
        if len(core) == 6 and core[:3] in _FIAT_CODES:
            return False  # EURUSDx style, still fiat-led
        return True
    return False


def _looks_like_fiat_pair(sym: str) -> bool:
    """``GBP-USD``, ``EURUSD``, ``USD/JPY`` -- six fiat letters in two halves."""
    core = _symbol_core(sym)
    return (len(core) == 6 and core.isalpha()
            and core[:3] in _FIAT_CODES and core[3:] in _FIAT_CODES)


def _resolve_venue(sym: str, asset_class: str | None = None) -> str:
    """Decide which price venue a symbol belongs to.

    Priority order (first match wins):
      1. ``=F`` / ``=X`` suffix            -> YFINANCE  (futures / spot FX)
      2. crypto shape                      -> CRYPTO    (crypto always wins)
      3. six-letter fiat pair              -> YFINANCE  (spot FX)
      4. asset_class == prediction market  -> PREDICTION
      5. asset_class in yfinance classes   -> YFINANCE
      6. curated fallback ticker           -> YFINANCE
      7. otherwise                         -> UNROUTABLE

    Shape beats asset_class on purpose: some sources label a genuine equity
    (``COIN``, ``MSTR``, ``RIOT``, ``TSLA``, ``AMC``, ``GME``) with
    ``asset_class="CRYPTO"`` because it is a crypto-adjacent trade. Those
    resolve on a stock venue, not Binance, so the label must not override shape.
    """
    if not sym or not isinstance(sym, str):
        return VENUE_UNROUTABLE

    raw = sym.strip().upper()

    # 1. explicit yfinance suffixes
    if any(raw.endswith(s) for s in _YFINANCE_SUFFIXES):
        return VENUE_YFINANCE

    # 2. crypto shape (never allowed to reach a stock venue)
    if _looks_like_crypto(raw):
        return VENUE_CRYPTO

    # 3. spot FX written without a suffix
    if _looks_like_fiat_pair(raw):
        return VENUE_YFINANCE

    ac = (asset_class or "").strip().upper()

    # 4. prediction markets are priced elsewhere entirely
    if ac in _PREDICTION_MARKET_CLASSES:
        return VENUE_PREDICTION

    # 5. the payload told us what it is
    if ac in _YFINANCE_ASSET_CLASSES:
        return VENUE_YFINANCE

    # 6. last resort: known non-crypto ticker with no asset_class
    base = raw.replace("=F", "").replace("=X", "")
    if base in _FALLBACK_NON_CRYPTO_TICKERS:
        return VENUE_YFINANCE

    # 7. we genuinely do not know -- send it nowhere rather than to Binance
    return VENUE_UNROUTABLE


def _is_non_crypto_symbol(sym: str, asset_class: str | None = None) -> bool:
    """True when the symbol must NOT be sent to a crypto venue.

    Kept as a thin wrapper over :func:`_resolve_venue` so both historical call
    sites keep working. Anything that is not ``VENUE_CRYPTO`` returns True:
    routing an unclassifiable symbol away from Binance is the whole point of
    FUP-10, and callers already log when a non-crypto fetch yields no bars.
    """
    return _resolve_venue(sym, asset_class) != VENUE_CRYPTO


def _fetch_yfinance_prices(symbols: list[str]) -> dict[str, float]:
    """Fetch prices for non-crypto symbols via yfinance (batch).

    Returns {symbol: price} dict for successfully fetched symbols.
    """
    if not symbols:
        return {}
    try:
        import yfinance as yf
    except ImportError:
        log.error("yfinance not installed — every non-crypto symbol will fail to resolve")
        return {}

    prices = {}
    try:
        # Batch download for efficiency
        data = yf.download(symbols, period="1d", interval="1d",
                           progress=False, threads=True)
        if data is not None and not data.empty:
            if len(symbols) == 1:
                # Single symbol: data is flat
                if "Close" in data.columns and len(data) > 0:
                    prices[symbols[0]] = float(data["Close"].iloc[-1])
            else:
                # Multi symbol: data is multi-indexed
                for sym in symbols:
                    try:
                        close = data[sym]["Close"] if sym in data.columns.get_level_values(0) else None
                        if close is not None and len(close.dropna()) > 0:
                            prices[sym] = float(close.dropna().iloc[-1])
                    except Exception:
                        pass
        if prices:
            log.info("yfinance fetched %d non-crypto prices (%s...)",
                     len(prices), list(prices.keys())[:3])
    except Exception as e:
        log.warning("yfinance batch fetch failed: %s", e)

    # Fallback: individual fetches for missing symbols
    missing = [s for s in symbols if s not in prices]
    for sym in missing[:10]:  # Cap at 10 individual fetches
        try:
            import yfinance as yf
            ticker = yf.Ticker(sym)
            hist = ticker.history(period="1d")
            if hist is not None and not hist.empty:
                prices[sym] = float(hist["Close"].iloc[-1])
        except Exception:
            pass

    return prices


def _fetch_yfinance_ohlcv(symbol: str, period: str = "5d", interval: str = "1h") -> list[dict]:
    """Fetch intrabar OHLCV for a non-crypto symbol via yfinance.

    Returns list of {open, high, low, close, volume} dicts sorted by time.
    Used for intrabar TP/SL checking (not just daily close).
    """
    try:
        import yfinance as yf
    except ImportError:
        return []

    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period=period, interval=interval, progress=False)
        if hist is None or hist.empty:
            return []

        bars = []
        for idx, row in hist.iterrows():
            # bar timestamp (ms) for entry-anchored resolution (Bug 1A). yfinance intraday index
            # is tz-aware; localize to UTC if naive so we don't silently shift by the local offset.
            try:
                _i = idx.tz_localize("UTC") if getattr(idx, "tzinfo", None) is None else idx
                _ts = int(_i.timestamp() * 1000)
            except Exception:
                _ts = None
            bars.append({
                "timestamp": _ts,
                "open": float(row.get("Open", 0)),
                "high": float(row.get("High", 0)),
                "low": float(row.get("Low", 0)),
                "close": float(row.get("Close", 0)),
                "volume": float(row.get("Volume", 0)),
            })
        if bars:
            log.debug("  yfinance intrabar: %s -> %d bars (%s)", symbol, len(bars), interval)
        return bars
    except Exception as e:
        _log_symbol_failure(symbol, "yfinance", e, asset_class="non-crypto")
        return []


def _fetch_binance_klines_ohlcv(symbol: str, interval: str = "1h", limit: int = 48) -> list[dict]:
    """Fetch intrabar OHLCV for crypto symbols via Binance klines.

    Returns list of {open, high, low, close, volume} dicts sorted by time.
    Uses 4-mirror failover. Used for intrabar TP/SL checking on crypto picks.
    """
    # 2026-12-07: this list used only the four global Binance hosts. GitHub's
    # hosted runners are US-region, and every one of those four answers
    # HTTP 451 ("Unavailable For Legal Reasons") there — measured on run
    # 47741780111: 539 intrabar fetches failed, 186 distinct crypto symbols
    # could not be priced intrabar, and the run still exited 0 because the
    # failures are logged at WARNING. `api.binance.us` and
    # `data-api.binance.vision` are the two endpoints that do answer from a
    # US runner (both return 200), and `_fetch_prices_failover` above already
    # relies on them. Keep them ahead of nothing: order only affects latency.
    hosts = (
        "api.binance.com", "api1.binance.com",
        "api2.binance.com", "api3.binance.com",
        "api.binance.us", "data-api.binance.vision",
    )
    for host in hosts:
        try:
            url = f"https://{host}/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}"
            req = urllib.request.Request(url, headers={"User-Agent": "UniversalResolver/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read())
            if not data or not isinstance(data, list):
                continue
            bars = []
            for k in data:
                # Binance kline format: [open_time, open, high, low, close, volume, ...]
                if len(k) < 5:
                    continue
                bars.append({
                    "timestamp": int(k[0]),  # open_time ms — for entry-anchored resolution (Bug 1A)
                    "open": float(k[1]),
                    "high": float(k[2]),
                    "low": float(k[3]),
                    "close": float(k[4]),
                    "volume": float(k[5]) if len(k) > 5 else 0,
                })
            if bars:
                log.debug("  binance intrabar: %s -> %d bars (%s)", symbol, len(bars), interval)
                return bars
        except Exception as e:
            _log_symbol_failure(symbol, f"binance:{host}", e, asset_class="crypto")
            continue
    return []


def _parse_ts_ms(ts_str):
    """Robust ISO-8601 -> epoch-ms (UTC), incl. '+00:00'/'-05:00' offsets and 'Z'.
    Returns int ms or None. Used ONLY by the entry-anchored intrabar path so the shared
    _parse_timestamp() and the flag-OFF behavior stay byte-identical. (2026-06-10 Bug 1A.)"""
    if not ts_str:
        return None
    s = str(ts_str).strip()
    try:
        iso = (s[:-1] + "+00:00") if s.endswith("Z") else s
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.astimezone(timezone.utc).timestamp() * 1000)
    except (ValueError, TypeError):
        pass
    dt = _parse_timestamp(ts_str)
    return int(dt.timestamp() * 1000) if dt else None


# Entry-anchored resolution (Bug 1A) is gated OFF by default so production behavior is
# byte-identical until a reviewed shadow-diff (PR2). Flip RESOLVER_ENTRY_ANCHORED=1 to enable.
# PR2 (2026-06-10): default flipped ON after the pre-registered shadow-diff PASSED
# (reports/shadow_diff_entry_anchored_2026-06-10.json: T1 flip-rate 29.4%<=30, T2 78%<=90,
# T3 no class WR inflation; 60/77 stale-window CRYPTO picks now honestly degrade to tagged
# close_approx instead of fake-resolving). Historical rows: left as-is + /audit dispute
# banners (recorded decision). Set RESOLVER_ENTRY_ANCHORED=0 to roll back instantly.
_ENTRY_ANCHORED = os.environ.get("RESOLVER_ENTRY_ANCHORED", "1").strip() == "1"

# Gap-aware fills (2026-11-14). A bar whose range spans the stop proves the level
# traded, but it does NOT prove we filled there: if the bar OPENED beyond the
# level, a resting stop filled at the open, not at the level. The pre-2026-11-14
# code returned the level unconditionally, which understated stop losses on
# gap-down bars (and overstated TP gains on gap-up bars). Default ON: filling at
# the touched level across a gap is not a defensible fill model. Set
# RESOLVER_GAP_AWARE_FILL=0 to restore legacy byte-identical behaviour.
_GAP_AWARE_FILL = os.environ.get("RESOLVER_GAP_AWARE_FILL", "1").strip() == "1"


def _gap_fill_price(bar_open, level, long_side: bool, is_stop: bool):
    """Price a resting order would fill at inside a bar that breached ``level``.

    Gap through the level  -> fill at the bar open (worse for a stop, better for
                              a take-profit: both are what actually happens)
    Otherwise              -> fill at the level itself

    Flag OFF or unusable open -> return the level unchanged (legacy behaviour).
    """
    if not _GAP_AWARE_FILL or not level or not bar_open:
        return level
    try:
        o = float(bar_open)
        lvl = float(level)
    except (TypeError, ValueError):
        return level
    if o <= 0:
        return level
    if is_stop:
        if (long_side and o < lvl) or (not long_side and o > lvl):
            return o
    else:
        if (long_side and o > lvl) or (not long_side and o < lvl):
            return o
    return level


def _check_tp_sl_intrabar(pick: dict, ohlcv_bars: list[dict]):
    """Check TP/SL against intrabar OHLC data (not just close price).

    Returns (reason, exit_price, pnl_pct) or None — 3-tuple contract preserved (the sole caller
    strict-unpacks it); ambiguous/bad-geometry are carried on the pick dict.

    When RESOLVER_ENTRY_ANCHORED=1 (Bug 1A fix): a valid-geometry guard + a pre-entry-bar filter +
    a partial-window degrade (earliest bar after entry -> None -> caller's close_approx) eliminate
    the stale-window look-ahead. Bars are also bounded at the pick's max-hold horizon (2026-12-19),
    so a touch after the position would have time-exited can not be reported as TP/SL.
    Flag OFF = legacy behavior, byte-identical.
    """
    direction = pick["direction"]
    entry = pick["entry_price"]
    tp = pick.get("take_profit", 0)
    sl = pick.get("stop_loss", 0)

    if not entry or (not tp and not sl):
        return None

    bars = ohlcv_bars
    if _ENTRY_ANCHORED:
        d = (direction or "LONG").upper()
        # Bug 1C: bad-geometry guard — LONG needs sl<entry<tp, SHORT needs tp<entry<sl.
        if d in ("LONG", "BUY"):
            if (sl and sl >= entry) or (tp and tp <= entry):
                pick["_intrabar_bad_geometry"] = True
                return None
        else:
            if (sl and sl <= entry) or (tp and tp >= entry):
                pick["_intrabar_bad_geometry"] = True
                return None
        # Entry-anchored window. Unparseable entry -> None (close_approx), NEVER unfiltered.
        entry_ms = _parse_ts_ms(pick.get("timestamp"))
        if entry_ms is None:
            return None
        stamped = [b["timestamp"] for b in ohlcv_bars if b.get("timestamp") is not None]
        if stamped:
            # Partial-window degrade: earliest available bar starts after entry (+1h tol) ->
            # early bars where first-touch may have happened are missing -> do not fake-resolve.
            if min(stamped) > entry_ms + 3_600_000:
                return None
            # Keep bars at/after entry (open_time >= entry_ms drops the partial entry bar);
            # un-stamped bars are KEPT (defensive — preserves un-stamped sources).
            bars = [b for b in ohlcv_bars if b.get("timestamp") is None or b["timestamp"] >= entry_ms]
            if not bars:
                pick["_intrabar_no_postentry_bars"] = True
                return None
            # Horizon bound (2026-12-19): a touch after the pick's max-hold is not a
            # TP/SL resolution - the position would already have closed at time exit,
            # so a later TP can not win and a later SL can not lose. Bars are kept
            # only while their open time is before the horizon; the bar straddling
            # the horizon is dropped because an intra-bar hit inside it can not be
            # proven to pre-date expiry (SL-first ordering would otherwise credit a
            # post-horizon stop just as happily as a post-horizon target).
            expiry_ms = entry_ms + int(_max_hold_hours_for(pick)) * 3_600_000
            bars = [b for b in bars if b.get("timestamp") is None or b["timestamp"] < expiry_ms]

    for bar in bars:
        high = bar.get("high", 0)
        low = bar.get("low", 0)
        bar_open = bar.get("open", 0)
        if not high or not low:
            continue

        # SL-first conservative ordering (mirrors tournament's _scan_bars_for_touch).
        if direction == "LONG":
            sl_hit = bool(sl and low <= sl)
            tp_hit = bool(tp and high >= tp)
            if _ENTRY_ANCHORED and sl_hit and tp_hit:
                pick["_intrabar_ambiguous"] = True
            if sl_hit:
                fill = _gap_fill_price(bar_open, sl, True, True)
                if fill != sl:
                    pick["_intrabar_fill_basis"] = "gap_through"
                return ("SL_HIT", fill, _compute_pnl(entry, fill, direction))
            if tp_hit:
                fill = _gap_fill_price(bar_open, tp, True, False)
                if fill != tp:
                    pick["_intrabar_fill_basis"] = "gap_through"
                return ("TP_HIT", fill, _compute_pnl(entry, fill, direction))
        else:  # SHORT
            sl_hit = bool(sl and high >= sl)
            tp_hit = bool(tp and low <= tp)
            if _ENTRY_ANCHORED and sl_hit and tp_hit:
                pick["_intrabar_ambiguous"] = True
            if sl_hit:
                fill = _gap_fill_price(bar_open, sl, False, True)
                if fill != sl:
                    pick["_intrabar_fill_basis"] = "gap_through"
                return ("SL_HIT", fill, _compute_pnl(entry, fill, direction))
            if tp_hit:
                fill = _gap_fill_price(bar_open, tp, False, False)
                if fill != tp:
                    pick["_intrabar_fill_basis"] = "gap_through"
                return ("TP_HIT", fill, _compute_pnl(entry, fill, direction))

    return None


def _per_pick_price(pick, norm_sym, ohlc_bars_cache, current_price, not_after_ms=None):
    """Resolve a PER-PICK reference price instead of reusing one frozen
    snapshot for every pick of a symbol (Bug: frozen-exit stamping).

    The old main() loop fetched prices once per run (line ~1117) and stamped
    the same ``current_price`` onto every unresolved pick of that symbol
    (line ~1265). When several picks of the same symbol resolved in one run,
    they all received the identical exit price + resolved_at -> fake clustered
    "wins" (artifact cells). This helper returns a pick-specific price:

      1. Prefers the latest intrabar OHLC bar whose open time is >= the pick's
         entry timestamp (entry-anchored; avoids stale-window look-ahead).
      2. Falls back to the global live snapshot ONLY when no usable bar exists —
         byte-identical to legacy behavior in that case.

    Returns a float price, or the passed ``current_price`` (may be None).

    ``not_after_ms`` (2026-12-19, TIME_EXIT pricing): when given, only bars in
    ``[entry, not_after_ms]`` are considered and the LAST usable close wins -
    the price at expiry, not the first bar's close. Without it the first
    at/after-entry close is the entry-anchored snapshot (close_approx path).
    """
    bars = ohlc_bars_cache.get(norm_sym) or []
    entry_ms = _parse_ts_ms(pick.get("timestamp"))
    if entry_ms is not None and bars:
        if not_after_ms is None:
            # Chronological: the FIRST bar at/after entry is the pick's own close
            # (entry-anchored; different entries anchor to different bars, so each
            # pick resolves against its own price, not one shared snapshot).
            for b in bars:
                ts = b.get("timestamp")
                if ts is not None and ts >= entry_ms:
                    close = b.get("close")
                    if close:
                        return float(close)
        else:
            # Horizon-bounded: the last close inside the hold window is the one
            # a time exit would actually have filled at.
            anchor = None
            for b in bars:
                ts = b.get("timestamp")
                if ts is None or ts < entry_ms or ts > not_after_ms:
                    continue
                close = b.get("close")
                if close:
                    anchor = float(close)
            if anchor is not None:
                return anchor
    return current_price


def _normalize_symbol(sym):
    """Normalize symbol for price lookup (BTC-USD -> BTCUSDT)."""
    if not sym:
        return sym
    s = sym.strip().upper().replace("-", "").replace("_", "").replace("/", "")
    # 2026-05-19: yfinance-suffixed symbols already correct.
    if s.endswith("=X") or s.endswith("=F"):
        return s
    # FOREX guard: 6-char symbol with both halves fiat = forex pair (EURUSD),
    # NOT crypto (BTCUSD). Appending T mangled it -> EURUSDT -> yfinance no_price.
    _FIAT = {"USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD"}
    if len(s) == 6 and s.isalpha() and s[:3] in _FIAT and s[3:] in _FIAT:
        return s + "=X"
    if s.endswith("USD") and not s.endswith("USDT") and not s.endswith("BUSD"):
        s += "T"
    return s


def _parse_timestamp(ts_str):
    """Parse various timestamp formats."""
    if not ts_str:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ",
                "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f%z",
                "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = datetime.strptime(str(ts_str)[:26].rstrip('Z'), fmt.rstrip('Z').replace('%z', ''))
            return dt.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            continue
    return None


# Scoring/quality fields to preserve when resolving picks
# These are CRITICAL for quality analysis and must NOT be lost
_SCORING_FIELDS = [
    "elite_score",
    "method_a_score",
    "ml_composite_score",
    "antigravity_score",
    "elite_grade",
    "method_a_grade",
    "ml_composite_grade",
    "ag_grade",
    "elite_breakdown",
    "method_a_breakdown",
    "ml_composite_breakdown",
    "trust_score",
    "trust_tier",
    "consensus_pct",
    "consensus_votes",
    "high_conviction",
    "forward_wr",
    "forward_trades",
    "forward_status",
    "confidence",
    "signal_probability",
    "tp_probability",
    "risk_reward",
    "risk_reward_ratio",
    "rsi_at_entry",
    "volume_ratio",
    "regime",
    "market_regime",
    "enrichment",
    "ml_features",
    "signal_sources",
    "source_count",
    "grade",
    "quality_score",
    "conviction_tier",
    "whale_score",
    "institutional_score",
    "hf_conviction_tier",
    "pm_consensus",
    "pm_confidence",
    "prediction_market_sources",
    "timestamp",
    "signal_time",
    "signal_time_utc",
    "signal_time_est",
    "ingest_time_utc",
    "ingest_time_est",
    "verification_state",
    "bias_controls",
    "entry_time",
    "closed_at",
    "opened_at",
    "resolved_at",
    "market_id",
    "contract_side",
    "resolution_date",
    "pm_resolution_status",
]  # preserved through resolution; 2026-11-16 added the PM identity fields


def _extract_pick_fields(raw, system_name):
    """Extract normalized pick fields from any source format.
    
    PRESERVES CRITICAL SCORING METADATA - this is essential for quality analysis.
    Without scoring fields, resolved picks have no quality metrics and appear
    to perform poorly when filtered by score/grade.
    """
    symbol = raw.get("symbol", raw.get("pair", raw.get("ticker", "")))

    direction = str(raw.get("direction", raw.get("signal_type",
                    raw.get("signal", raw.get("action", ""))))).upper()
    if "BUY" in direction or "LONG" in direction:
        direction = "LONG"
    elif "SELL" in direction or "SHORT" in direction:
        direction = "SHORT"
    else:
        direction = "LONG"  # default

    entry = _float(raw.get("entry_price", raw.get("entryPrice",
                    raw.get("entry", raw.get("price", 0)))))
    tp = _float(raw.get("take_profit", raw.get("targetPrice",
                 raw.get("tp", raw.get("tp_price", raw.get("tp1_price",
                 raw.get("tp_price_1_5", 0)))))))
    sl = _float(raw.get("stop_loss", raw.get("stopPrice",
                 raw.get("sl", raw.get("sl_price", 0)))))

    # Timestamp
    ts = ""
    for k in ("timestamp", "entry_date", "created_at", "generated_at",
              "signal_time", "opened_at", "scan_time", "entry_time",
              "scraped_at", "entryDate", "resolution_date", "resolved_at"):
        if raw.get(k):
            ts = str(raw[k])
            break

    strategy = raw.get("strategy", raw.get("strategy_name",
                raw.get("algorithm", raw.get("predictor_id",
                raw.get("analyst_category", raw.get("platform", "unknown"))))))

    # Build base pick with required fields
    pick = {
        "id": raw.get("id", raw.get("pick_id", raw.get("signal_id", raw.get("prediction_id", "")))) or "",
        "symbol": symbol,
        "direction": direction,
        "entry_price": entry,
        "take_profit": tp,
        "stop_loss": sl,
        "timestamp": ts,
        "strategy": strategy,
        "source_system": system_name,
    }
    # Populate asset_class so consumers reading universal_resolved_picks.json
    # directly (not via dashboard_generator._normalize_pick) see a labeled class.
    pick["asset_class"] = normalize_asset_class({**raw, **pick})

    # Attribute every resolved pick to a strategy family. Additive on purpose:
    # the key is added, nothing existing is renamed or dropped, so consumers that
    # do not know about families are unaffected. family_of() reports provenance
    # ("mapped" vs "declared"/"unknown") so a guess is never presented as a fact.
    try:
        from audit_trail.strategy_family import family_of

        fam, prov = family_of(pick.get("strategy", ""), raw.get("strategy_family"))
        pick["strategy_family"] = fam
        pick["strategy_family_provenance"] = prov
    except Exception:  # attribution must never break resolution
        pick.setdefault("strategy_family", "unknown")
        pick.setdefault("strategy_family_provenance", "unknown")
    
    # ── PRESERVE ALL SCORING METADATA ──
    # This is the critical fix - without this, quality metrics are lost on resolution
    for field in _SCORING_FIELDS:
        if field in raw and raw[field] is not None:
            pick[field] = raw[field]
    
    # Also preserve any enrichment data (nested dict with market context)
    if raw.get("enrichment"):
        pick["enrichment"] = raw["enrichment"]
    
    # Preserve original source_system if different from current system_name
    if raw.get("source_system") and raw["source_system"] != system_name:
        pick["original_source_system"] = raw["source_system"]
    
    return pick


def _is_prediction_market_pick(system_name: str, pick: dict) -> bool:
    source_hint = " ".join(
        [
            str(system_name or ""),
            str(pick.get("source_system", "") or ""),
            str(pick.get("strategy", "") or ""),
        ]
    ).lower()
    return (
        system_name in _PREDICTION_MARKET_SYSTEMS
        or "polymarket" in source_hint
        or "kalshi" in source_hint
        or "pm_" in source_hint
    )


def _snapshot_prediction_market_entry(pick: dict, current_price: float) -> bool:
    if pick.get("entry_price") or current_price <= 0:
        return False

    entry = round(float(current_price), 8)
    pick["entry_price"] = entry
    if not pick.get("take_profit") and not pick.get("stop_loss"):
        if pick.get("direction") == "SHORT":
            pick["take_profit"] = round(entry * 0.975, 8)
            pick["stop_loss"] = round(entry * 1.015, 8)
        else:
            pick["take_profit"] = round(entry * 1.025, 8)
            pick["stop_loss"] = round(entry * 0.985, 8)
    return True


def check_tp_sl(pick, current_price):
    """Check if a pick has hit TP or SL. Returns (reason, exit_price, pnl_pct) or None.

    2026-11-14: added valid-geometry guard + SL-first ordering for internal
    consistency with _check_tp_sl_intrabar (same-bar tie → SL wins).
    """
    direction = pick["direction"]
    entry = pick["entry_price"]
    tp = pick["take_profit"]
    sl = pick["stop_loss"]

    if not entry or (not tp and not sl):
        return None

    d = (direction or "LONG").upper()

    # Valid-geometry guard (mirrors _check_tp_sl_intrabar Bug 1C)
    if d in ("LONG", "BUY"):
        if (sl and sl >= entry) or (tp and tp <= entry):
            return None
    else:
        if (sl and sl <= entry) or (tp and tp >= entry):
            return None

    # SL-first conservative ordering (consistent with intrabar paths)
    if d in ("LONG", "BUY"):
        if sl and current_price <= sl:
            return ("SL_HIT", sl, _compute_pnl(entry, sl, direction))
        if tp and current_price >= tp:
            return ("TP_HIT", tp, _compute_pnl(entry, tp, direction))
    else:  # SHORT
        if sl and current_price >= sl:
            return ("SL_HIT", sl, _compute_pnl(entry, sl, direction))
        if tp and current_price <= tp:
            return ("TP_HIT", tp, _compute_pnl(entry, tp, direction))
    return None


def _load_json_source(path, rel_path):
    """Load a pick-source JSON file; skip HTML error pages (404/Apache bodies)."""
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8", errors="replace").lstrip()
    head = text[:256].upper()
    if text.startswith("<") or "<!DOCTYPE" in head or "<HTML" in head:
        log.warning("Skipping non-JSON (HTML) source: %s", rel_path)
        return None
    try:
        return json.loads(text)
    except Exception as e:
        log.warning("Failed to load %s: %s", rel_path, e)
        return None


def _heal_no_price_row(row):
    """2026-10-17 mark-to-market honesty fix (heal-on-load).

    Historical no-live-price TIME_EXIT rows were written with
    exit_price == entry_price and pnl_pct == 0.0 — a fabricated "flat 0%"
    indistinguishable from a real zero move (plus contradictory rows labelled
    TP_HIT/SL_HIT at exactly the entry price). Convert them to pnl_pct=None so
    no metric, funnel, or UI can read them as an actual result. The row stays
    closed — we just stop claiming a PnL we never measured.
    """
    if not isinstance(row, dict) or row.get("pnl_pct") not in (0, 0.0):
        return row
    try:
        xp = float(row.get("exit_price"))
        ip = float(row.get("entry_price"))
    except (TypeError, ValueError):
        return row
    if xp != ip:
        return row
    er = str(row.get("exit_reason", "") or "").upper()
    if er in ("TIME_EXIT", "EXPIRED", "TIME", "TIMEOUT", "MAX_HOLD"):
        note = "no-live-price"
    elif er in ("TP_HIT", "SL_HIT", "TAKE_PROFIT", "STOP_LOSS"):
        note = "contradictory-tp-sl-at-entry"
    else:
        return row
    row = dict(row)
    row["pnl_pct"] = None
    row["exit_price"] = None
    row["_note"] = note
    row["_mtm"] = "unresolved"
    return row


BACKFILL_QUARANTINE_REASON = f"backfill:resolver_version<{RESOLVER_VERSION}"


def _quarantine_backfill_rows(rows):
    """Flag rows written by an older resolver as backfill-quarantined.

    Every row the resolver writes is stamped with ``_resolver_version``, but
    nothing ever read it back: rows backfilled by pre-universal_v2.1 code were
    indistinguishable from current-quality resolutions (audit finding,
    resolver audit e1e0c57f). Quarantined rows are KEPT - dedupe must not
    re-resolve them - but carry ``_backfill_quarantined: True`` plus a reason
    so downstream trust stats can exclude them.
    Returns (rows, n_quarantined).
    """
    out, n = [], 0
    for r in rows:
        if isinstance(r, dict) and r.get("_resolver_version") != RESOLVER_VERSION:
            r = dict(r)
            r["_backfill_quarantined"] = True
            r["_quarantine_reason"] = BACKFILL_QUARANTINE_REASON
            n += 1
        out.append(r)
    return out, n


def load_existing_resolved():
    """Load previously resolved picks to avoid duplicates."""
    if RESOLVED_FILE.exists():
        try:
            data = json.loads(RESOLVED_FILE.read_text(encoding="utf-8"))
            rows = data if isinstance(data, list) else data.get("resolved", [])
            if isinstance(rows, list):
                healed = [_heal_no_price_row(r) for r in rows]
                healed, n_quarantined = _quarantine_backfill_rows(healed)
                if n_quarantined:
                    log.info("Backfill quarantine: %d row(s) not at %s flagged "
                             "(kept for dedupe, excluded from trust stats)",
                             n_quarantined, RESOLVER_VERSION)
                return healed
            return []
        except Exception:
            return []
    return []


def make_pick_id(pick):
    """Create a unique ID for a pick to detect duplicates.
    Prefer a stable raw id when available; otherwise fall back to a richer signature."""
    raw_id = pick.get("id", "")
    if raw_id not in (None, ""):
        entry = round(_float(pick.get("entry_price", 0) or 0), 8)
        return f"id::{pick.get('source_system', '')}::{raw_id}::{entry}"
    sym = _normalize_symbol(pick.get('symbol', ''))
    entry = round(_float(pick.get("entry_price", 0) or 0), 8)
    ts = str(pick.get("timestamp", "") or "").strip()[:19]
    return (
        f"fallback::{pick.get('source_system', '')}::{sym}::{pick.get('direction', '')}"
        f"::{pick.get('strategy', '')}::{entry}::{ts}"
    )


def _is_closed_like_raw_pick(raw: dict) -> bool:
    """Skip rows that are already resolved inside mixed active ledgers."""
    status = str(raw.get("status", "") or raw.get("outcome", raw.get("exit_reason", ""))).upper().strip()
    if status in CLOSED_STATUSES:
        return True
    if raw.get("resolved_at") or raw.get("closed_at") or raw.get("exit_time") or raw.get("close_time"):
        return True
    exit_price = _float(raw.get("exit_price", raw.get("close_price", raw.get("current_price", raw.get("currentPrice", 0)))))
    if exit_price > 0:
        return True
    pnl_raw = raw.get("pnl_pct", raw.get("actual_pnl_pct", raw.get("outcome_pnl_pct", raw.get("pnlPct", None))))
    try:
        if pnl_raw not in (None, "") and abs(float(pnl_raw)) > 0.01:
            return True
    except (TypeError, ValueError):
        pass
    return False


def _write_outcomes_to_mysql(resolved_picks: list) -> int:
    """Upsert resolved pick outcomes into ejaguiar1_stocks.at_pick_outcomes.

    Gated by PICK_OUTCOMES_MYSQL_ENABLED env var (truthy = on; DEFAULT NOW "1" per 2026-05-20 bug fix that revealed 99.91% MySQL outcomes write was dead via wrong default).
    Returns number of picks written / updated.
    """
    if not os.environ.get("PICK_OUTCOMES_MYSQL_ENABLED", "1").lower() in ("1", "true", "yes", "on"):
        logging.info("[mysql] PICK_OUTCOMES_MYSQL_ENABLED not set — skipping outcomes write")
        return 0

    try:
        import pymysql
    except ImportError:
        logging.warning("[mysql] pymysql not installed — skipping outcomes write")
        return 0

    host = os.environ.get("DB_STOCKS_HOST", os.environ.get("DB_HOST", "mysql.50webs.com"))
    port = int(os.environ.get("DB_STOCKS_PORT", os.environ.get("DB_PORT", "3306")))
    user = os.environ.get("DB_STOCKS_USER", os.environ.get("AUDIT_DB_USER", "ejaguiar1_stocks"))
    password = os.environ.get("DB_PASS_STOCKS", os.environ.get("DB_STOCKS_PASSWORD", os.environ.get("AUDIT_DB_PASS", "")))
    database = os.environ.get("DB_STOCKS_NAME", os.environ.get("DB_NAME_STOCKS", "ejaguiar1_stocks"))

    UPSERT_SQL = """
        INSERT INTO at_pick_outcomes
            (pick_id, symbol, strategy, asset_class,
             status, resolution_method, pnl_pct, resolved_at, resolver_version)
        VALUES
            (%(pick_id)s, %(symbol)s, %(strategy)s, %(asset_class)s,
             %(status)s, %(resolution_method)s, %(pnl_pct)s, %(resolved_at)s, %(resolver_version)s)
        ON DUPLICATE KEY UPDATE
            status            = VALUES(status),
            resolution_method = VALUES(resolution_method),
            pnl_pct           = VALUES(pnl_pct),
            resolved_at       = VALUES(resolved_at)
    """

    written = 0
    unverifiable = 0
    try:
        conn = pymysql.connect(
            host=host, port=port, user=user,
            password=password, database=database,
            charset="utf8mb4", autocommit=True,
        )
        with conn.cursor() as cur:
            for pick in resolved_picks:
                try:
                    symbol = str(pick.get("symbol", pick.get("ticker", "")))[:50]
                    if not symbol:
                        continue
                    strategy = str(pick.get("strategy", pick.get("algorithm_name", "")))[:100]
                    asset_class = str(pick.get("asset_class", "CRYPTO"))[:20]

                    # Map exit_reason to at_pick_outcomes status/resolution_method enums
                    exit_reason = str(pick.get("exit_reason", pick.get("status", ""))).upper()
                    if exit_reason in ("TP_HIT", "TAKE_PROFIT", "WON", "WIN", "TP"):
                        status = "WON"
                        resolution_method = "TP_HIT"
                    elif exit_reason in ("SL_HIT", "STOP_LOSS", "LOST", "LOSS", "SL"):
                        status = "LOST"
                        resolution_method = "SL_HIT"
                    elif exit_reason in ("TIME_EXIT", "EXPIRED", "TIME", "TIMEOUT", "MAX_HOLD"):
                        status = "EXPIRED"
                        resolution_method = "TIME_EXPIRED"
                    elif exit_reason in ("FLAT", "FORCE_CLOSED", "CLOSED", "RESOLVED"):
                        status = "FLAT"
                        resolution_method = "MANUAL"
                    elif exit_reason in ("OPEN", "ACTIVE"):
                        status = "OPEN"
                        resolution_method = None
                    else:
                        status = "EXPIRED"
                        resolution_method = "TIME_EXPIRED"

                    # 2026-10-17 mark-to-market honesty fix: never write
                    # fabricated zeros. Rows without a verified PnL (no live
                    # price) or contradictory TP/SL labels whose exit equals
                    # entry stay out of at_pick_outcomes instead of entering
                    # as pnl=0 "flat" results.
                    if pick.get("pnl_pct") is None:
                        unverifiable += 1
                        continue
                    _xp = pick.get("exit_price")
                    _ip = pick.get("entry_price")
                    _er = str(pick.get("exit_reason", "") or "").upper()
                    if _er in ("TP_HIT", "SL_HIT", "TAKE_PROFIT", "STOP_LOSS",
                               "TIME_EXIT", "EXPIRED", "TIME", "TIMEOUT", "MAX_HOLD") and _xp is not None and _ip is not None:
                        try:
                            if abs(float(_xp) - float(_ip)) < 1e-12:
                                unverifiable += 1
                                continue
                        except (TypeError, ValueError):
                            pass
                    # 2026-11-16 ghost-rows root cause: the upstream settle path forces
                    # pnl=0.0 on TIME_EXPIRED closes (fabricated "flat 0%") — the constant-
                    # pnl cohorts behind the 22,947 ghost count. Time exits with no exit
                    # price are unmeasurable: resolve as unknown (skip), matching
                    # tools/resolve_stale_open_picks.py NULL semantics + summary_picks
                    # resolved_unknown. Measured time-exits (real MTM) still persist.
                    if status == "EXPIRED" and resolution_method == "TIME_EXPIRED" and _xp is None:
                        unverifiable += 1
                        continue
                    pnl_raw = float(pick.get("pnl_pct", pick.get("pnl", 0)) or 0)
                    pnl_pct = round(max(-100.0, min(100.0, pnl_raw)), 4)

                    resolved_at = _resolution_timestamp(pick)

                    params = {
                        "symbol": symbol,
                        "strategy": strategy,
                        "asset_class": asset_class,
                        "status": status,
                        "resolution_method": resolution_method,
                        "pnl_pct": pnl_pct,
                        "resolved_at": resolved_at,
                        "resolver_version": "universal_v2",
                    }
                    # P0 §15 dedup harmonization (TON-validated 2026-06-01): use canonical helper
                    from alpha_engine.dedup import build_canonical_outcomes_pick_id
                    params["pick_id"] = build_canonical_outcomes_pick_id(pick)
                    cur.execute(UPSERT_SQL, params)
                    written += 1
                except Exception as e:
                    logging.warning(f"[mysql] failed to write pick {symbol}: {e}")

        logging.info(f"[mysql] wrote/updated {written} outcomes to at_pick_outcomes (skipped {unverifiable} unverifiable zero/None-pnl rows)")
    except Exception as e:
        logging.warning(f"[mysql] connection/upsert error: {e}")

    return written


def main():
    now = datetime.now(timezone.utc)
    log.info("=== Universal Pick Resolver starting ===")

    # Load live prices (multi-API failover)
    prices = _fetch_prices_failover()

    # Scan all pick sources for non-crypto symbols (=F, =X, equities)
    # and fetch their prices via yfinance
    non_crypto_syms = set()
    for _, rel_path in SYSTEM_SOURCES:
        fpath = ROOT / rel_path
        if not fpath.exists():
            continue
        raw_data = _load_json_source(fpath, rel_path)
        if raw_data is None:
            continue
        try:
            if isinstance(raw_data, list):
                pl = raw_data
            elif isinstance(raw_data, dict):
                pl = (raw_data.get("active_picks") or raw_data.get("picks") or
                      raw_data.get("signals") or raw_data.get("open_picks") or
                      raw_data.get("activePicks") or [])
                if not isinstance(pl, list):
                    pl = []
            else:
                continue
            for rp in pl:
                if isinstance(rp, dict):
                    sym = rp.get("symbol", rp.get("pair", rp.get("ticker", "")))
                    if not sym:
                        continue
                    ac = rp.get("asset_class") or rp.get("class") or ""
                    venue = _resolve_venue(sym, ac)
                    # Only yfinance-resolvable symbols are worth a network call.
                    # PREDICTION_MARKET and UNROUTABLE go to no price venue.
                    if venue == VENUE_YFINANCE and sym not in prices:
                        norm = _normalize_symbol(sym)
                        if norm and norm not in prices:
                            non_crypto_syms.add(norm)
        except Exception:
            pass

    if non_crypto_syms:
        log.info("Found %d non-crypto symbols needing yfinance: %s",
                 len(non_crypto_syms), list(non_crypto_syms)[:10])
        yf_prices = _fetch_yfinance_prices(list(non_crypto_syms))
        prices.update(yf_prices)
        missing_nc = [s for s in non_crypto_syms if s not in yf_prices]
        if missing_nc:
            log.warning("yfinance resolved %d/%d non-crypto symbols; %d unresolved: %s",
                        len(yf_prices), len(non_crypto_syms),
                        len(missing_nc), sorted(missing_nc)[:15])
        else:
            log.info("yfinance resolved all %d non-crypto symbols", len(non_crypto_syms))

    # Pre-fetch intrabar OHLC for ALL symbols (unified cache).
    ohlc_bars_cache: dict[str, list[dict]] = {}
    all_syms_ohlc: dict[str, str] = {}   # normalised symbol -> venue
    for _, rel_path in SYSTEM_SOURCES:
        fpath = ROOT / rel_path
        if not fpath.exists():
            continue
        raw_data = _load_json_source(fpath, rel_path)
        if raw_data is None:
            continue
        try:
            if isinstance(raw_data, list):
                pl = raw_data
            elif isinstance(raw_data, dict):
                pl = (raw_data.get("active_picks") or raw_data.get("picks") or
                      raw_data.get("signals") or raw_data.get("open_picks") or
                      raw_data.get("activePicks") or [])
                if not isinstance(pl, list):
                    pl = []
            else:
                continue
            for rp in pl:
                if not isinstance(rp, dict):
                    continue
                sym = rp.get("symbol", rp.get("pair", rp.get("ticker", "")))
                if not sym:
                    continue
                ac = rp.get("asset_class") or rp.get("class") or ""
                norm = _normalize_symbol(sym)
                if not norm:
                    continue
                venue = _resolve_venue(norm, ac)
                if venue in (VENUE_PREDICTION, VENUE_UNROUTABLE):
                    continue  # no OHLC venue exists for these
                # First observation wins, so a symbol seen under two asset_class
                # labels keeps a stable classification across runs.
                all_syms_ohlc.setdefault(norm, venue)
        except Exception:
            pass
    if all_syms_ohlc:
        nc_count = sum(1 for v in all_syms_ohlc.values() if v == VENUE_YFINANCE)
        c_count = sum(1 for v in all_syms_ohlc.values() if v == VENUE_CRYPTO)
        log.info("Pre-fetching intrabar OHLC: %d non-crypto + %d crypto symbols",
                 nc_count, c_count)
        for norm_sym, venue in sorted(all_syms_ohlc.items()):
            try:
                if venue == VENUE_YFINANCE:
                    bars = _fetch_yfinance_ohlcv(norm_sym, period="5d", interval="1h")
                elif venue == VENUE_CRYPTO:
                    bars = _fetch_binance_klines_ohlcv(norm_sym, interval="1h", limit=48)
                else:
                    bars = None
                if bars:
                    ohlc_bars_cache[norm_sym] = bars
            except Exception as e:
                _log_symbol_failure(
                    norm_sym,
                    "yfinance" if venue == VENUE_YFINANCE else "binance",
                    e,
                    asset_class=venue,
                )
            time.sleep(0.1)
        n_cached = sum(1 for v in ohlc_bars_cache.values() if v)
        log.info("Intrabar OHLC cached for %d/%d symbols", n_cached, len(all_syms_ohlc))
        _symbol_failure_summary()

    if not prices:
        log.error("No prices available from any API — aborting")
        return

    # Load existing resolved picks
    existing_resolved = load_existing_resolved()
    resolved_ids = {make_pick_id(r) for r in existing_resolved if isinstance(r, dict)}

    newly_resolved = []
    stats = defaultdict(lambda: {"checked": 0, "tp_hit": 0, "sl_hit": 0, "expired": 0, "no_price": 0, "no_entry": 0, "intrabar_ambiguous": 0})

    for system_name, rel_path in SYSTEM_SOURCES:
        path = ROOT / rel_path
        if not path.exists():
            continue

        data = _load_json_source(path, rel_path)
        if data is None:
            continue

        # Extract picks list from various formats
        if isinstance(data, list):
            picks_list = data
        elif isinstance(data, dict):
            picks_list = (data.get("active_picks") or data.get("picks") or
                         data.get("signals") or data.get("open_picks") or
                         data.get("activePicks") or [])
            if not isinstance(picks_list, list):
                picks_list = []
        else:
            continue

        if not picks_list:
            continue

        for raw in picks_list:
            if not isinstance(raw, dict):
                continue
            if _is_closed_like_raw_pick(raw):
                continue

            pick = _extract_pick_fields(raw, system_name)
            
            # Enrich with RSI/volume if missing (for better dashboard display)
            try:
                from audit_trail.feature_enricher import enrich_pick_with_features
                pick = enrich_pick_with_features(pick)
            except Exception as e:
                log.warning(
                    "feature enrichment failed | symbol=%s reason=%s",
                    pick.get("symbol", "?"), e,
                )
            
            pick_id = make_pick_id(pick)

            # Skip if already resolved
            if pick_id in resolved_ids:
                continue

            stats[system_name]["checked"] += 1

            # Normalize symbol for price lookup
            orig_sym = pick["symbol"]
            norm_sym = _normalize_symbol(orig_sym)
            current_price = prices.get(norm_sym) or prices.get(orig_sym)
            # ── Mutual funds price once daily at NAV (2026-11-16) ──
            # An intraday OHLCV request returns nothing for a MUTUALFUND ticker,
            # so without this the class could never be resolved. Use the daily NAV
            # and record the source; TP/SL are evaluated against NAV closes.
            if current_price is None and _mf_is_mutual_fund(orig_sym):
                _nav = _mf_fetch_nav(orig_sym)
                if _nav and _nav.get("nav"):
                    current_price = float(_nav["nav"])
                    pick["price_source"] = "mutual_fund_nav"
                    pick["nav_date"] = _nav.get("nav_date")

            # ── Binary prediction-market contracts (2026-11-16) ──
            # "Will X happen?" has no spot price and no meaningful TP/SL.
            # Settle from the market outcome (payout 1.0 / 0.0); keep it OPEN
            # while live; expire with pnl_pct=None if the deadline passed
            # without an outcome. Never resolve one on price geometry.
            if _PM_CONTRACT_RESOLVER and _pm_is_contract_pick(pick):
                _pm_row = _pm_resolve_contract_pick(pick, _pm_load_market_outcomes())
                _pm_status = str(_pm_row.get("status", "OPEN")).upper()
                if _pm_status in ("WON", "LOST", "EXPIRED"):
                    _pm_row["_resolver_version"] = RESOLVER_VERSION
                    _pm_row["_resolver_source"] = RESOLVER_SOURCE_ID
                    newly_resolved.append(_pm_row)
                    resolved_ids.add(pick_id)
                    log.info(
                        "  CONTRACT %s %s %s -> %s pnl=%s",
                        system_name, pick.get("symbol"), pick.get("contract_side"),
                        _pm_status, _pm_row.get("pnl_pct"),
                    )
                continue

            if _is_prediction_market_pick(system_name, pick):
                pick.setdefault("pm_pick_kind", _pm_classify_kind(pick))

            if current_price is None:
                stats[system_name]["no_price"] += 1
                # ── TIME_EXIT fallback for picks without live prices ──
                # loop2 fix #9 2026-05-08: Non-crypto picks (FOREX like EURUSD,
                # penny stocks, etc.) that can't get live prices from Binance/
                # Bybit/yfinance would skip BOTH TP/SL and TIME_EXIT checks,
                # accumulating forever in active ledgers. The dashboard stale-
                # filter eventually catches them as auto-expired (phantom
                # EXPIRED, 15,744 rows). Now they resolve as TIME_EXIT after
                # their per-asset-class hold window.
                pick_dt = _parse_timestamp(pick["timestamp"])
                _max_hold = _max_hold_hours_for(pick)
                if pick_dt and pick.get("entry_price") and (now - pick_dt).total_seconds() > _max_hold * 3600:
                    entry = pick["entry_price"]
                    hold_hours = round((now - pick_dt).total_seconds() / 3600, 1)
                    # Fallback: use last known current_price or entry as breakeven
                    fallback_price = pick.get("current_price")
                    if fallback_price and float(fallback_price) > 0 and abs(float(fallback_price) - float(entry)) / float(entry) > 0.00001:
                        exit_price_out = float(fallback_price)
                        pnl_out = _compute_pnl(entry, exit_price_out, pick["direction"])
                        _mtm = "fallback"
                        _note = "no-live-price|fallback_current_price"
                    else:
                        exit_price_out = entry
                        pnl_out = 0.0
                        _mtm = "breakeven_fallback"
                        _note = "no-live-price|entry_breakeven"
                    resolved = {
                        **pick,
                        "exit_price": exit_price_out,
                        "pnl_pct": pnl_out,
                        "exit_reason": "TIME_EXIT",
                        "status": "CLOSED",
                        "resolved_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "hold_hours": hold_hours,
                        "_note": _note,
                        "_mtm": _mtm,
                        "_resolver_version": RESOLVER_VERSION,
                        "_resolver_source": RESOLVER_SOURCE_ID,
                    }
                    apply_pnl_clamp_to_pick(resolved)
                    newly_resolved.append(resolved)
                    resolved_ids.add(pick_id)
                    stats[system_name]["expired"] += 1
                    log.info(
                        "  TIME_EXIT (no-live-price) %s %s %s pnl=UNRESOLVED (held %.0fh)",
                        system_name, pick["symbol"], pick["direction"], hold_hours,
                    )
                continue

            if (
                (not pick["entry_price"] or pick["entry_price"] == 0)
                and _is_prediction_market_pick(system_name, pick)
                and not _pm_is_contract_pick(pick)
            ):
                _snapshot_prediction_market_entry(pick, current_price)

            if not pick["entry_price"] or pick["entry_price"] == 0:
                stats[system_name]["no_entry"] += 1
                continue

            # ── Reverse-split entry-price adjustment ─────────────────
            # When a stock has undergone a reverse split (e.g. LODE 1-for-10),
            # picks submitted with pre-split prices must be scaled up to match
            # post-split yfinance OHLC, otherwise TP/SL checks and PnL are
            # computed on incompatible scales.
            # Two adjustment paths:
            #   1. Date guard: pick submitted BEFORE split → always adjust
            #   2. Price heuristic: pick submitted AFTER split but entry_price * factor
            #      ≈ current_price → the model used stale pre-split data → adjust anyway
            _pick_ts = pick.get("timestamp", "")
            _should_adj, _factor = should_adjust_for_split(
                pick.get("symbol", ""), _pick_ts)
            # Price-range fallback: if date guard says don't adjust, check whether
            # entry_price * factor matches the current market price.
            # If so, the entry is pre-split despite the post-split submission date.
            if not _should_adj and _factor and pick["entry_price"] > 0 and current_price > 0:
                _adjusted_candidate = pick["entry_price"] * _factor
                _ratio = _adjusted_candidate / current_price if current_price else 999
                # Wide bounds (0.3–2.0) to catch PENNY stocks that appreciated post-split
                if 0.3 <= _ratio <= 2.0:
                    _should_adj = True
                    log.info("  reverse-split-HEURISTIC %s: entry $%s x%d=$%s ≈ price $%s -> adjusting",
                             pick["symbol"], pick["entry_price"], _factor,
                             _adjusted_candidate, current_price)
            if _should_adj and _factor and pick["entry_price"] > 0:
                _old_entry = pick["entry_price"]
                pick["entry_price"] = round(
                    _old_entry * _factor, 8)
                if pick.get("take_profit"):
                    pick["take_profit"] = round(
                        pick["take_profit"] * _factor, 8)
                if pick.get("stop_loss"):
                    pick["stop_loss"] = round(
                        pick["stop_loss"] * _factor, 8)
                pick["_reverse_split_adjusted"] = True
                pick["_split_factor"] = _factor
                log.info("  reverse-split %s: entry $%s -> $%s"
                         " (x%d, pre-split pick)",
                         pick["symbol"], _old_entry,
                         pick["entry_price"], _factor)

            # Auto-compute missing TP/SL with improved defaults (3% TP / 1.5% SL = 2:1 R:R)
            entry = pick["entry_price"]
            if not pick["take_profit"] and not pick["stop_loss"]:
                if pick["direction"] == "LONG":
                    pick["take_profit"] = round(entry * 1.03, 8)   # 3% TP
                    pick["stop_loss"] = round(entry * 0.985, 8)    # 1.5% SL
                else:
                    pick["take_profit"] = round(entry * 0.97, 8)
                    pick["stop_loss"] = round(entry * 1.015, 8)
            elif not pick["take_profit"] and pick["stop_loss"]:
                sl_dist = abs(entry - pick["stop_loss"])
                if pick["direction"] == "LONG":
                    pick["take_profit"] = round(entry + sl_dist * 2.0, 8)
                else:
                    pick["take_profit"] = round(entry - sl_dist * 2.0, 8)
            elif pick["take_profit"] and not pick["stop_loss"]:
                tp_dist = abs(pick["take_profit"] - entry)
                if pick["direction"] == "LONG":
                    pick["stop_loss"] = round(entry - tp_dist / 2.0, 8)
                else:
                    pick["stop_loss"] = round(entry + tp_dist / 2.0, 8)

            # ── TP/SL CLAMP ──
            _clamp_tp_sl(pick)

            # Check TP/SL - unified intrabar OHLC replay for ALL symbols
            result = None
            _res_method = None
            # The price the decision was taken at. Only the close-approx fallback below
            # sets it; an intrabar hit resolves on the touched level (exit_price), so
            # this stays None and the record falls back to it. Without the initialiser
            # the intrabar path raised UnboundLocalError on the resolved row (2026-12-08).
            pp_price = None
            intrabar_bars = ohlc_bars_cache.get(norm_sym, [])
            # Fix (2026-12-09, audit-dashboard pp_price UnboundLocalError): pp_price must be
            # bound before the `if result:` block. The intrabar branch below sets `result`
            # but (correctly) does not compute a close snapshot price; without this init the
            # resolved dict at line ~1970 referenced an unbound pp_price whenever a pick
            # resolved via the intrabar-first-touch path (a real crash on every audit-dashboard
            # run where Binance HTTP 451 geo-block made _per_pick_price log-and-continue).
            # Default to the run-wide snapshot; the close_approx fallback below still
            # overrides with the pick's own per-pick price when it runs.
            pp_price = current_price
            if intrabar_bars:
                result = _check_tp_sl_intrabar(pick, intrabar_bars)
                if result:
                    _res_method = "intrabar"
                    log.debug("  intrabar hit for %s %s", norm_sym, pick["direction"])
            # Fallback to close-price check. NOTE (2026-06-10 review, Bug 1B): this path
            # is a CLOSE-ONLY APPROXIMATION — a single-snapshot price check, NOT intrabar
            # first-touch. It is less accurate (can mark a TP "win" on a pick that hit SL
            # intrabar). Tagged resolution_method="close_approx" so downstream WR/PF can
            # exclude/flag these. (Bug 1A: when bars exist but are older-than-pick stale,
            # intrabar replays the wrong window — entry-anchored fetch fix is pending.)
            if result is None and not pick.get("_intrabar_no_postentry_bars"):
                # Frozen-exit fix (2026-10-22): resolve this pick against its own
                # price, not the single run-wide snapshot reused for every symbol pick.
                # 2026-11-14: gated — skip close_approx for fresh picks with no
                # post-entry bars (the snapshot is blind to intrabar SL wicks).
                pp_price = _per_pick_price(pick, norm_sym, ohlc_bars_cache, current_price)
                result = check_tp_sl(pick, pp_price)
                if result:
                    _res_method = "close_approx"
            if result:
                reason, exit_price, pnl_pct = result
                # F-1 PnL outlier cap +/-100% applied to JSON-side resolution too
                pnl_pct_raw_json = pnl_pct
                pnl_pct = max(-100.0, min(100.0, float(pnl_pct)))
                if abs(pnl_pct_raw_json) > 100.0:
                    import logging as _log
                    _log.warning(f"[F-1] pnl_pct outlier capped: raw={pnl_pct_raw_json:.2f}% -> {pnl_pct:.2f}% (symbol={pick.get('symbol','?')} strategy={pick.get('strategy','?')})")
                resolved = _build_resolved_row(pick, reason, exit_price, pnl_pct,
                                               _res_method, pp_price, now)
                apply_pnl_clamp_to_pick(resolved)
                newly_resolved.append(resolved)
                resolved_ids.add(pick_id)

                if reason == "TP_HIT":
                    stats[system_name]["tp_hit"] += 1
                else:
                    stats[system_name]["sl_hit"] += 1
                # Consume the same-bar TP+SL ambiguity flag set by _check_tp_sl_intrabar.
                # Previously the flag was written onto the pick and never read by anything.
                if pick.get("_intrabar_ambiguous"):
                    stats[system_name]["intrabar_ambiguous"] += 1

                log.info("  %s %s %s %s pnl=%+.2f%%", reason, system_name, pick["symbol"], pick["direction"], pnl_pct)
                continue

            # Check for time expiry (per-asset-class window — see MAX_HOLD_HOURS_BY_CLASS)
            pick_dt = _parse_timestamp(pick["timestamp"])
            _max_hold = _max_hold_hours_for(pick)
            if pick_dt and (now - pick_dt).total_seconds() > _max_hold * 3600:
                # Time exit - compute PnL at the PICK's OWN price (frozen-exit fix
                # 2026-10-22), falling back to the run-wide snapshot when no bars.
                # 2026-12-19: price at the horizon, not at the first post-entry bar -
                # a bar after expiry is a price the position never could have exited at.
                _horizon_end_ms = int((pick_dt + timedelta(hours=_max_hold)).timestamp() * 1000)
                pp_price = _per_pick_price(pick, norm_sym, ohlc_bars_cache, current_price,
                                           not_after_ms=_horizon_end_ms)
                pnl = _compute_pnl(entry, pp_price, pick["direction"])
                # 2026-10-18: a failed price fetch must not be published as a
                # flat 0% close (see _priceless_close).
                if _priceless_close(pp_price, entry):
                    # Fallback: use last known current_price or entry as breakeven
                    fallback_price = pick.get("current_price")
                    if fallback_price and float(fallback_price) > 0 and abs(float(fallback_price) - float(entry)) / float(entry) > 0.00001:
                        exit_price_out = float(fallback_price)
                        pnl_out = _compute_pnl(entry, exit_price_out, pick["direction"])
                        _mtm = "fallback"
                        log.warning(
                            "  TIME_EXIT %s %s has no usable price (entry=%r current=%r)"
                            " -> using fallback current_price=%r",
                            system_name, pick.get("symbol"), entry, pp_price, exit_price_out,
                        )
                    else:
                        exit_price_out = entry
                        pnl_out = 0.0
                        _mtm = "breakeven_fallback"
                        log.warning(
                            "  TIME_EXIT %s %s has no usable price (entry=%r current=%r)"
                            " -> using entry breakeven",
                            system_name, pick.get("symbol"), entry, pp_price,
                        )
                else:
                    exit_price_out, pnl_out = pp_price, pnl
                    _mtm = "measured"

                resolved = {
                    **pick,
                    "exit_price": exit_price_out,
                    "pnl_pct": pnl_out,
                    "_mtm": _mtm,
                    "exit_reason": "TIME_EXIT",
                    "status": "CLOSED",
                    "resolved_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "_resolver_version": RESOLVER_VERSION,
                    "_resolver_source": RESOLVER_SOURCE_ID,
                    "hold_hours": round((now - pick_dt).total_seconds() / 3600, 1),
                }
                apply_pnl_clamp_to_pick(resolved)
                newly_resolved.append(resolved)
                resolved_ids.add(pick_id)
                stats[system_name]["expired"] += 1
                log.info(
                    "  TIME_EXIT %s %s %s pnl=%+.2f%% (held %.0fh)",
                    system_name,
                    pick["symbol"],
                    pick["direction"],
                    float(resolved.get("pnl_pct", 0) or 0),
                    (now - pick_dt).total_seconds() / 3600,
                )

    # TIME_EXPIRED share cap (owner policy via env): flag, never drop.
    newly_resolved, _n_time, _te_share = _flag_time_expired_over_cap(newly_resolved)

    # Save resolved picks
    all_resolved = existing_resolved + newly_resolved

    # Cap resolved picks at 5000 (LRU)
    if len(all_resolved) > 5000:
        all_resolved = all_resolved[-5000:]

    # --- Sync resolved outcomes to MySQL (at_pick_outcomes) ---
    try:
        written = _write_outcomes_to_mysql(all_resolved)
        log.info(f"MySQL sync: %d outcomes written to at_pick_outcomes", written)
    except Exception as exc:
        log.warning(f"MySQL sync skipped (non-fatal): %s", exc)

    # Fix 2026-05-04: enrich all picks with asset_class if missing (92% were UNKNOWN)
    def enrich_pick_with_asset_class(pick):
        """Add asset_class to pick dict if missing."""
        if isinstance(pick, dict):
            if 'asset_class' not in pick or not pick.get('asset_class'):
                symbol = pick.get('symbol', '')
                try:
                    asset_class = classify_asset(symbol)
                    pick['asset_class'] = asset_class.value
                except Exception:
                    pick['asset_class'] = 'UNKNOWN'
        return pick

    all_resolved = [enrich_pick_with_asset_class(p) for p in all_resolved]

    RESOLVED_FILE.parent.mkdir(parents=True, exist_ok=True)
    RESOLVED_FILE.write_text(
        json.dumps(all_resolved, indent=2, default=str),
        encoding="utf-8"
    )

    # Print summary
    log.info("")
    log.info("=" * 70)
    log.info("UNIVERSAL PICK RESOLVER — Summary")
    log.info("=" * 70)

    total_checked = sum(s["checked"] for s in stats.values())
    total_tp = sum(s["tp_hit"] for s in stats.values())
    total_sl = sum(s["sl_hit"] for s in stats.values())
    total_expired = sum(s["expired"] for s in stats.values())
    total_ambiguous = sum(s["intrabar_ambiguous"] for s in stats.values())
    total_resolved = total_tp + total_sl + total_expired

    log.info("Systems scanned: %d", len(stats))
    log.info("Active picks checked: %d", total_checked)
    log.info("Newly resolved: %d (TP: %d, SL: %d, Expired: %d)", total_resolved, total_tp, total_sl, total_expired)
    if total_ambiguous:
        log.info("  same-bar TP+SL ambiguous (SL-first, pnl is a lower bound): %d", total_ambiguous)
    log.info("Total resolved (cumulative): %d", len(all_resolved))

    if stats:
        log.info("")
        log.info("Per-system breakdown:")
        for sys_name in sorted(stats):
            s = stats[sys_name]
            resolved = s["tp_hit"] + s["sl_hit"] + s["expired"]
            log.info("  %-30s checked=%d resolved=%d (TP:%d SL:%d EXP:%d ambig:%d) no_price=%d",
                    sys_name, s["checked"], resolved, s["tp_hit"], s["sl_hit"], s["expired"], s["intrabar_ambiguous"], s["no_price"])

    log.info("=" * 70)
    log.info("Resolved picks saved to: %s", RESOLVED_FILE)
    return all_resolved


if __name__ == "__main__":
    main()
