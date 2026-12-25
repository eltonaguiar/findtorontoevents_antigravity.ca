#!/usr/bin/env python3
"""
mysql_trading_sync.py -- Sync Alpha Engine picks to MySQL (50webs)
==================================================================
Reads active_picks.json and closed_picks.json, then upserts all records
into the `trading_picks` table on ejaguiar1_stocks @ mysql.50webs.com.

Usage:
    python alpha_engine/mysql_trading_sync.py
    python alpha_engine/mysql_trading_sync.py --dry-run
"""

import json
import logging
import os
import sys
import time
import math
import argparse
from pathlib import Path
from datetime import datetime, timezone
from alpha_engine import config as _ae_config  # SSO for FOREX kill-switch

# audit3 kill tribunal at the DB funnel. Every emitter eventually reaches this
# INSERT path, including the ~9 that write active_picks.json directly instead
# of going through active_picks_store. Import failure disables the filter
# (fail open) so the sync can never be halted by a missing ledger module.
try:
    from alpha_engine.active_picks_store import audit3_gate as _audit3_gate
except Exception:  # pragma: no cover - import-environment dependent
    try:
        from active_picks_store import audit3_gate as _audit3_gate  # type: ignore
    except Exception:
        _audit3_gate = None


def audit3_filter(pick):
    """Return the audit3 denial reason for a NEW open pick, else None.

    Terminal rows are never filtered: their outcomes must keep resolving and
    syncing so the tribunal's own measurements stay accurate. The class gate's
    paper exemption and the AUDIT3_DENYLIST_DISABLED kill switch are applied
    inside denied_reason(); this wrapper only decides *which* rows it applies to.
    """
    if _audit3_gate is None:
        return None
    status = str(pick.get("status") or "OPEN").strip().upper()
    if status not in ("", "OPEN", "ACTIVE"):
        return None
    _kept, denied = _audit3_gate([pick])
    return denied[0]["reason"] if denied else None

logger = logging.getLogger("mysql_trading_sync")

# 2026-05-31 — pnl_pct verification. Per
# reports/peer_claude-exit-logic-divergence_2026-05-31.md, the writer used to
# trust upstream `pnl_pct` blindly — one of 4 bugs producing the
# trading_picks vs at_signal_outcomes divergence. We now recompute from
# entry_price/exit_price/direction when all three are present, and reject
# rows whose upstream value disagrees with the recomputation by more than
# `PNL_VERIFY_TOLERANCE_PCT` percentage points (1bp = 0.01 percentage points).
# `compute_pnl()` returns FRACTIONAL pnl (0.05 == 5%), but `pnl_pct` in
# trading_picks is stored as PERCENT (-0.751 == -0.751%), so the computed
# fraction is multiplied by 100 before comparison.
try:
    from alpha_engine.outcome_resolver import compute_pnl as _compute_pnl
except ImportError:
    # When running this script directly (alpha_engine on sys.path implicitly),
    # the absolute import above can fail. Fall back to a sibling import.
    try:
        from outcome_resolver import compute_pnl as _compute_pnl  # type: ignore
    except ImportError:
        _compute_pnl = None  # verification disabled if module not importable

# STOCKS #7 defense-in-depth (2026-05-31): import the classifier so we can
# sanity-check raw_cat against detect_asset_class(symbol) before INSERT. This
# catches future bug sites that hardcode category="crypto" for non-crypto
# symbols (the root cause of the STOCKS #7 EQUITY mistag — see
# reports/stocks_7_equity_mistag_investigation_2026-05-31.md).
try:
    from alpha_engine.config import detect_asset_class as _detect_asset_class
    from alpha_engine.asset_class import asset_class_from_symbol as _asset_class_from_symbol
except ImportError:
    try:
        from config import detect_asset_class as _detect_asset_class  # type: ignore
        from asset_class import asset_class_from_symbol as _asset_class_from_symbol  # type: ignore
    except ImportError:
        _detect_asset_class = None  # type: ignore
        _asset_class_from_symbol = None  # type: ignore

# 1bp = 0.01 percentage points. Tolerance widened slightly to absorb
# float-rounding on the upstream side (it persists pnl rounded to 4 decimals).
PNL_VERIFY_TOLERANCE_PCT = 0.01  # percentage points (1bp)

# Run-level counters surfaced in the final summary. Populated as
# build_row_payload() / write paths discover mismatches.
_PNL_VERIFY_STATS = {
    "checked": 0,        # rows where entry/exit/direction all present
    "ok": 0,             # within tolerance
    "mismatch": 0,       # upstream disagreed beyond tolerance — pnl_pct dropped to None
    "skipped_no_inputs": 0,  # missing one of entry/exit/direction — verification not attempted
    "filled_at_close": 0,    # INCIDENT_OVERALL#131a: NULL pnl computed from entry/exit at write
    "fill_skipped_guard": 0,  # fill attempted but price-sanity / sign-coherence guard left NULL
}

# ── Category alias normalization (INCIDENT_OVERALL#88, 2026-06-11) ──────────
# The category case-mess was actively regrowing: 129 new 'stocks' rows since
# 2026-06-01 (writers: regime_terminal regime_mild_bull/regime_crash,
# multi_asset_copytrader stocks_rsi2_pullback/stocks_ema_golden_cross,
# alpha_engine momentum_rider_base) plus 'stock'/'penny'/'pennystock' — all
# invisible to every category='equity' filter, gate, and per-class PF/WR
# recompute. This module is the single production INSERT path into
# trading_picks, so alias→canonical mapping here stops the regrowth at the
# chokepoint instead of repeating one-shot backfills.
#
# CANONICAL form is UPPERCASE — chosen to match the majority convention, not
# invented: tools/backfill_unknown_category.py::_CATEGORY_MAP writes
# 'EQUITY'/'CRYPTO'/..., audit_trail/dashboard_generator.py
# _ASSET_CLASS_HINTS maps aliases → 'EQUITY'/'FUTURES'/... and its
# _CANONICAL sets are uppercase, quality_gates compares `.upper()` against
# 'FUTURES'/'CRYPTO', and this file's own Canonical-CRYPTO bucket
# (2026-06-06) already writes 'CRYPTO'. All SQL consumers use
# LOWER(category) (and the table collation is case-insensitive), so casing
# is read-compatible either way.
_CATEGORY_CANONICAL_MAP = {
    # EQUITY aliases — the active regrowth this map exists to stop.
    "equity": "EQUITY",
    "stock": "EQUITY",
    "stocks": "EQUITY",
    "share": "EQUITY",
    "shares": "EQUITY",
    "penny": "EQUITY",
    "pennystock": "EQUITY",
    "pennystocks": "EQUITY",
    # Already-canonical classes — casing normalization + common aliases.
    "crypto": "CRYPTO",
    "cryptocurrency": "CRYPTO",
    "forex": "FOREX",
    "fx": "FOREX",
    "currency": "FOREX",
    "currencies": "FOREX",
    "etf": "ETF",
    "bond": "BOND",
    "bonds": "BOND",
    "futures": "FUTURES",
    "future": "FUTURES",
    "commodity": "COMMODITY",
    "commodities": "COMMODITY",
    # 2026-11-28 — the residual lowercase-only buckets found by a live survey
    # (index 3,744 / meme 119 / managed_futures 2 / prediction_market 469).
    # These were previously in _CATEGORY_KNOWN_PASSTHROUGH, which meant the
    # chokepoint re-created them on every sync and immediately re-drifted the
    # table that tools/backfill_category_aliases.py had just normalized.
    "index": "INDEX",
    "meme": "MEMECOIN",
    "meme_coin": "MEMECOIN",
    "memecoin": "MEMECOIN",
    "managed_futures": "FUTURES",
    "prediction_market": "PREDICTION_MARKET",
    "prediction_markets": "PREDICTION_MARKET",
}

# Recognized tags that intentionally pass through UNCHANGED and WITHOUT a
# warning. 'unknown' is the documented backfill token handled by
# tools/backfill_unknown_category.py.
#
# 2026-11-28: 'meme' and 'index' were REMOVED from this set. They are now
# normalized to MEMECOIN / INDEX above, because leaving them here meant every
# sync re-created the lowercase fork that tools/backfill_category_aliases.py
# had just cleaned (a one-shot fix that regrows by morning). The
# env-configurable read-side policy is unaffected: dashboard_generator
# ._ASSET_CLASS_HINTS lowercases the label, so INDEX→FUTURES and
# MEMECOIN→CRYPTO resolve exactly as 'index'/'meme' did.
_CATEGORY_KNOWN_PASSTHROUGH = {"unknown"}

# ── Ensure pymysql is available ──────────────────────────────────────────────
try:
    import pymysql
    import pymysql.cursors
except ImportError:
    print("[mysql_trading_sync] Installing pymysql...")
    import subprocess
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "pymysql"],
        stdout=subprocess.DEVNULL,
    )
    import pymysql
    import pymysql.cursors

# ── Configuration ────────────────────────────────────────────────────────────
SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = SCRIPT_DIR / "data"

ACTIVE_PICKS_FILE = DATA_DIR / "active_picks.json"
CLOSED_PICKS_FILE = DATA_DIR / "closed_picks.json"

# Database credentials — same as db_sync.py uses for ejaguiar1_stocks
DB_HOST = os.environ.get("DB_HOST", "mysql.50webs.com")
DB_PORT = int(os.environ.get("DB_PORT", "3306"))
DB_USER = os.environ.get("DB_USER", "ejaguiar1_stocks")
DB_NAME = os.environ.get("DB_NAME", "ejaguiar1_stocks")


def resolve_db_password():
    """MySQL password from env; empty workflow env must not override 50webs default."""
    for key in ("DB_PASS", "AUDIT_DB_PASS", "MYSQL_PASSWORD"):
        v = os.environ.get(key)
        if v is not None and str(v).strip() != "":
            return str(v).strip()
    return "stocks"

# Retry settings (50webs can be unreliable)
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds

# ── Table DDL ────────────────────────────────────────────────────────────────
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS trading_picks (
    id VARCHAR(100) PRIMARY KEY,
    symbol VARCHAR(20),
    direction VARCHAR(10),
    strategy VARCHAR(100),
    entry_price DECIMAL(20,8),
    take_profit DECIMAL(20,8),
    stop_loss DECIMAL(20,8),
    confidence DECIMAL(5,4),
    elite_score INT,
    trust_score INT,
    category VARCHAR(20),
    source_system VARCHAR(50),
    status VARCHAR(20) DEFAULT 'ACTIVE',
    pnl_pct DECIMAL(10,4),
    exit_price DECIMAL(20,8),
    created_at DATETIME,
    closed_at DATETIME,
    exit_reason VARCHAR(30),
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
"""

# ── Upsert SQL ───────────────────────────────────────────────────────────────
# 2026-11-28 — `category` is guarded against empty overwrites. The backfill
# tool relabelled 65 rows at 04:06Z; the 04:59/05:59/06:59 syncs put every one
# of them back to '' because the source JSON still carries an empty category
# and the upsert blindly copied VALUES(category) over the repaired value. A
# good label now survives an empty incoming one; a non-empty incoming value
# (including a corrected label) still wins, so relabels are never blocked.
UPSERT_SQL = """
INSERT INTO trading_picks
    (id, symbol, direction, strategy, entry_price, take_profit, stop_loss,
     confidence, elite_score, trust_score, category, source_system,
     status, pnl_pct, exit_price, created_at, closed_at, exit_reason)
VALUES
    (%(id)s, %(symbol)s, %(direction)s, %(strategy)s, %(entry_price)s,
     %(take_profit)s, %(stop_loss)s, %(confidence)s, %(elite_score)s,
     %(trust_score)s, %(category)s, %(source_system)s, %(status)s,
     %(pnl_pct)s, %(exit_price)s, %(created_at)s, %(closed_at)s, %(exit_reason)s)
ON DUPLICATE KEY UPDATE
    symbol       = VALUES(symbol),
    direction    = VALUES(direction),
    strategy     = VALUES(strategy),
    entry_price  = VALUES(entry_price),
    take_profit  = VALUES(take_profit),
    stop_loss    = VALUES(stop_loss),
    confidence   = VALUES(confidence),
    elite_score  = VALUES(elite_score),
    trust_score  = VALUES(trust_score),
    category     = COALESCE(NULLIF(VALUES(category), ''), category),
    source_system= VALUES(source_system),
    status       = VALUES(status),
    pnl_pct      = VALUES(pnl_pct),
    exit_price   = VALUES(exit_price),
    created_at   = VALUES(created_at),
    closed_at    = VALUES(closed_at),
    exit_reason  = VALUES(exit_reason);
"""


def log_ok(msg):
    print(f"  [OK]  {msg}")


def log_err(msg):
    print(f"  [ERR] {msg}", file=sys.stderr)


def log_warn(msg):
    print(f"  [WARN] {msg}", file=sys.stderr)


def log_info(msg):
    print(f"  [..] {msg}")


# ── Helpers ──────────────────────────────────────────────────────────────────

def parse_datetime(val):
    """Parse various datetime formats from the JSON files. Returns str or None."""
    if not val:
        return None
    # Strip timezone info for MySQL DATETIME compatibility
    for fmt in (
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(val, fmt)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            continue
    return None


def _safe_float(val):
    """Convert to finite float or None for DB-safe inserts."""
    if val is None or val == "":
        return None
    try:
        f = float(val)
    except (ValueError, TypeError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return f


# 2026-06-11 — INCIDENT_OVERALL#131a: terminal statuses eligible for the
# close-time pnl fill. Keep in sync with tools/backfill_resolved_pnl.py
# TERMINAL tuple — the writer fills exactly the rows the weekly backfill
# would otherwise have to repair after the fact.
_PNL_FILL_TERMINAL = frozenset((
    "WON", "LOST", "WIN", "LOSS", "TP_HIT", "SL_HIT", "TIME_EXIT",
    "EXPIRED", "TIME_EXIT_MAX_HOLD",
))


def _pnl_pct_from_prices(entry, exit_price, direction, category, status):
    """Compute close-time pnl_pct (PERCENT) from entry/exit/direction.

    INCIDENT_OVERALL#131a (2026-06-11): terminal trading_picks rows from the
    multi_asset_copytrader / cta_replicator / alpha_engine close paths landed
    with pnl_pct=NULL even though entry/exit/direction were all stored —
    invisible to PF/WR until a manual backfill. This replicates
    tools/backfill_resolved_pnl.py EXACTLY: ``_compute_pnl`` (percent,
    direction multiplier, round-2 with non-zero fallback), the 2026-06-11
    price-sanity ratio guard (lines 92-105 there: corrupt wrong-symbol exits
    must be left NULL for exit-price repair, not "filled"), and the
    chk_pnl_sign_coherence skip from ``_recompute``.

    Returns pnl in percent, or None when the inputs are implausible /
    sign-incoherent (caller leaves pnl_pct NULL and logs).
    """
    if not entry or entry <= 0:
        return None
    if exit_price is None or exit_price <= 0:
        return None
    # Price-sanity ratio guard — mirror tools/backfill_resolved_pnl.py:92-105.
    ratio = exit_price / entry
    cat = (category or "").lower()
    if cat in ("crypto", "memecoin", "meme"):
        if ratio > 4 or ratio < 0.25:
            return None
    elif ratio > 1.8 or ratio < 0.45:
        return None
    # Direction norm — mirror tools/backfill_resolved_pnl.py::_direction_norm.
    d = (str(direction or "LONG")).upper()
    d = "SHORT" if d in ("SELL", "SHORT") else "LONG"
    # Formula — mirror tools/backfill_resolved_pnl.py::_compute_pnl.
    mult = 1.0 if d == "LONG" else -1.0
    pnl = round(((exit_price - entry) / entry) * 100 * mult, 2)
    if pnl == 0.0:
        fallback = ((exit_price - entry) / entry) * 100 * mult
        if fallback != 0.0:
            pnl = fallback
    # chk_pnl_sign_coherence skip — mirror tools/backfill_resolved_pnl.py::_recompute.
    # The status label is ground truth; never write a pnl that contradicts it
    # (the DB CHECK constraint would reject the row anyway).
    st = (str(status or "")).upper()
    if st in ("WON", "TP_HIT", "CLOSED_WIN") and pnl < -0.01:
        return None
    if st in ("LOST", "SL_HIT", "CLOSED_LOSS") and pnl > 0.01:
        return None
    # Writer-level sanity envelope (same clamp applied to upstream pnl above):
    # never fill a value outside [-100, 200]%.
    if not (-100.0 <= pnl <= 200.0):
        return None
    return pnl


def pick_to_row(pick):
    """Convert a JSON pick dict to a flat dict matching the DB columns."""
    # Default OPEN (not ACTIVE) — 2026-06-02: dual OPEN+ACTIVE live cohort caused
    # 3.7k ACTIVE rows to bypass stale resolver until pick_hold_windows fix.
    raw_status = str(pick.get("status", "OPEN") or "OPEN").upper()
    exit_reason = str(pick.get("exit_reason", "") or "").upper()

    # PnL sign helper (used by both the CLOSED/FLAT derivation and the
    # legacy-status canonicalization below).
    def _pnl_sign():
        pnl_raw = pick.get("pnl_pct")
        if pnl_raw is None:
            pnl_raw = pick.get("unrealized_pnl_pct")
        pnl_f = _safe_float(pnl_raw)
        return pnl_f if pnl_f is not None else 0.0

    # closed_picks sources commonly emit CLOSED/FLAT instead of final outcome.
    # Derive a CANONICAL terminal status for MySQL analytics. Canonical set
    # (keep in sync with tools/db_health_check.py CANONICAL_STATUSES and
    # tools/standardize_statuses.py): TP_HIT, SL_HIT, LOST, EXPIRED, TIME_EXIT,
    # ACTIVE, OPEN. Emitting legacy 'WON'/'CLOSED_*' here was the root cause of
    # the status_standardization RED gate (banner: DATA INTEGRITY FAILURE) —
    # the writer kept re-seeding non-canonical rows faster than cleanup ran.
    if raw_status in ("CLOSED", "FLAT"):
        if exit_reason in ("TP", "TP_HIT", "TP_HIT_RESOLVED", "TP2_HIT", "TP1_HIT"):
            status = "TP_HIT"
        elif exit_reason in ("SL", "SL_HIT", "STOP_LOSS", "ATR_TRAIL", "TRAIL", "TRAIL_SL", "SL_HIT_RESOLVED"):
            status = "SL_HIT"
        elif exit_reason in ("TIME_EXIT", "MAX_HOLD"):
            status = "TIME_EXIT"
        elif exit_reason in ("EXPIRED", "FORCE_CLOSED_TOXIC"):
            status = "EXPIRED"
        else:
            # Fallback: infer from PnL sign when exit_reason is ambiguous.
            # A positive close with no TP exit_reason is NOT a confirmed TP hit
            # (it may be a time-exit at a profit), so it maps to TIME_EXIT, not
            # TP_HIT — preserving the WR/PF semantics of TP_HIT.
            pnl_f = _pnl_sign()
            if pnl_f > 0:
                status = "TIME_EXIT"
            elif pnl_f < 0:
                status = "LOST"
            else:
                status = "EXPIRED"
    else:
        # Canonicalize any legacy pass-through status so the writer never
        # re-introduces a non-canonical value (WON/WIN/LOSS/closed/CLOSED_*).
        _STATIC_CANON = {
            "WIN": None, "WON": None,        # PnL-dependent → resolved below
            "LOSS": "LOST", "CLOSED_SL": "SL_HIT", "CLOSED_TP": "TP_HIT",
            "SIGNAL": "EXPIRED", "STALE": "EXPIRED",
        }
        if raw_status in ("WIN", "WON"):
            pnl_f = _pnl_sign()
            status = "TP_HIT" if pnl_f > 0 else "LOST"
        elif raw_status == "CLOSED":
            pnl_f = _pnl_sign()
            status = "TP_HIT" if pnl_f > 0 else "LOST" if pnl_f < 0 else "TIME_EXIT"
        elif raw_status in _STATIC_CANON:
            status = _STATIC_CANON[raw_status]
        else:
            status = raw_status

    # Live picks: canonicalize ACTIVE → OPEN (avoid dual live cohort in MySQL).
    _live_exit = {"", "OPEN", "ACTIVE", "PENDING", "LIVE", "NEW"}
    if status == "ACTIVE" and (exit_reason or "").upper() in _live_exit:
        status = "OPEN"

    # Determine closed_at: use exit_date if present.
    # 2026-05-10: + exit_time fallback. battleground/data/closed_picks.json and
    # alpha_engine/data/active_picks.json emit `exit_time` (not exit_date /
    # closed_at). Without this fallback, all 115 battleground closed picks
    # land in MySQL with closed_at=NULL — driving 57,710 of 66,058 NULL
    # closed_at rows (87%) per dry-run preview at
    # reports/battleground_timestamp_gap_2026-05-10/preview.csv.
    closed_at = None
    if status not in ("ACTIVE", "OPEN"):
        closed_at = (
            parse_datetime(pick.get("exit_date"))
            or parse_datetime(pick.get("closed_at"))
            or parse_datetime(pick.get("exit_time"))
        )

    # Persist explicit exit price for closed picks when available.
    # alpha_engine portfolio_tracker_*.py writes pos["close_price"] (not
    # "exit_price") on TIME_EXIT closures. Without this alias, 33,172 of
    # 33,213 TIME_EXIT rows landed with exit_price=entry_price and pnl_pct=0
    # (INCIDENT_OVERALL #94, 2026-06-04). Add close_price/closePrice fallbacks.
    exit_price = pick.get("exit_price")
    if exit_price is None:
        exit_price = pick.get("exitPrice")
    if exit_price is None:
        exit_price = pick.get("close_price")
    if exit_price is None:
        exit_price = pick.get("closePrice")
    exit_price = _safe_float(exit_price)

    # pnl_pct can be in different fields
    pnl = pick.get("pnl_pct")
    if pnl is None:
        pnl = pick.get("unrealized_pnl_pct")
    # trading_picks.pnl_pct stores PERCENT (e.g. -0.751 == -0.751%). Some
    # closed ledgers write FRACTION (alpha_engine/data/closed_picks.json), so
    # convert via the shared helper using entry/exit/direction evidence.
    # Values without prices fall back to the legacy percent assumption, which
    # keeps percent-fed ledgers (battleground, kimi, ...) unchanged.
    _probe = dict(pick)
    _probe["pnl_pct"] = pnl
    _probe["entry_price"] = pick.get("entry_price", pick.get("entryPrice"))
    _probe["exit_price"] = (
        exit_price if exit_price is not None
        else pick.get("exitPrice", pick.get("close_price", pick.get("closePrice")))
    )
    try:
        from alpha_engine.pnl_units import PERCENT, to_percent
        pnl = to_percent(_probe, default=PERCENT)
    except Exception:  # pragma: no cover - defensive
        pnl = _safe_float(pnl)

    # 2026-05-31 — pnl_pct verification.
    # Recompute pnl from entry/exit/direction when all three are present and
    # cross-check against the upstream value. If they disagree beyond
    # PNL_VERIFY_TOLERANCE_PCT (1bp), the row's upstream pnl_pct is dropped
    # (set to None) and a warning is logged — we'd rather have a NULL than
    # let trading_picks be overwritten with a corrupted value.
    #
    # Refs: reports/peer_claude-exit-logic-divergence_2026-05-31.md (one of
    # 4 bugs producing the trading_picks vs at_signal_outcomes divergence).
    entry_for_verify = _safe_float(pick.get("entry_price"))
    exit_for_verify = exit_price
    direction_for_verify = str(
        pick.get("direction") or pick.get("signal_type") or ""
    ).strip().upper()
    if (
        _compute_pnl is not None
        and pnl is not None
        and entry_for_verify
        and entry_for_verify > 0
        and exit_for_verify is not None
        and direction_for_verify
    ):
        try:
            expected_frac = _compute_pnl(
                entry_for_verify, exit_for_verify, direction_for_verify
            )
            expected_pct = expected_frac * 100.0  # convert fraction → percent
            _PNL_VERIFY_STATS["checked"] += 1
            if abs(expected_pct - pnl) > PNL_VERIFY_TOLERANCE_PCT:
                _PNL_VERIFY_STATS["mismatch"] += 1
                logger.warning(
                    "pnl_pct verify mismatch: pick %s symbol=%s dir=%s "
                    "entry=%s exit=%s upstream_pnl=%s expected_pnl=%.6f "
                    "(diff=%.6f pp > %.4f pp tolerance) — dropping upstream "
                    "value to NULL to avoid corrupting trading_picks",
                    str(pick.get("id") or "?")[:60],
                    str(pick.get("symbol") or "?")[:20],
                    direction_for_verify[:8],
                    entry_for_verify,
                    exit_for_verify,
                    pnl,
                    expected_pct,
                    expected_pct - pnl,
                    PNL_VERIFY_TOLERANCE_PCT,
                )
                pnl = None
            else:
                _PNL_VERIFY_STATS["ok"] += 1
        except Exception as e:  # never let verification crash the sync
            logger.warning(
                "pnl_pct verify error for pick %s: %s",
                str(pick.get("id") or "?")[:60],
                e,
            )
    else:
        # Missing one of (entry, exit, direction) — verification skipped.
        # Only count when there is an upstream pnl to verify; otherwise the
        # row simply has no pnl_pct and the writer will store NULL.
        if pnl is not None:
            _PNL_VERIFY_STATS["skipped_no_inputs"] += 1

    if pnl is not None:
        pnl = round(pnl, 4)
        # 2026-05-09 — Anomaly clamp.
        # `reports/db_query_bank_2026-05-07/FINDINGS.md` Critical Finding #0:
        # `category='forex'` rows had `pnl_pct` range -106,700.679 to +95.58
        # (avg -57.47, stddev 2,346) — single outlier swamped system-wide PF
        # to 0.063 vs sane crypto ~0. Root cause is upstream: raw price-diff
        # or pip count being passed in as % for some forex resolver paths.
        # While that's tracked separately for fix, this writer-level guard
        # rejects any pnl_pct outside the [-100, 200]% sanity envelope —
        # logs the anomaly so the upstream source can be identified.
        if not (-100.0 <= pnl <= 200.0):
            logger.warning(
                "pnl_pct anomaly clamp: pick %s symbol=%s category=%s "
                "raw=%s — dropping to None (out of [-100, 200] range)",
                (pick.get("id") or "?")[:60],
                (pick.get("symbol") or "?")[:20],
                (pick.get("category") or "?")[:20],
                pnl,
            )
            pnl = None

    # 2026-05-09 — Category inference for NULL/empty rows.
    # swarm_runs/next_steps_perf_2026-05-09 (4/4 vote) showed 7 of top 10
    # 30d winners are tagged category='' or NULL — invisible to filters even
    # though they're plainly crypto symbols. Backfill from symbol shape:
    #   *USDT / *USD / *USDC / *PERP / -USD → crypto
    #   has-equals-F (e.g., CL=F) → futures
    #   has-equals-X (e.g., EURUSD=X) → forex
    # Only applied when the source pick gives empty/None — never overrides.
    # 2026-11-28: ISO currency codes, for dash-separated pairs like `USD-JPY`
    # that no suffix rule catches (31 signal_validation rows per sync).
    _FX_ISO = frozenset({
        "USD", "EUR", "JPY", "GBP", "CHF", "CAD", "AUD", "NZD", "CNY",
        "HKD", "SGD", "SEK", "NOK", "DKK", "MXN", "ZAR", "TRY", "INR",
        "BRL", "KRW", "PLN", "CZK", "HUF", "ILS", "THB", "PHP", "MYR",
    })
    raw_cat = str(pick.get("category") or "").strip().lower()
    if not raw_cat:
        # 2026-11-28: emitters that set only `asset_class` used to fall through
        # to the symbol guess, which cannot classify an ETF — that is how 67
        # `etf_all_strategies::*` rows landed with an EMPTY category. asset_class
        # is already the canonical name, so prefer it over guessing.
        for _alias_key in ("asset_class", "assetClass", "class"):
            _alias_val = str(pick.get(_alias_key) or "").strip().lower()
            if _alias_val:
                raw_cat = _alias_val
                break
    if not raw_cat:
        sym = str(pick.get("symbol") or "").upper()
        if sym.endswith(("USDT", "USDC", "BUSD", "DAI", "PERP")):
            raw_cat = "crypto"
        elif sym.endswith("-USD"):
            raw_cat = "crypto"
        elif sym.endswith("=F"):
            raw_cat = "futures"
        elif sym.endswith("=X"):
            raw_cat = "forex"
        elif sym.count("-") == 1 and all(
            part in _FX_ISO for part in sym.split("-")
        ):
            # e.g. USD-JPY, USD-CHF (signal_validation). Both halves must be
            # real ISO codes, so BTC-USD-style crypto symbols never reach here
            # (they are caught by the -USD branch above).
            raw_cat = "forex"
        # 2026-11-28: last resort — the symbol classifier. 593 picks per sync
        # (e.g. iso_regime_terminal SPY/AMD/GOOGL, which carry no category and no
        # asset_class) were reaching the table with an EMPTY label. `mutual_fund`
        # is deliberately not accepted: it is not a member of the canonical enum,
        # so those rows stay empty for tools/backfill_unknown_category.py.
        if not raw_cat and _detect_asset_class is not None:
            try:
                _det = str(
                    _detect_asset_class(str(pick.get("symbol") or "")) or ""
                ).strip().lower()
            except Exception:
                _det = ""
            if _det in {
                "crypto", "equity", "etf", "forex", "bond", "commodity",
                "futures", "index", "prediction_market", "memecoin",
                "penny_stock",
            }:
                raw_cat = _det
        # else: leave empty — caller knows their pick is unclassifiable

    # STOCKS #7 defense-in-depth (2026-05-31): CRYPTO is the one upstream
    # label that a symbol can conclusively disprove. Use asset_class_from_symbol
    # (which returns UNKNOWN for ambiguous bare crypto tickers) rather than the
    # broader config classifier, which guesses single bare alpha tickers are
    # equities. Honour the veto whether the producer put CRYPTO in `category`
    # or in the fallback `asset_class` field.
    if raw_cat == "crypto" and _asset_class_from_symbol is not None:
        sym_check = str(pick.get("symbol") or "").upper()
        if sym_check:
            detected = _asset_class_from_symbol(sym_check)
            # Preserve the historical plain-ticker equity veto. This fallback
            # matters only after a pick explicitly claimed CRYPTO; unlabelled
            # picks still use the inference path above, and proven crypto suffix
            # formats are classified before reaching this branch.
            if detected == "unknown" and _detect_asset_class is not None:
                broad_detected = _detect_asset_class(sym_check)
                if broad_detected == "equity":
                    detected = "equity"
            if detected and detected not in ("crypto", "unknown"):
                logger.warning(
                    "STOCKS#7 mistag override: pick %s symbol=%s upstream "
                    "category=crypto but classifier=%s — overriding to %s "
                    "(refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)",
                    str(pick.get("id") or "?")[:60],
                    sym_check[:20],
                    detected,
                    detected,
                )
                raw_cat = detected

    # Canonical CRYPTO bucket for pf_registry / forward n trackers (2026-06-06).
    # Re-read only the already-selected category; a separate stale asset_class
    # must not re-overwrite a symbol-corrected label above.
    if raw_cat == "crypto":
        raw_cat = "CRYPTO"

    # 2026-06-11 — INCIDENT_OVERALL#88: category alias normalization at the
    # ingest chokepoint. Maps 'stocks'/'stock'/'penny'/'pennystock' (and any
    # other known alias / casing variant) to the UPPERCASE canonical form at
    # INSERT-time so the case-mess stops regrowing. Unmapped non-empty values
    # pass through UNCHANGED but log a WARNING — future-alias detection, so
    # a brand-new producer tag surfaces in the sync logs instead of silently
    # forking a new category bucket. Empty raw_cat stays empty silently
    # (documented above: caller knows their pick is unclassifiable; the
    # backfill_unknown_category.py symbol auto-tagger owns those rows).
    if raw_cat:
        _cat_key = raw_cat.strip().lower()
        if _cat_key in _CATEGORY_CANONICAL_MAP:
            raw_cat = _CATEGORY_CANONICAL_MAP[_cat_key]
        elif _cat_key not in _CATEGORY_KNOWN_PASSTHROUGH:
            logger.warning(
                "INCIDENT_OVERALL#88 unmapped category alias %r "
                "(pick %s symbol=%s) — passing through unchanged; add to "
                "_CATEGORY_CANONICAL_MAP if this is a legitimate new alias",
                raw_cat,
                str(pick.get("id") or "?")[:60],
                str(pick.get("symbol") or "?")[:20],
            )

    # 2026-06-11 — INCIDENT_OVERALL#131a: compute pnl at close-time.
    # 737 terminal rows (multi_asset_copytrader / cta_replicator /
    # alpha_engine close paths all route through this writer) landed with
    # pnl_pct=NULL despite entry/exit/direction being present — excluded
    # from PF/WR aggregates until a manual backfill (which itself caused the
    # #130 contamination on 06-10). Fill at write time with the exact
    # tools/backfill_resolved_pnl.py formula + price-sanity ratio guard;
    # implausible rows stay NULL and are logged for exit-price repair.
    if (
        pnl is None
        and status in _PNL_FILL_TERMINAL
        and entry_for_verify
        and entry_for_verify > 0
        and exit_for_verify is not None
        and direction_for_verify
    ):
        _filled = _pnl_pct_from_prices(
            entry_for_verify, exit_for_verify, direction_for_verify,
            raw_cat, status,
        )
        if _filled is not None:
            pnl = round(_filled, 4)
            _PNL_VERIFY_STATS["filled_at_close"] += 1
        else:
            _PNL_VERIFY_STATS["fill_skipped_guard"] += 1
            logger.warning(
                "INCIDENT_OVERALL#131a close-time pnl fill SKIPPED for pick "
                "%s symbol=%s status=%s entry=%s exit=%s dir=%s cat=%s — "
                "implausible exit/entry ratio or sign-incoherent vs status; "
                "leaving pnl_pct NULL (row needs exit-price repair, not fill)",
                str(pick.get("id") or "?")[:60],
                str(pick.get("symbol") or "?")[:20],
                status,
                entry_for_verify,
                exit_for_verify,
                direction_for_verify[:8],
                raw_cat[:20],
            )

    return {
        "id": pick.get("id", "")[:100],
        "symbol": (pick.get("symbol") or "")[:20],
        "direction": (pick.get("direction") or pick.get("signal_type") or "")[:10],
        "strategy": (pick.get("strategy") or "")[:100],
        "entry_price": _safe_float(pick.get("entry_price")),
        "take_profit": _safe_float(pick.get("take_profit")),
        "stop_loss": _safe_float(pick.get("stop_loss")),
        "confidence": _safe_float(pick.get("confidence")),
        "elite_score": _safe_float(pick.get("elite_score")),
        "trust_score": _safe_float(pick.get("trust_score")),
        "category": raw_cat[:20],
        "source_system": (pick.get("source_system") or "alpha_engine")[:50],
        "status": status[:20],
        "pnl_pct": pnl,
        "exit_price": exit_price,
        # 2026-05-10: + entry_time fallback. battleground + alpha_engine emit
        # `entry_time` (not created_at / detected_at / timestamp). See
        # reports/battleground_timestamp_gap_2026-05-10/preview.csv.
        "created_at": parse_datetime(
            pick.get("created_at")
            or pick.get("detected_at")
            or pick.get("timestamp")
            or pick.get("entry_time")
        ),
        "closed_at": closed_at,
        "exit_reason": (pick.get("exit_reason") or "")[:30] or None,
    }


# 2026-12-09 (t_83bd24c8): JSON_PICK_SOURCES declares 151 producer paths, and 36 of
# them (29 active + 7 closed) have no file in the tree at main@ecd1f7bc - so a missing
# file per source is structural, not a defect. It must still be COUNTED and named: the
# old bare "File not found, skipping" line (36x per run) let a checkout that had lost
# ALL its inputs report green and sync nothing.
MISSING_PICK_FILES = []


def load_picks(filepath):
    """Load picks from a JSON file. Returns list of dicts or empty list."""
    if not filepath.exists():
        MISSING_PICK_FILES.append(str(filepath))
        log_info(f"File not found, skipping: {filepath.name}")
        return []
    try:
        data = json.loads(filepath.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for key in (
                "picks",
                "active_picks",
                "closed_picks",
                "signals",
                "crypto_signals",
                "stock_signals",
                "forex_signals",
                "active",
                "closed",
                "forward_picks",
                "activeSignals",
                "closedSignals",
                "super_signals",
                "data",
                "results",
                "positions",
                "winners",
                "items",
                "rows",
                "contested_picks",
                "top_picks",
                "trades",
                "closed_trades",
                "live_signals",
                "open_picks",
            ):
                if key in data and isinstance(data[key], list):
                    return data[key]
            nested_picks = data.get("picks")
            if isinstance(nested_picks, dict):
                for key in ("active", "recent_closed", "smart_picks", "closed"):
                    if isinstance(nested_picks.get(key), list):
                        return nested_picks[key]

            list_values = [v for v in data.values() if isinstance(v, list)]
            if len(list_values) == 1:
                return list_values[0]

            log_info(f"No pick list found in {filepath.name}, skipping object payload")
            return []
        log_err(f"Expected list/object in {filepath.name}, got {type(data).__name__}")
        return []
    except (json.JSONDecodeError, OSError) as e:
        log_err(f"Failed to read {filepath.name}: {e}")
        return []


def connect_with_retry():
    """Connect to MySQL with retries for 50webs reliability."""
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            conn = pymysql.connect(
                host=DB_HOST,
                port=DB_PORT,
                user=DB_USER,
                password=resolve_db_password(),
                database=DB_NAME,
                connect_timeout=15,
                read_timeout=30,
                write_timeout=30,
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
            )
            return conn
        except pymysql.Error as e:
            last_err = e
            if attempt < MAX_RETRIES:
                log_info(
                    f"Connection attempt {attempt}/{MAX_RETRIES} failed: {e} "
                    f"— retrying in {RETRY_DELAY}s"
                )
                time.sleep(RETRY_DELAY)
            else:
                log_err(
                    f"All {MAX_RETRIES} connection attempts failed. Last error: {e}"
                )
    raise last_err


# ── Entry-price scale validation ────────────────────────────────────────────
# 2026-06-09 — defense-in-depth: validate entry_price against the symbol's
# latest OHLCV close before INSERT. 7 scale-corrupt rows (|pnl|>1000%,
# e.g. JUPUSDT entry=0.00025 vs real ~0.18, EURUSD exit=735 vs real ~1.16)
# inflated CRYPTO raw PF from 1.02→13.63 and were quarantined. This guard
# rejects future mis-scaled entries at the DB funnel so the clamp + quarantine
# are belt-and-suspenders, not the only defense.
#
# Skipped gracefully when stock_ohlcv has no bar for the symbol.
_ENTRY_SCALE_THRESHOLD_BY_CLASS: dict[str, float] = {
    "FOREX": 100.0,
    "COMMODITY": 50.0,
    "FUTURES": 50.0,
    "EQUITY": 10.0,
    "ETF": 10.0,
    "BOND": 10.0,
    "STOCK": 10.0,
    "INDEX": 10.0,
    # 2026-11-28 — CRYPTO/MEMECOIN are no longer bypassed. The check compares a
    # pick against the close of the SAME symbol, so the crypto price range
    # (0.00000475 to 60k) is irrelevant to it. What matters is the scale of the
    # gap: a decimal-scale bug is a 10x/100x/1000x error, while entry-vs-close
    # drift for the symbol being synced is normally <2x. 20x separates them.
    # Real case this catches: ARBUSDT entry 0.000629 vs a real 0.1148 (182x),
    # which inflated the CRYPTO class mean 9x until it was quarantined.
    "CRYPTO": 20.0,
    "MEMECOIN": 20.0,
    "PENNY_STOCK": 10.0,
}
_ENTRY_SCALE_THRESHOLD_DEFAULT = 10.0


def _validate_entry_price_scale(
    symbol: str,
    entry_price: float,
    category: str,
    price_cache: dict[str, float],
) -> tuple[bool, str]:
    """Return (pass, reason). Pass=False means the entry_price is implausible."""
    if entry_price is None or not symbol or symbol not in price_cache:
        return True, ""  # no OHLCV data → pass gracefully
    close_price = price_cache[symbol]
    if close_price is None or close_price <= 0 or entry_price <= 0:
        return True, ""
    cat = (category or "").upper()
    # 2026-11-28: crypto used to short-circuit here because its price range is
    # extreme. That missed the point — this compares the pick to the close of
    # the SAME symbol, so only the relative gap matters. CRYPTO/MEMECOIN now
    # carry a 20x threshold in the map above.
    # Absolute-value floor: mirror of exit_price check. Catches near-zero
    # corrupt entries for high-priced instruments (e.g. NQ=F entry=0.004
    # vs real ~22,000).
    if close_price > 100.0 and entry_price < 1.0:
        return False, (
            f"entry_price={entry_price} < 1.0 but OHLCV close={close_price} > 100 "
            f"(absolute-value floor — sub-$1 entry implausible for ${close_price:.0f}+ instrument)"
        )
    threshold = _ENTRY_SCALE_THRESHOLD_BY_CLASS.get(cat, _ENTRY_SCALE_THRESHOLD_DEFAULT)
    ratio = max(entry_price / close_price, close_price / entry_price)
    if ratio > threshold:
        return False, (
            f"entry_price={entry_price} vs latest OHLCV close={close_price} "
            f"(ratio {ratio:.1f}x > {threshold:.0f}x threshold for class={cat})"
        )
    return True, ""


def _validate_exit_price_scale(
    symbol: str,
    exit_price: float,
    category: str,
    price_cache: dict[str, float],
) -> tuple[bool, str]:
    """Return (pass, reason). Pass=False means the exit_price is implausible.

    Mirror of _validate_entry_price_scale — catches the 5 non-crypto rows
    with |pnl| > 1000% whose exit_price was at wrong decimal scale
    (e.g. NG=F exit=63095 vs real ~3.50, AUDUSD=X exit=3.21 vs real ~0.64).
    Only applied when exit_price is present (closed positions).

    2026-06-10: added absolute-value floor — when OHLCV close > 100, reject
    exit_price < 1.0. Catches near-zero corrupt exits for high-priced
    instruments (NQ=F ~22,000 with exit ~0.004) that pass the ratio check
    because a tiny numerator produces a ratio within the threshold.
    """
    if exit_price is None or not symbol or symbol not in price_cache:
        return True, ""  # no OHLCV data, or no exit_price → pass gracefully
    close_price = price_cache[symbol]
    if close_price is None or close_price <= 0 or exit_price <= 0:
        return True, ""
    cat = (category or "").upper()
    # 2026-11-28: same change as the entry guard — crypto is compared to its own
    # close, so it uses the 20x CRYPTO threshold instead of being bypassed.
    # Absolute-value floor: if the instrument trades above 100 and the exit
    # price is below 1.0, it's implausible — no instrument that trades at
    # $100+ can exit at sub-$1 (even a 99% crash would be >$1). Catches
    # near-zero corrupt exits (NQ=F at ~22,000 exiting at ~0.004).
    if close_price > 100.0 and exit_price < 1.0:
        return False, (
            f"exit_price={exit_price} < 1.0 but OHLCV close={close_price} > 100 "
            f"(absolute-value floor — sub-$1 exit implausible for ${close_price:.0f}+ instrument)"
        )
    threshold = _ENTRY_SCALE_THRESHOLD_BY_CLASS.get(cat, _ENTRY_SCALE_THRESHOLD_DEFAULT)
    ratio = max(exit_price / close_price, close_price / exit_price)
    if ratio > threshold:
        return False, (
            f"exit_price={exit_price} vs latest OHLCV close={close_price} "
            f"(ratio {ratio:.1f}x > {threshold:.0f}x threshold for class={cat})"
        )
    return True, ""


# ── Bracket geometry validation ─────────────────────────────────────────────
# 2026-11-28 — a pick whose take_profit/stop_loss sits on the WRONG SIDE of its
# own entry was already violated the moment it was written, so the outcome it
# later produces cannot be trusted: a LONG stop above entry triggers instantly,
# and a SHORT take-profit above entry is a loss disguised as a target. The audit
# that motivated this found 1,554 such stops and 1,492 such take-profits in
# trading_picks (plus 539/320 in at_signal_outcomes) — all written by this
# funnel. A data-only repair regrows; rejecting at INSERT does not.
BRACKET_MAX_MULTIPLE = 100.0  # a bracket 100x from entry is not a bracket
_LONG_SIDES = {"LONG", "BUY", "BUY_LONG"}
_SHORT_SIDES = {"SHORT", "SELL", "SELL_SHORT"}


def _validate_bracket_geometry(
    entry_price,
    take_profit,
    stop_loss,
    direction,
) -> tuple[bool, str]:
    """Return (pass, reason). Pass=False means the bracket cannot be real.

    Only geometry is checked here — whether the level is reachable, on the right
    side, and within a plausible multiple of entry. Price SCALE is the entry/
    exit guards' job; this must not duplicate it.
    """
    try:
        entry = float(entry_price) if entry_price is not None else 0.0
    except (TypeError, ValueError):
        return True, ""
    if entry <= 0:
        return True, ""  # no entry to reason about; the scale guard owns that
    side = str(direction or "").strip().upper()
    for label, value in (("take_profit", take_profit), ("stop_loss", stop_loss)):
        if value is None:
            continue
        try:
            val = float(value)
        except (TypeError, ValueError):
            return False, f"{label}={value!r} is not numeric"
        if val <= 0:
            return False, f"{label}={val} <= 0 (not a price level)"
        if side in _LONG_SIDES:
            wrong_side = val <= entry if label == "take_profit" else val >= entry
            if wrong_side:
                return False, (f"LONG {label}={val} is on the wrong side of "
                               f"entry={entry}")
        elif side in _SHORT_SIDES:
            wrong_side = val >= entry if label == "take_profit" else val <= entry
            if wrong_side:
                return False, (f"SHORT {label}={val} is on the wrong side of "
                               f"entry={entry}")
        ratio = max(val / entry, entry / val)
        if ratio > BRACKET_MAX_MULTIPLE:
            return False, (f"{label}={val} is {ratio:.0f}x from entry={entry} "
                           f"(> {BRACKET_MAX_MULTIPLE:.0f}x — not a bracket)")
    return True, ""


# ── Main sync logic ─────────────────────────────────────────────────────────

def sync(dry_run=False):
    """Load picks from JSON files and upsert to MySQL."""
    print("=" * 60)
    print("  Alpha Engine -> MySQL Trading Picks Sync")
    print(f"  Target: {DB_USER}@{DB_HOST}/{DB_NAME}")
    print(f"  Time:   {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC")
    print("=" * 60)

    # Load picks from ALL JSON_PICK_SOURCES
    try:
        sys.path.insert(0, str(SCRIPT_DIR.parent))
        from audit_trail.dashboard_generator import JSON_PICK_SOURCES
    except ImportError:
        log_err("Failed to import JSON_PICK_SOURCES from dashboard_generator")
        JSON_PICK_SOURCES = [
            ("alpha_engine", "alpha_engine/data/active_picks.json", "alpha_engine/data/closed_picks.json")
        ]

    all_active = []
    all_closed = []
    
    for sys_name, active_rel, closed_rel in JSON_PICK_SOURCES:
        src_active = []
        src_closed = []
        
        if active_rel:
            active_path = SCRIPT_DIR.parent / active_rel
            src_active = load_picks(active_path)
            
        if closed_rel:
            closed_path = SCRIPT_DIR.parent / closed_rel
            src_closed = load_picks(closed_path)
        
        # Tag source if missing
        for p in src_active:
            p['source_system'] = p.get('source_system') or sys_name
        for p in src_closed:
            p['source_system'] = p.get('source_system') or sys_name
            
        all_active.extend(src_active)
        all_closed.extend(src_closed)

    log_ok(f"Loaded {len(all_active)} active + {len(all_closed)} closed picks across {len(JSON_PICK_SOURCES)} sources")

    if MISSING_PICK_FILES:
        print(
            f"::warning::Missing-input summary: {len(MISSING_PICK_FILES)} declared pick-source "
            f"file(s) absent from this checkout (structural - 36 of 151 declared source paths ship "
            f"no data file at main). Missing: {', '.join(sorted(os.path.basename(f) for f in set(MISSING_PICK_FILES)))}"
        )

    if not all_active and not all_closed:
        if MISSING_PICK_FILES:
            # Every declared source was absent (or empty). Writing nothing and exiting 0
            # is the green-but-lying case this card exists to remove.
            print(
                f"::error::no picks loaded and {len(MISSING_PICK_FILES)} declared source file(s) "
                "missing - refusing to report a successful sync that would write nothing"
            )
            return 1
        log_info("No picks to sync. Done.")
        return 0

    # 2026-05-09 — Elite-score backfill before sync.
    # `reports/portfolio_lessons_2026-05-08.md` showed 92% of crypto picks
    # (3,128 of 3,394 in 14d) had elite_score=NULL, which made them
    # invisible to the cycle picks workflow. Polymarket-derived sources
    # (prediction_market_agents, copy_trader_polymarket, polymarket_whale_tracker,
    # polymarket_momentum, short_dominant_engine) bypass elite_scorer in their
    # own pipelines. Backfill here so every pick reaching trading_picks gets
    # scored once. Skipped on import failure so the sync still runs in
    # environments where elite_scorer's MC-results data files aren't present.
    unscored_pre = sum(
        1 for p in all_active + all_closed
        if p.get("elite_score") is None or p.get("elite_score") == ""
    )
    try:
        from alpha_engine.elite_scorer import enrich_picks_with_elite_score
        # Score the combined unique-ids list (in-place mutation on shared dicts).
        enrich_picks_with_elite_score(list(all_active) + list(all_closed))
        unscored_post = sum(
            1 for p in all_active + all_closed
            if p.get("elite_score") is None or p.get("elite_score") == ""
        )
        log_ok(
            f"elite_score backfill: scored {unscored_pre - unscored_post} "
            f"of {unscored_pre} previously-unscored picks "
            f"(remaining unscored: {unscored_post})"
        )
    except ImportError as e:
        log_err(f"elite_scorer import failed — proceeding without backfill: {e}")
    except Exception as e:
        log_err(f"elite_scorer backfill error — proceeding with partial fill: {e}")

    # Build rows
    rows = []
    seen_ids = set()
    for pick in all_active + all_closed:
        pid = pick.get("id", "")
        if not pid or pid in seen_ids:
            continue
        seen_ids.add(pid)
        # 2026-05-25: zero-allocate FOREX per reports/EDGE_CRITERIA_ACTION_PLAN_2026-05-24.md.
        # The prior kill-switch existed only at scanner.py:2559 inside nc_quality_gate, which
        # missed multi_asset_copytrader / non_crypto_consensus / combined_confidence_strategy
        # / forex_copy_trader / regime_terminal / prediction_market_agents / alpha_engine — 387
        # FOREX picks leaked since 2026-05-24. This is the single funnel every pick crosses
        # before DB upsert. The 'FOREX_HIGH_CONVICTION' carve-out (cta_replicator only, PF
        # 2.51 n=97 per commit e9dcfdca8) is preserved by the explicit category match. See
        # reports/2026-05-25_forex_zero_allocate_filter_DRAFT.md.
        _raw_cat = str(pick.get("category") or pick.get("asset_class") or "").strip().upper()
        if _raw_cat == "FOREX" and _ae_config.FOREX_HARD_DISABLE:
            _forex_skipped = locals().get("_forex_skipped", 0) + 1
            continue
        # INVERSE_ML sleeve-only CRYPTO mode: suppress non-sleeve crypto at DB funnel.
        try:
            from alpha_engine.emitter_whitelist import passes_inverse_ml_sleeve_gate
            if not passes_inverse_ml_sleeve_gate(pick):
                _sleeve_skipped = locals().get("_sleeve_skipped", 0) + 1
                continue
        except Exception:
            pass
        if os.environ.get("CLEAN_INGEST_V2_ENFORCE", "0") in ("1", "true", "TRUE", "yes"):
            try:
                from tools.clean_ingest_v2 import validate_pick_row
                _ci = validate_pick_row({
                    "symbol": pick.get("symbol"),
                    "asset_class": pick.get("category") or pick.get("asset_class"),
                    "direction": pick.get("direction"),
                    "entry_price": pick.get("entry_price"),
                    "tp_fill_method": pick.get("tp_fill_method"),
                    "submitted_at": pick.get("created_at") or pick.get("entry_date"),
                    "status": pick.get("status"),
                })
                if not _ci.ok:
                    _clean_skipped = locals().get("_clean_skipped", 0) + 1
                    continue
            except Exception:
                pass
        # audit3 kill tribunal at the DB funnel (covers emitters that bypass
        # active_picks_store). Applies to new open rows only; terminal rows
        # keep syncing so outcomes resolve. Fails open.
        if audit3_filter(pick):
            _audit3_skipped = locals().get("_audit3_skipped", 0) + 1
            continue
        try:
            rows.append(pick_to_row(pick))
        except Exception as e:
            continue

    _forex_skipped = locals().get("_forex_skipped", 0)
    if _forex_skipped:
        log_info(f"[FOREX_ZERO_ALLOCATE] suppressed {_forex_skipped} FOREX picks "
                 f"(FOREX_HIGH_CONVICTION preserved per EDGE_CRITERIA_ACTION_PLAN_2026-05-24.md)")
    _sleeve_skipped = locals().get("_sleeve_skipped", 0)
    if _sleeve_skipped:
        log_info(
            f"[INVERSE_ML_SLEEVE] suppressed {_sleeve_skipped} non-sleeve CRYPTO picks "
            f"(set INVERSE_ML_BTC_15M_ENABLED=0 to disable sleeve-only mode)"
        )
    _clean_skipped = locals().get("_clean_skipped", 0)
    if _clean_skipped:
        log_info(f"[CLEAN_INGEST_V2] suppressed {_clean_skipped} picks (set CLEAN_INGEST_V2_ENFORCE=0 to disable)")
    _audit3_skipped = locals().get("_audit3_skipped", 0)
    if _audit3_skipped:
        log_info(f"[AUDIT3_DENYLIST] suppressed {_audit3_skipped} open picks from killed cells "
                 f"(set AUDIT3_DENYLIST_DISABLED=1 to disable)")
    log_ok(f"Prepared {len(rows)} unique rows for upsert")

    # ── Bracket geometry validation (2026-11-28) ────────────────────────────
    # Rejects a take_profit/stop_loss on the wrong side of its own entry, or one
    # more than 100x away. Those rows are what the 2026-11-28 audit found 2,283
    # times in the tables; refusing them here is the only way they stop arriving.
    # Placed before the dry-run return on purpose: it needs no DB, so --dry-run
    # reports exactly how many picks this guard would drop.
    _bracket_skipped = 0
    bracket_validated_rows: list[dict] = []
    for r in rows:
        ok, reason = _validate_bracket_geometry(
            r.get("entry_price"),
            r.get("take_profit"),
            r.get("stop_loss"),
            r.get("direction"),
        )
        if ok:
            bracket_validated_rows.append(r)
        else:
            _bracket_skipped += 1
            log_warn(
                f"[BRACKET] Suppressing {str(r.get('id', '?'))[:50]} "
                f"symbol={r.get('symbol')}: {reason}"
            )
    if _bracket_skipped:
        rows = bracket_validated_rows
        log_info(
            f"[BRACKET] Suppressed {_bracket_skipped} pick(s) with an "
            f"impossible take_profit/stop_loss. {len(rows)} rows remain for upsert."
        )

    if dry_run:
        log_info("[DRY RUN] Would upsert the following picks:")
        for r in rows[:5]:
            print(f"    {r['id'][:50]}  {r['symbol']:>10}  {r['status']:>8}  pnl={r['pnl_pct']}")
        if len(rows) > 5:
            print(f"    ... and {len(rows) - 5} more")
        return 0

    # Connect
    log_info(f"Connecting to {DB_HOST}...")
    conn = connect_with_retry()
    log_ok(f"Connected to MySQL ({DB_HOST})")

    cursor = conn.cursor()

    # ── Entry-price scale validation (2026-06-09) ───────────────────────────
    # Query stock_ohlcv for the latest close per symbol in the batch, then
    # filter out rows whose entry_price is implausible vs market price.
    # Uses the main DB connection (no second connect).  Skipped gracefully
    # when stock_ohlcv has no bar for the symbol.
    #
    # Crypto is BYPASSED (spans micro-cap to BTC); the pnl anomaly clamp
    # [-100,200] + pnl_pct verification are the crypto-only defenses.
    _scale_skipped = 0
    symbols_in_batch = {r.get("symbol") for r in rows if r.get("symbol")}
    price_cache: dict[str, float] = {}
    if symbols_in_batch:
        try:
            placeholders = ",".join(["%s"] * len(symbols_in_batch))
            # Subquery for latest bar per symbol (not ORDER BY scan).
            cursor.execute(
                f"SELECT o.symbol, o.close FROM stock_ohlcv o "
                f"JOIN (SELECT symbol, MAX(timestamp) mt FROM stock_ohlcv "
                f"      WHERE symbol IN ({placeholders}) GROUP BY symbol) m "
                f"ON o.symbol=m.symbol AND o.timestamp=m.mt "
                f"WHERE o.close IS NOT NULL",
                tuple(symbols_in_batch),
            )
            for row in cursor.fetchall():
                sym = row["symbol"]
                if sym not in price_cache:
                    price_cache[sym] = float(row["close"])
            # 2026-11-28: crypto symbols live in crypto_ohlcv, not stock_ohlcv,
            # so this cache was blind to exactly the class the entry guard used
            # to skip — which is why crypto scale corruption reached the table.
            try:
                cursor.execute(
                    f"SELECT o.symbol, o.close FROM crypto_ohlcv o "
                    f"JOIN (SELECT symbol, MAX(timestamp) mt FROM crypto_ohlcv "
                    f"      WHERE symbol IN ({placeholders}) GROUP BY symbol) m "
                    f"ON o.symbol=m.symbol AND o.timestamp=m.mt "
                    f"WHERE o.close IS NOT NULL",
                    tuple(symbols_in_batch),
                )
                for row in cursor.fetchall():
                    sym = row["symbol"]
                    if sym not in price_cache:
                        price_cache[sym] = float(row["close"])
            except Exception as e:
                log_warn(
                    f"Could not load crypto_ohlcv price cache (non-fatal): {e}"
                )
            log_info(
                f"Entry-scale price cache: {len(price_cache)} of "
                f"{len(symbols_in_batch)} symbols have OHLCV data"
            )
        except Exception as e:
            log_warn(f"Could not load stock_ohlcv price cache (non-fatal): {e}")

    validated_rows: list[dict] = []
    for r in rows:
        ok, reason = _validate_entry_price_scale(
            r.get("symbol", ""),
            r.get("entry_price"),
            r.get("category", ""),
            price_cache,
        )
        if ok:
            validated_rows.append(r)
        else:
            _scale_skipped += 1
            log_warn(
                f"[ENTRY_SCALE] Suppressing {r.get('id', '?')[:50]} "
                f"symbol={r.get('symbol')}: {reason}"
            )
    if _scale_skipped:
        rows = validated_rows
        log_info(
            f"[ENTRY_SCALE] Suppressed {_scale_skipped} pick(s) with "
            f"implausible entry_price (belt-and-suspenders with the pnl "
            f"anomaly clamp). {len(rows)} rows remain for upsert."
        )

    # ── Exit-price scale validation (2026-06-09) ───────────────────────────
    # Mirror of the entry-price check above. Catches rows whose exit_price is
    # at a wrong decimal scale (e.g. NG=F exit=63095 vs real ~3.50, AUDUSD
    # exit=3.21 vs real ~0.64). Only applied when exit_price is present
    # (closed positions). Uses the same price_cache loaded above.
    _exit_scale_skipped = 0
    exit_validated_rows: list[dict] = []
    for r in rows:
        if r.get("exit_price") is None:
            # Open position — no exit_price to validate.
            exit_validated_rows.append(r)
            continue
        ok, reason = _validate_exit_price_scale(
            r.get("symbol", ""),
            r.get("exit_price"),
            r.get("category", ""),
            price_cache,
        )
        if ok:
            exit_validated_rows.append(r)
        else:
            _exit_scale_skipped += 1
            log_warn(
                f"[EXIT_SCALE] Suppressing {r.get('id', '?')[:50]} "
                f"symbol={r.get('symbol')}: {reason}"
            )
    if _exit_scale_skipped:
        rows = exit_validated_rows
        log_info(
            f"[EXIT_SCALE] Suppressed {_exit_scale_skipped} pick(s) with "
            f"implausible exit_price. {len(rows)} rows remain for upsert."
        )

    # Bracket geometry is validated above, before the dry-run return.

    # Create table if not exists
    try:
        cursor.execute(CREATE_TABLE_SQL)
        # Backward-compatible migration: older deployments may not have exit_price.
        try:
            cursor.execute(
                "ALTER TABLE trading_picks ADD COLUMN exit_price DECIMAL(20,8) NULL AFTER pnl_pct"
            )
            log_ok("Added missing column `exit_price` to trading_picks")
        except pymysql.Error as col_err:
            # 1060 = duplicate column name (already exists)
            if getattr(col_err, "args", [None])[0] != 1060:
                raise
        conn.commit()
        log_ok("Table `trading_picks` ensured")
        # Composite indexes for query performance (IF NOT EXISTS via CREATE INDEX ... IGNORE)
        _idx_stmts = [
            "CREATE INDEX idx_tp_strategy_status ON trading_picks(strategy, status)",
            "CREATE INDEX idx_tp_asset_status ON trading_picks(category, status)",
            "CREATE INDEX idx_tp_created ON trading_picks(created_at)",
            "CREATE INDEX idx_tp_closed ON trading_picks(closed_at)",
            "CREATE INDEX idx_tp_confidence ON trading_picks(confidence)",
        ]
        for stmt in _idx_stmts:
            try:
                cursor.execute(stmt)
                conn.commit()
            except pymysql.Error as idx_err:
                if getattr(idx_err, "args", [None])[0] != 1061:  # 1061 = duplicate key name
                    log_warn(f"Index creation warning: {idx_err}")
        log_ok("trading_picks indexes ensured")
        # at_pick_outcomes — created here so resolver can write outcomes without
        # a separate DDL migration step
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS at_pick_outcomes (
                -- pick_id widened to varchar(100) on 2026-06-01 to support
                -- composite IDs from genome_revival_battlegro_* sources that
                -- were silently dropped under char(36) by INSERT IGNORE.
                pick_id           VARCHAR(100) PRIMARY KEY,
                symbol            VARCHAR(50),
                strategy          VARCHAR(200),
                asset_class       VARCHAR(20),
                status            ENUM('OPEN','WON','LOST','EXPIRED','FLAT') NOT NULL,
                resolution_method ENUM('TP_HIT','SL_HIT','TIME_EXPIRED','MANUAL'),
                pnl_pct           DECIMAL(10,4),
                resolved_at       DATETIME,
                resolver_version  VARCHAR(20),
                forward_test_only BOOLEAN DEFAULT FALSE,
                forward_validated   BOOLEAN DEFAULT FALSE,
                _gated_forward_test_isolated BOOLEAN DEFAULT FALSE,
                INDEX idx_po_status   (status),
                INDEX idx_po_strategy (strategy),
                INDEX idx_po_resolved (resolved_at),
                INDEX idx_po_asset    (asset_class)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        conn.commit()
        log_ok("Table `at_pick_outcomes` ensured")
        # P0 §15 (2026-06-01 fires): One-time prod ALTER for forward_test isolation tags
        # (required on existing ejaguiar1_stocks DB before the writer skips + health checks are fully live):
        # ALTER TABLE at_pick_outcomes
        #   ADD COLUMN forward_test_only BOOLEAN DEFAULT FALSE,
        #   ADD COLUMN forward_validated BOOLEAN DEFAULT FALSE,
        #   ADD COLUMN _gated_forward_test_isolated BOOLEAN DEFAULT FALSE;
    except pymysql.Error as e:
        log_err(f"Failed to create table: {e}")
        conn.close()
        return 1

    # Pre-flight soft-dedup: the uq_trading_picks_dedup UNIQUE constraint uses created_at,
    # but created_at is NULL for many sources (e.g. mega_mutation). MySQL treats NULL != NULL
    # in UNIQUE indexes, so the constraint silently allows duplicate closed-state rows.
    # Fix: before the upsert loop, fetch all (source_system, symbol, entry_price, exit_price,
    # DATE(closed_at)) tuples for closed rows and skip rows that already exist.
    _closed_rows = [r for r in rows if r.get("closed_at") is not None and r.get("exit_price") is not None]
    _existing_closed_keys: set = set()
    if _closed_rows:
        try:
            _src_syms = list({(r.get("source_system", ""), r["symbol"]) for r in _closed_rows})
            for _src, _sym in _src_syms:
                cursor.execute(
                    "SELECT ROUND(entry_price,6), ROUND(exit_price,6), DATE(closed_at) "
                    "FROM trading_picks WHERE source_system=%s AND symbol=%s "
                    "AND closed_at IS NOT NULL AND exit_price IS NOT NULL "
                    "AND status NOT IN ('OPEN','ABANDONED','FLAT')",
                    (_src, _sym),
                )
                for _ex in cursor.fetchall():
                    _existing_closed_keys.add((_src, _sym, float(_ex[0]), float(_ex[1]), str(_ex[2])))
        except Exception as _de:
            log_warn(f"Soft-dedup pre-fetch failed (non-fatal): {_de}")

    # 2026-06-12 (#dup-73.9%): NEW ACTIVE rows arrive with fresh ids every emitter
    # cycle, so the id-keyed upsert re-inserts the same (source,symbol,direction,
    # strategy,day) pick 5-10x — 3,037 of 4,110 rows in the last 7d were dups,
    # and the worst emitters are HARD-KILLED sources whose picks shouldn't sync
    # at all. Preload: existing ids (so close/update flows are never skipped)
    # + active-day keys for the dedup guard.
    _existing_ids: set = set()
    _active_day_keys: set = set()
    try:
        cursor.execute(
            "SELECT id, source_system, symbol, UPPER(COALESCE(direction,'')), "
            "COALESCE(strategy,''), DATE(created_at) FROM trading_picks "
            "WHERE created_at >= DATE_SUB(NOW(), INTERVAL 14 DAY)")
        for (_id, _src, _sym, _dir, _strat, _day) in cursor.fetchall():
            _existing_ids.add(str(_id))
            _active_day_keys.add((_src or "", _sym, _dir, _strat, str(_day)))
    except Exception as _de:
        log_warn(f"Active-day dedup pre-fetch failed (non-fatal): {_de}")

    try:
        from alpha_engine.emitter_discipline import is_emission_allowed as _gate
    except Exception:
        _gate = None

    def _active_day_key(row: dict):
        try:
            return ((row.get("source_system") or ""), row["symbol"],
                    str(row.get("direction") or "").upper(),
                    str(row.get("strategy") or ""),
                    str(row.get("created_at"))[:10])
        except Exception:
            return None

    def _soft_dedup_key(row: dict):
        if row.get("closed_at") is None or row.get("exit_price") is None:
            return None
        from decimal import Decimal
        try:
            ep = round(float(row.get("entry_price") or 0), 6)
            xp = round(float(row.get("exit_price") or 0), 6)
            closed_date = str(row["closed_at"])[:10]
            return (row.get("source_system", ""), row["symbol"], ep, xp, closed_date)
        except Exception:
            return None

    # Upsert rows in batches
    inserted = 0
    duplicates = 0
    errors = 0
    batch_size = 50

    for i in range(0, len(rows), batch_size):
        batch = rows[i : i + batch_size]
        for row in batch:
            # P0B gate: picks from killed sources/strategies don't sync at all
            # (close/update flows for EXISTING ids still pass — kills stop NEW rows).
            if _gate is not None and str(row.get("id")) not in _existing_ids:
                try:
                    _ok, _why = _gate(row.get("strategy") or "", row.get("source_system") or "")
                    if not _ok:
                        duplicates += 1
                        continue
                except Exception:
                    pass  # fail-open
            # Active-day dedup: a NEW id for an already-emitted
            # (source,symbol,direction,strategy,day) is a re-emission, not a pick.
            _adk = _active_day_key(row)
            if (_adk and str(row.get("id")) not in _existing_ids
                    and _adk in _active_day_keys):
                duplicates += 1
                continue
            # Soft-dedup: skip closed rows that already exist under a different id
            _sdk = _soft_dedup_key(row)
            if _sdk and _sdk in _existing_closed_keys:
                duplicates += 1
                if duplicates <= 5:
                    log_info(f"Soft-dedup skip for {row['id'][:50]}: closed key already in DB")
                continue
            try:
                cursor.execute(UPSERT_SQL, row)
                inserted += 1
                if _sdk:
                    _existing_closed_keys.add(_sdk)  # prevent intra-batch duplicates
                if _adk:
                    _active_day_keys.add(_adk)
                _existing_ids.add(str(row.get("id")))
            except pymysql.Error as e:
                errno = getattr(e, "args", [None])[0]
                # 1062 = duplicate on uq_trading_picks_dedup — row already stored under another id
                if errno == 1062:
                    duplicates += 1
                    if duplicates <= 5:
                        log_info(f"Dedup skip for {row['id'][:50]}: already in DB")
                    continue
                errors += 1
                if errors <= 5:
                    log_err(f"Upsert failed for {row['id'][:50]}: {e}")
        try:
            conn.commit()
        except pymysql.Error as e:
            log_err(f"Commit failed for batch starting at {i}: {e}")
            errors += len(batch)

    # Summary
    print()
    print("-" * 60)
    log_ok(f"Sync complete: {inserted} upserted, {duplicates} dedup skipped, {errors} errors")

    # 2026-05-31 — pnl_pct verification summary.
    _v = _PNL_VERIFY_STATS
    log_ok(
        f"pnl_pct verify: checked={_v['checked']} ok={_v['ok']} "
        f"mismatch={_v['mismatch']} skipped_no_inputs={_v['skipped_no_inputs']} "
        f"filled_at_close={_v['filled_at_close']} "
        f"fill_skipped_guard={_v['fill_skipped_guard']} "
        f"(tolerance={PNL_VERIFY_TOLERANCE_PCT} pp; mismatches were dropped to NULL)"
    )
    if _v["mismatch"] > 0:
        log_err(
            f"WARN: {_v['mismatch']} row(s) had upstream pnl_pct disagreeing with "
            "compute_pnl(entry,exit,direction) — dropped to NULL. See per-row warnings above."
        )

    # Quick count verification
    try:
        cursor.execute("SELECT COUNT(*) AS cnt FROM trading_picks")
        total = cursor.fetchone()["cnt"]
        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM trading_picks WHERE status = 'ACTIVE'"
        )
        active_cnt = cursor.fetchone()["cnt"]
        log_ok(f"DB totals: {total} picks ({active_cnt} active)")
    except pymysql.Error:
        pass

    conn.close()
    # Tolerate small row-level data errors when bulk upsert succeeded.
    # Why: ELITE scorer sometimes hits picks with non-numeric risk_reward
    # ('HIGH'/'LOW'/'MEDIUM' from upstream feed); these are flagged + logged,
    # but the bulk DB write is otherwise healthy. Hard-fail only when error
    # rate is high (>1%) or no rows landed at all.
    if errors == 0:
        return 0
    if inserted > 0 and errors * 100 <= inserted:
        return 0
    return 1


def ghost_clusters(cursor, min_rows=50, min_days=2, limit=25):
    """Closed rows that share one trade identity across MULTIPLE days.

    The soft-dedup key in sync() is (source_system, symbol, entry_price, exit_price, DATE(closed_at))
    - the day is deliberately part of it, because re-closing a pick on a later day would otherwise be
    indistinguishable from a genuinely separate trade. The consequence is that a pick re-resolved on N
    days becomes N closed rows with the same PnL.

    /audit's db_health check reports this as "ghost rows" (24,066 at 2026-12-10T01:05Z, 11 cohorts,
    two producers: meta_strategy on memecoins and vt_equity_two_day_rsi_reversal on AAPL). This
    function is the read-only query behind that number, so an operator can name the offenders without
    guessing. It writes nothing.

    Returns [(source_system, symbol, entry_price, exit_price, n, days)] ordered by n desc.
    """
    cursor.execute(
        """
        SELECT source_system, symbol,
               ROUND(entry_price, 6) AS entry, ROUND(exit_price, 6) AS exitp,
               COUNT(*) AS n, COUNT(DISTINCT DATE(closed_at)) AS days
        FROM trading_picks
        WHERE closed_at IS NOT NULL AND exit_price IS NOT NULL
          AND status NOT IN ('OPEN', 'ABANDONED', 'FLAT')
        GROUP BY source_system, symbol, entry, exitp
        HAVING COUNT(*) >= %s AND COUNT(DISTINCT DATE(closed_at)) >= %s
        ORDER BY n DESC
        LIMIT %s
        """,
        (min_rows, min_days, limit),
    )
    return [(r[0], r[1], float(r[2]) if r[2] is not None else None,
             float(r[3]) if r[3] is not None else None, int(r[4]), int(r[5]))
            for r in cursor.fetchall()]


def audit_duplicates(min_rows=50, limit=25):
    """Print the cross-day duplicate clusters and the row total they account for."""
    conn = connect_with_retry()
    if conn is None:
        log_err("Could not connect; cannot audit duplicates")
        return 2
    try:
        cur = conn.cursor()
        clusters = ghost_clusters(cur, min_rows=min_rows, limit=limit)
        if not clusters:
            print(f"No cross-day closed clusters with >= {min_rows} rows.")
            return 0
        total = sum(c[4] for c in clusters)
        print(f"{len(clusters)} cross-day closed cluster(s), {total:,} rows:")
        for src, sym, entry, exitp, n, days in clusters:
            print(f"  {src:<22} {sym:<12} entry={entry} exit={exitp} rows={n:<6} days={days}")
            if n >= 1000 and days > 1:
                print(f"::warning title=ghost rows::{src}/{sym} entry={entry} exit={exitp}: {n} closed rows "
                      f"across {days} days - one trade identity re-closed repeatedly")
        return 0
    finally:
        try:
            conn.close()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(
        description="Sync Alpha Engine picks to MySQL (50webs)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be synced without writing to DB",
    )
    parser.add_argument(
        "--audit-duplicates",
        action="store_true",
        help="Read-only: list closed rows that share one trade identity across multiple days "
             "(the /audit 'ghost rows' class) and exit",
    )
    parser.add_argument("--min-rows", type=int, default=50,
                        help="With --audit-duplicates: cluster size floor (default 50)")
    args = parser.parse_args()
    if args.audit_duplicates:
        sys.exit(audit_duplicates(min_rows=args.min_rows))
    sys.exit(sync(dry_run=args.dry_run))


if __name__ == "__main__":
    main()