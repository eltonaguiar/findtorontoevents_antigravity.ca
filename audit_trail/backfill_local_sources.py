#!/usr/bin/env python3
"""
Backfill local data sources (SQLite DBs + JSON pick files) into MySQL ejaguiar1_stocks.

This script imports data NOT already covered by the existing MySQL tables:
  1. data/live_picks.db:pick_history  (4,020 rows — central forward-tracking)
  2. KIMI_FEB172026/data/kimi_trading.db:signals (141 rows)
  3. KIMI_RISEOFTHECLAW/data/signal_tracker.db:tracked_signals (1,038 TP/SL outcomes)
  4. signal_recorder/data/signal_log.db:signal_log + signal_outcomes (151+82)
  5. sandbox/data/opposite_day.db:opposite_picks (175)
  6. coinglass_strategies/data/coinglass.db:signals (5)
  7. battleground closed_picks.json (180)
  8. ml_battleground closed_picks.json (62 across 6 systems)
  9. mercury2 closed_picks.json (46)
  10. breakout_arena closed_picks.json (across 3 approaches)
  11. alpha_engine closed_picks.json (188)
  12. crypto_ml_edge active_picks.json (10)

Target tables created if not exist:
  - at_local_picks  (unified picks from all local sources)
  - at_signal_outcomes  (TP/SL validated outcomes)

Run:  py -m audit_trail.backfill_local_sources
"""

import json
import os
import sys
import sqlite3
import glob
from pathlib import Path
from datetime import datetime
from alpha_engine.emitter_discipline import is_emission_allowed

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

try:
    import pymysql
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pymysql"],
                          stdout=subprocess.DEVNULL)
    import pymysql

try:
    from alpha_engine.config import EQUITY_SYMBOLS, LARGE_CAP_EQUITY_SYMBOLS
    _EQUITY_ALLOWLIST = frozenset(EQUITY_SYMBOLS.keys()) | LARGE_CAP_EQUITY_SYMBOLS
except Exception:  # defensive: keep mirror functional if config import fails
    _EQUITY_ALLOWLIST = frozenset({
        "SPY", "QQQ", "IWM", "TLT", "GLD", "SLV", "COPX", "VIX", "DIA",
        "AAPL", "MSFT", "TSLA", "NVDA", "AMZN", "GOOGL", "META", "AMD",
        "NFLX",
    })

_UNKNOWN_TOKENS = {"", "UNKNOWN", "NONE", "NULL"}

# 2026-12-06: the canonical symbol classifier — the single source of truth for
# "what asset is this ticker". Used to veto an upstream CRYPTO tag that the
# symbol itself disproves. Defensive import: keep the mirror functional if the
# package cannot be imported (e.g. a partial checkout).
try:
    from alpha_engine.asset_class import asset_class_from_symbol as _symbol_class
except Exception:  # pragma: no cover - defensive for partial checkouts
    _symbol_class = None  # type: ignore[assignment]

# at_signal_outcomes stores pnl_pct in PERCENT (honest_kill_switch, money_ready
# and build_pf_registry all treat it that way), while several source ledgers
# write a FRACTION (alpha_engine/data/closed_picks.json canonical, multi_asset,
# ...). Convert with the shared helper at this merge boundary so a fraction row
# is not recorded as a 100x-too-small outcome.
try:
    from alpha_engine.pnl_units import PERCENT as _PNL_PERCENT, to_percent as _pnl_to_percent
except Exception:  # pragma: no cover - defensive for partial checkouts
    _pnl_to_percent = None  # type: ignore[assignment]
    _PNL_PERCENT = "percent"

# Classes the canonical classifier may return that this table can hold. Anything
# else (notably mutual_fund, which is not in the canonical enum) is treated as
# "no opinion" so the legacy heuristics below still get a chance.
_SYMBOL_CLASS_ACCEPTED = frozenset(
    {"CRYPTO", "EQUITY", "ETF", "BOND", "FOREX", "FUTURES", "COMMODITY"}
)


def _canonical_symbol_class(s):
    """Symbol-proven asset class (uppercase), or "" when the classifier has no opinion."""
    if _symbol_class is None or not s:
        return ""
    try:
        got = str(_symbol_class(s) or "").strip().upper()
    except Exception:
        return ""
    return got if got in _SYMBOL_CLASS_ACCEPTED else ""


def derive_asset_class(s, row_asset_class=None):
    """Derive asset class for a pick.

    P0 fix (PR #118 follow-up): if the source row already carries an
    asset_class (non-empty, non-UNKNOWN), HONOR IT — do not re-derive from
    symbol. Only fall back to symbol-based derivation when the source row
    has no asset_class. EQUITY allowlist is now imported from
    `alpha_engine.config.EQUITY_SYMBOLS` (+ LARGE_CAP_EQUITY_SYMBOLS),
    replacing the 13-symbol hard-coded set that mis-classified AMZN/GOOGL/
    META/AMD/NFLX as UNKNOWN.

    2026-12-06 — the one exception to "honor the upstream label": a bare
    CRYPTO tag on a symbol the canonical classifier proves is NOT crypto.
    Honoring it verbatim was the producer-side root of 156 rows in
    at_signal_outcomes whose asset_class='CRYPTO' but whose symbol is an ETF
    (GLD, VTI, SMH, ARKK), a bond ETF (IEF, TLT, AGG, JNK), a futures contract
    (ES=F, NQ=F, ZW=F) or a forex pair (NZDUSD=X, CADJPY=X) — every one of
    which landed in the CRYPTO book and corrupted its win-rate. A symbol that
    ends in =F/=X, carries a stablecoin suffix, is 6-char fiat pair, or is a
    known ETF/BOND ticker cannot be crypto, so the symbol wins.

    Non-CRYPTO upstream labels are still honored unchanged: a strategy that
    tags IEF as "bond" and one that tags it "etf" are both describing a real
    non-crypto asset, and re-deriving would only churn the buckets.
    """
    rac = ""
    if row_asset_class is not None:
        rac = str(row_asset_class).strip().upper()
        if rac in _UNKNOWN_TOKENS:
            rac = ""

    sym_class = _canonical_symbol_class(s)

    if rac:
        if rac == "CRYPTO" and sym_class and sym_class != "CRYPTO":
            print(
                "[backfill_local_sources] asset_class CRYPTO mistag corrected: "
                f"symbol={s!r} upstream=CRYPTO -> {sym_class} "
                "(symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)"
            )
            return sym_class
        return rac

    if sym_class:
        return sym_class

    s_raw = s.upper()
    s = s_raw.replace("-", "")
    # 2026-06-12 (#14): 21,676 at_signal_outcomes rows sat UNKNOWN because this
    # fell through for (a) BARE crypto codes (ADA/DOT/SOL... no USDT suffix —
    # 21k+ rows), (b) USD-base forex (USD-JPY: "USD" was missing from
    # forex_bases), (c) futures "=F" codes. Rules below close all three.
    if s_raw.endswith("=F"):
        return "FUTURES"
    if s_raw.startswith("^"):
        return "INDEX"
    meme = {"DOGE", "SHIB", "PEPE", "BONK", "FLOKI", "WIF", "BOME", "FAI", "ROBO", "EDGE", "MANTRA", "PHA"}
    forex_bases = {"EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF", "USD"}
    bare_crypto = {"BTC", "ETH", "SOL", "ADA", "DOT", "AVAX", "LINK", "XRP", "BNB",
                   "MATIC", "POL", "ATOM", "UNI", "LTC", "BCH", "ETC", "XLM", "ALGO",
                   "NEAR", "FTM", "APT", "ARB", "OP", "INJ", "TIA", "SUI", "SEI",
                   "RUNE", "AAVE", "MKR", "CRV", "SNX", "COMP", "GRT", "FIL", "ICP",
                   "HBAR", "VET", "EGLD", "THETA", "AXS", "SAND", "MANA", "GALA",
                   "ENJ", "CHZ", "ONDO", "RENDER", "JUP", "ENA", "DYDX", "TON", "TRX"}
    if s in _EQUITY_ALLOWLIST:
        return "EQUITY"
    for m in meme:
        if m in s:
            return "MEMECOIN"
    if s in bare_crypto:
        return "CRYPTO"
    for b in forex_bases:
        if s.startswith(b) and len(s) >= 6 and not s.endswith("USDT"):
            return "FOREX"
    if s.endswith("USDT") or s.endswith("USD") or s.endswith("BTC"):
        return "CRYPTO"
    return "UNKNOWN"


def safe_float(v):
    if v is None:
        return None
    try:
        f = float(v)
        return None if f != f else f
    except (ValueError, TypeError):
        return None


def safe_ts(v):
    """Normalize timestamp to MySQL DATETIME format."""
    if not v:
        return None
    s = str(v).replace("T", " ").replace("Z", "").replace("+00:00", "")[:19]
    if len(s) < 10:
        return None
    return s


def create_tables(cur):
    """Create target tables if not exist."""
    cur.execute("""
    CREATE TABLE IF NOT EXISTS at_local_picks (
        id              INT AUTO_INCREMENT PRIMARY KEY,
        symbol          VARCHAR(50)     NOT NULL,
        direction       VARCHAR(10)     DEFAULT 'LONG',
        entry_price     DECIMAL(18,8)   DEFAULT NULL,
        take_profit     DECIMAL(18,8)   DEFAULT NULL,
        stop_loss       DECIMAL(18,8)   DEFAULT NULL,
        confidence      DECIMAL(5,4)    DEFAULT NULL,
        strategy        VARCHAR(100)    DEFAULT NULL,
        source_system   VARCHAR(100)    NOT NULL COMMENT 'e.g. alpha_engine, mercury2, kimi, battleground',
        source_file     VARCHAR(200)    DEFAULT NULL COMMENT 'Original file path',
        asset_class     VARCHAR(20)     DEFAULT 'CRYPTO',
        status          VARCHAR(20)     DEFAULT 'OPEN' COMMENT 'OPEN/CLOSED/WON/LOST/EXPIRED',
        exit_price      DECIMAL(18,8)   DEFAULT NULL,
        exit_reason     VARCHAR(50)     DEFAULT NULL,
        pnl_pct         DECIMAL(10,4)   DEFAULT NULL,
        signal_timestamp DATETIME       DEFAULT NULL,
        created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_symbol     (symbol),
        INDEX idx_system     (source_system),
        INDEX idx_strategy   (strategy),
        INDEX idx_status     (status),
        INDEX idx_signal_ts  (signal_timestamp),
        UNIQUE INDEX idx_dedup (symbol, direction, source_system, signal_timestamp)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS at_signal_outcomes (
        id              INT AUTO_INCREMENT PRIMARY KEY,
        symbol          VARCHAR(50)     NOT NULL,
        direction       VARCHAR(10)     DEFAULT 'LONG',
        entry_price     DECIMAL(18,8)   DEFAULT NULL,
        take_profit     DECIMAL(18,8)   DEFAULT NULL,
        stop_loss       DECIMAL(18,8)   DEFAULT NULL,
        exit_price      DECIMAL(18,8)   DEFAULT NULL,
        outcome         VARCHAR(20)     DEFAULT NULL COMMENT 'TP_HIT/SL_HIT/EXPIRED/OPEN',
        pnl_pct         DECIMAL(10,4)   DEFAULT NULL,
        source_system   VARCHAR(100)    NOT NULL,
        strategy        VARCHAR(100)    DEFAULT NULL,
        asset_class     VARCHAR(20)     DEFAULT 'CRYPTO',
        opened_at       DATETIME        DEFAULT NULL,
        closed_at       DATETIME        DEFAULT NULL,
        created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_symbol     (symbol),
        INDEX idx_outcome    (outcome),
        INDEX idx_system     (source_system),
        UNIQUE INDEX idx_dedup (symbol, direction, source_system, opened_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """)
    print("Tables at_local_picks and at_signal_outcomes ready.")


_PICK_SQL = (
    "INSERT IGNORE INTO at_local_picks "
    "(symbol, direction, entry_price, take_profit, stop_loss, confidence, "
    "strategy, source_system, source_file, asset_class, status, exit_price, "
    "exit_reason, pnl_pct, signal_timestamp) "
    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
)
_OUTCOME_SQL = (
    "INSERT IGNORE INTO at_signal_outcomes "
    "(symbol, direction, entry_price, take_profit, stop_loss, exit_price, "
    "outcome, pnl_pct, source_system, strategy, asset_class, opened_at, closed_at) "
    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
)
_BATCH_SIZE = 500


def _build_pick_row(symbol, direction, entry, tp, sl, confidence, strategy,
                    source_system, source_file, status, exit_price, exit_reason,
                    pnl_pct, signal_ts, row_asset_class=None):
    # P0B 2026-06-12: central emission gate
    allowed, _reason = is_emission_allowed(strategy, source_system)
    if not allowed:
        return None
    return (
        symbol, direction or "LONG", safe_float(entry), safe_float(tp),
        safe_float(sl), safe_float(confidence), strategy,
        source_system, source_file,
        derive_asset_class(symbol, row_asset_class),
        status or "OPEN", safe_float(exit_price), exit_reason,
        safe_float(pnl_pct), safe_ts(signal_ts),
    )


def _build_outcome_row(symbol, direction, entry, tp, sl, exit_price, outcome,
                       pnl_pct, source_system, strategy, opened_at, closed_at,
                       row_asset_class=None):
    # P0B 2026-06-12: central emission gate
    allowed, _reason = is_emission_allowed(strategy, source_system)
    if not allowed:
        return None
    # idx_dedup UNIQUE(symbol,direction,source_system,opened_at) only fires
    # when opened_at is non-NULL. Fall back to closed_at; skip timestamp-less rows.
    safe_opened = safe_ts(opened_at) or safe_ts(closed_at)
    if safe_opened is None:
        return None
    return (
        symbol, direction or "LONG", safe_float(entry), safe_float(tp),
        safe_float(sl), safe_float(exit_price), outcome,
        safe_float(pnl_pct), source_system, strategy,
        derive_asset_class(symbol, row_asset_class),
        safe_opened, safe_ts(closed_at),
    )


def _flush_batch(cur, sql, rows, batch_size=_BATCH_SIZE):
    """Execute batched INSERT IGNORE chunks and commit once per batch."""
    if not rows:
        return 0
    total = 0
    conn = getattr(cur, "connection", None)
    for idx in range(0, len(rows), batch_size):
        chunk = rows[idx:idx + batch_size]
        try:
            cur.executemany(sql, chunk)
            if cur.rowcount and cur.rowcount > 0:
                total += cur.rowcount
        except Exception:
            for row in chunk:
                try:
                    cur.execute(sql, row)
                    if cur.rowcount and cur.rowcount > 0:
                        total += cur.rowcount
                except Exception:
                    pass
        if conn is not None:
            try:
                conn.commit()
            except Exception:
                pass
    return total


def insert_pick(cur, symbol, direction, entry, tp, sl, confidence, strategy,
                source_system, source_file, status, exit_price, exit_reason,
                pnl_pct, signal_ts, row_asset_class=None):
    row = _build_pick_row(
        symbol, direction, entry, tp, sl, confidence, strategy,
        source_system, source_file, status, exit_price, exit_reason,
        pnl_pct, signal_ts, row_asset_class=row_asset_class,
    )
    if row is None:
        return 0
    try:
        cur.execute(_PICK_SQL, row)
        return cur.rowcount
    except Exception:
        return 0


def insert_outcome(cur, symbol, direction, entry, tp, sl, exit_price, outcome,
                   pnl_pct, source_system, strategy, opened_at, closed_at,
                   row_asset_class=None):
    row = _build_outcome_row(
        symbol, direction, entry, tp, sl, exit_price, outcome,
        pnl_pct, source_system, strategy, opened_at, closed_at,
        row_asset_class=row_asset_class,
    )
    if row is None:
        return 0
    try:
        cur.execute(_OUTCOME_SQL, row)
        return cur.rowcount
    except Exception:
        return 0


def load_json_picks(cur, filepath, source_system, is_closed=False):
    """Load picks from a JSON file (active_picks.json or closed_picks.json).

    Returns (picks_count, outcomes_count). For closed picks, also inserts
    into at_signal_outcomes so the signal_outcomes table gets populated
    from JSON sources (not just SQLite). Fixes the 82-day staleness gap.
    """
    path = REPO / filepath
    if not path.exists():
        return 0, 0
    try:
        data = json.loads(path.read_text())
    except Exception:
        return 0, 0
    if not isinstance(data, list):
        return 0, 0

    pick_rows = []
    outcome_rows = []
    for p in data:
        symbol = p.get("symbol", p.get("ticker", ""))
        if not symbol:
            continue
        direction = p.get("direction", p.get("signal", "LONG"))
        if isinstance(direction, str):
            direction = direction.upper()
            if direction == "BUY":
                direction = "LONG"
            elif direction == "SELL":
                direction = "SHORT"

        status = "OPEN"
        raw_exit_reason = None
        exit_price = None
        exit_reason = None
        pnl = None
        if is_closed:
            raw_status = p.get("status", p.get("exit_reason", "CLOSED"))
            raw_exit_reason = p.get("exit_reason", p.get("close_reason"))
            status = str(raw_status).upper()
            if status in ("WON", "WIN", "CLOSED_TP", "TP_HIT"):
                status = "WON"
            elif status in ("LOST", "LOSS", "CLOSED_SL", "SL_HIT"):
                status = "LOST"
            elif status in ("EXPIRED",):
                status = "EXPIRED"
            else:
                status = "CLOSED"
            exit_price = p.get("exit_price", p.get("close_price"))
            exit_reason = raw_exit_reason
            pnl = p.get("pnl_pct", p.get("net_pnl_pct", p.get("return_pct")))

            # Sign-coherence guard (mirrors mysql_client.py mysql_close_trade):
            # If exit_reason claims TP/WON but pnl is negative (or SL/LOST but
            # pnl is positive), trust the pnl sign. Source files can contain
            # contradictory reason+pnl data that produces the WON-vs-PnL
            # contradiction flagged in db_health.json.
            pnl_f = safe_float(pnl) if pnl is not None else None
            if status in ("WON", "WIN", "CLOSED_TP", "TP_HIT") and pnl_f is not None and pnl_f < 0:
                status = "LOST"
            elif status in ("LOST", "LOSS", "CLOSED_SL", "SL_HIT") and pnl_f is not None and pnl_f > 0:
                status = "WON"

            # Infer WON/LOST from pnl when status is still ambiguous (CLOSED)
            if status == "CLOSED" and pnl_f is not None:
                if pnl_f > 0:
                    status = "WON"
                elif pnl_f < 0:
                    status = "LOST"

        ts = p.get("timestamp", p.get("signal_timestamp", p.get("date",
             p.get("created_at", p.get("generated_at", p.get("pick_date"))))))

        strategy = p.get("strategy", p.get("strategy_name", p.get("algorithm")))
        entry = p.get("entry_price", p.get("entry", p.get("price")))
        tp = p.get("take_profit", p.get("tp_price", p.get("tp", p.get("target_price"))))
        sl = p.get("stop_loss", p.get("sl_price", p.get("sl", p.get("stop_price"))))

        row_ac = p.get("asset_class") or p.get("assetClass")
        pick_row = _build_pick_row(
            symbol, direction, entry, tp, sl,
            p.get("confidence"), strategy, source_system, filepath,
            status, exit_price, exit_reason, pnl, ts,
            row_asset_class=row_ac,
        )
        if pick_row is not None:
            pick_rows.append(pick_row)

        # ── Also insert into at_signal_outcomes for closed picks ──
        # This was MISSING before 2026-05-27 — only SQLite sources
        # populated at_signal_outcomes. JSON closed picks (46K+ rows
        # across 12+ systems) were silently skipped, leaving the table
        # 82 days stale.
        if is_closed and status not in ("OPEN",):
            # Map status to outcome enum: TP_HIT / SL_HIT / EXPIRED
            if exit_reason:
                reason_upper = str(exit_reason).upper()
                if reason_upper in ("TP", "TP_HIT", "TP_HIT_RESOLVED", "TP2_HIT", "TP1_HIT"):
                    outcome = "TP_HIT"
                elif reason_upper in ("SL", "SL_HIT", "SL_HIT_RESOLVED", "TRAILING_STOP"):
                    outcome = "SL_HIT"
                elif reason_upper in ("EXPIRED", "TIME_EXPIRY", "EXPIRED_BACKLOG"):
                    outcome = "EXPIRED"
                else:
                    outcome = "WON" if status == "WON" else ("LOST" if status == "LOST" else "EXPIRED" if status == "EXPIRED" else None)
            else:
                outcome = "WON" if status == "WON" else ("LOST" if status == "LOST" else "EXPIRED" if status == "EXPIRED" else None)

            if outcome:
                closed_at = p.get("closed_at", p.get("exit_timestamp", p.get("resolved_at",
                             p.get("close_date", p.get("timestamp")))))
                if _pnl_to_percent is not None and pnl is not None:
                    _probe = dict(p)
                    _probe.update({"pnl_pct": pnl, "entry_price": entry,
                                   "exit_price": exit_price, "direction": direction})
                    pnl = _pnl_to_percent(_probe, default=_PNL_PERCENT)
                out_row = _build_outcome_row(
                    symbol, direction, entry, tp, sl, exit_price,
                    outcome, pnl, source_system, strategy, ts, closed_at,
                    row_asset_class=row_ac,
                )
                if out_row is not None:
                    outcome_rows.append(out_row)

    picks_cnt = _flush_batch(cur, _PICK_SQL, pick_rows)
    outcomes_cnt = _flush_batch(cur, _OUTCOME_SQL, outcome_rows)
    return picks_cnt, outcomes_cnt


def load_sqlite_table(cur, db_path, table, source_system):
    """Load picks from a SQLite table."""
    full_path = REPO / db_path
    if not full_path.exists():
        return 0, 0

    try:
        db = sqlite3.connect(str(full_path))
        db.row_factory = sqlite3.Row
        rows = db.execute(f"SELECT * FROM [{table}]").fetchall()
    except Exception as e:
        print(f"  Error reading {db_path}:{table}: {e}")
        return 0, 0

    pick_rows = []
    outcome_rows = []
    for r in rows:
        d = dict(r)
        symbol = d.get("symbol", d.get("ticker", d.get("coin", "")))
        if not symbol:
            continue
        direction = d.get("direction", d.get("signal", d.get("side", "LONG")))
        if isinstance(direction, str):
            direction = direction.upper()
            if direction in ("BUY",):
                direction = "LONG"
            elif direction in ("SELL",):
                direction = "SHORT"

        entry = d.get("entry_price", d.get("entry", d.get("price")))
        tp = d.get("take_profit", d.get("tp_price", d.get("tp", d.get("target_price"))))
        sl = d.get("stop_loss", d.get("sl_price", d.get("sl", d.get("stop_price"))))
        confidence = d.get("confidence", d.get("score"))
        strategy = d.get("strategy", d.get("strategy_name", d.get("algorithm")))

        ts = d.get("timestamp", d.get("signal_timestamp", d.get("created_at",
             d.get("date", d.get("opened_at")))))

        status = d.get("status", d.get("outcome", "OPEN"))
        if isinstance(status, str):
            status = status.upper()
        exit_price = d.get("exit_price", d.get("close_price"))
        pnl = d.get("pnl_pct", d.get("net_pnl_pct", d.get("return_pct")))
        exit_reason = d.get("exit_reason", d.get("close_reason"))

        row_ac = d.get("asset_class") or d.get("assetClass")
        pick_row = _build_pick_row(
            symbol, direction, entry, tp, sl, confidence, strategy,
            source_system, f"{db_path}:{table}", status, exit_price,
            exit_reason, pnl, ts,
            row_asset_class=row_ac,
        )
        if pick_row is not None:
            pick_rows.append(pick_row)

        # If this has outcome data, also insert into at_signal_outcomes
        outcome = d.get("outcome", d.get("result"))
        if outcome or (status and status not in ("OPEN", "ACTIVE", "PENDING")):
            closed_at = d.get("closed_at", d.get("exit_timestamp", d.get("resolved_at")))
            out_row = _build_outcome_row(
                symbol, direction, entry, tp, sl, exit_price,
                outcome or status, pnl, source_system, strategy, ts, closed_at,
                row_asset_class=row_ac,
            )
            if out_row is not None:
                outcome_rows.append(out_row)

    db.close()
    picks = _flush_batch(cur, _PICK_SQL, pick_rows)
    outcomes = _flush_batch(cur, _OUTCOME_SQL, outcome_rows)
    return picks, outcomes


def main():
    try:
        from tools.db_env import get_stocks_creds
        _creds = get_stocks_creds()
    except Exception:
        import logging as _lg
        _lg.getLogger(__name__).warning("get_stocks_creds() failed — check DB_PASS_STOCKS env var")
        _creds = dict(host="mysql.50webs.com", user="ejaguiar1_stocks",
                      password="", database="ejaguiar1_stocks",
                      connect_timeout=15, autocommit=True)
    conn = pymysql.connect(**{**_creds, "autocommit": False})
    try:
        cur = conn.cursor()

        create_tables(cur)
        conn.commit()

        total_picks = 0
        total_outcomes = 0

        # ── 1. SQLite databases ──
        sqlite_sources = [
            ("data/live_picks.db", "pick_history", "live_picks_tracker"),
            ("data/live_picks.db", "live_picks", "live_picks_tracker"),
            ("KIMI_FEB172026/data/kimi_trading.db", "signals", "kimi_feb17"),
            ("KIMI_RISEOFTHECLAW/data/signal_tracker.db", "tracked_signals", "kimi_signal_tracker"),
            ("KIMI_RISEOFTHECLAW/data/kimi_trading.db", "picks", "kimi_riseoftheclaw"),  # DISABLED 2026-06-12
            ("signal_recorder/data/signal_log.db", "signal_log", "signal_recorder"),
            ("signal_recorder/data/signal_log.db", "signal_outcomes", "signal_recorder"),
            ("sandbox/data/opposite_day.db", "opposite_picks", "opposite_day"),
            ("coinglass_strategies/data/coinglass.db", "signals", "coinglass"),
            ("meta_strategy/data/meta_strategy.db", "permutation_signals", "meta_strategy"),
            ("battleground/data/bundle_babies.db", "bundle_trades", "bundle_babies"),
        ]

        for db_path, table, system in sqlite_sources:
            p, o = load_sqlite_table(cur, db_path, table, system)
            total_picks += p
            total_outcomes += o
            print(f"  [{system}/{table}] picks={p}, outcomes={o}")

        # ── 2. JSON pick files ──
        json_sources = [
            # (filepath, source_system, is_closed)
            ("alpha_engine/data/active_picks.json", "alpha_engine", False),
            ("alpha_engine/data/closed_picks.json", "alpha_engine", True),
            ("mercury2/data/active_picks.json", "mercury2", False),
            ("mercury2/data/closed_picks.json", "mercury2", True),
            ("battleground/data/active_picks.json", "battleground", False),
            ("battleground/data/closed_picks.json", "battleground", True),
            ("crypto_ml_edge/data/active_picks.json", "crypto_ml_edge", False),
            ("KIMI_RISEOFTHECLAW/data/active_picks.json", "kimi_riseoftheclaw", False),  # DISABLED 2026-06-12
            ("KIMI_RISEOFTHECLAW/data/closed_picks.json", "kimi_riseoftheclaw", True),   # DISABLED 2026-06-12
            ("coinglass_strategies/data/active_picks.json", "coinglass", False),
            ("rl_agent/data/active_picks.json", "rl_agent", False),
            ("genome/active_picks.json", "genome", False),
            ("crypto_signal_engine/data/active_picks.json", "crypto_signal_engine", False),
            ("crypto_signal_engine/data/closed_picks.json", "crypto_signal_engine", True),
            # Multi-asset (forex + equity + institutional) — active and closed
            ("multi_asset/data/active_picks.json", "multi_asset_copytrader", False),
            ("multi_asset/data/multi_asset_closed.json", "multi_asset_copytrader", True),
        ]

        # ML Battleground systems
        for sys_dir in glob.glob(str(REPO / "ml_battleground" / "system_*")):
            sys_name = Path(sys_dir).name
            for pick_type, closed in [("active_picks.json", False), ("closed_picks.json", True)]:
                fpath = f"ml_battleground/{sys_name}/data/{pick_type}"
                json_sources.append((fpath, f"ml_battleground_{sys_name}", closed))

        # ML Battleground ensemble
        json_sources.append(("ml_battleground/ensemble_data/active_picks.json", "ml_battleground_ensemble", False))
        json_sources.append(("ml_battleground/ensemble_data/closed_picks.json", "ml_battleground_ensemble", True))

        # Breakout arena
        for approach in ["approach_a_sr_breakout", "approach_b_ml_breakout", "approach_c_spike_reverse"]:
            for pick_type, closed in [("active_picks.json", False), ("closed_picks.json", True)]:
                fpath = f"breakout_arena/{approach}/data/{pick_type}"
                json_sources.append((fpath, f"breakout_{approach}", closed))

        for filepath, system, is_closed in json_sources:
            p_cnt, o_cnt = load_json_picks(cur, filepath, system, is_closed)
            if p_cnt or o_cnt:
                total_picks += p_cnt
                total_outcomes += o_cnt
                print(f"  [{system}] {'closed' if is_closed else 'active'}: {p_cnt} picks, {o_cnt} outcomes")

        # ── Summary ── (best-effort after commit; InnoDB COUNT(*) on 125k+ rows can hit read timeout)
        # 2026-12-01: this block ran on a connection that had just spent ~100 s
        # inserting 139k rows. MySQL had dropped it, so the first COUNT(*) raised
        # (2013, 'Lost connection to MySQL server during query (timed out)') and the
        # whole report was downgraded to a ::warning. Ping first (reconnect), and if
        # COUNT(*) still fails fall back to the information_schema estimate and SAY
        # that the number is approximate rather than reporting nothing.
        lp_total = so_total = None
        by_system = []
        by_status = []
        lp_total_is_estimate = False
        so_total_is_estimate = False
        try:
            conn.ping(reconnect=True)
        except Exception as _ping_exc:
            print(f"::warning::summary reconnect failed ({_ping_exc}); continuing")
        try:
            cur.execute("SELECT COUNT(*) FROM at_local_picks")
            lp_total = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM at_signal_outcomes")
            so_total = cur.fetchone()[0]

            cur.execute("SELECT source_system, COUNT(*) FROM at_local_picks GROUP BY source_system ORDER BY 2 DESC")
            by_system = cur.fetchall()

            cur.execute("SELECT status, COUNT(*) FROM at_local_picks GROUP BY status ORDER BY 2 DESC")
            by_status = cur.fetchall()
        except Exception as exc:
            print(f"::warning::Post-commit backfill summary query unavailable ({exc}); "
                  "falling back to the information_schema estimate")
            try:
                conn.ping(reconnect=True)
                cur.execute(
                    "SELECT TABLE_NAME, TABLE_ROWS FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME IN ('at_local_picks', 'at_signal_outcomes')"
                )
                for name, rows in cur.fetchall() or []:
                    if name == "at_local_picks" and lp_total is None:
                        lp_total, lp_total_is_estimate = int(rows or 0), True
                    elif name == "at_signal_outcomes" and so_total is None:
                        so_total, so_total_is_estimate = int(rows or 0), True
            except Exception as exc2:
                print(f"::warning::summary estimate also unavailable ({exc2})")

        print(f"\n=== BACKFILL COMPLETE ===")
        print(f"New picks inserted: {total_picks}")
        print(f"New outcomes inserted: {total_outcomes}")
        if lp_total is not None:
            print(f"Total at_local_picks: {'~' if lp_total_is_estimate else ''}{lp_total}"
                  + (" (information_schema estimate)" if lp_total_is_estimate else ""))
        if so_total is not None:
            print(f"Total at_signal_outcomes: {'~' if so_total_is_estimate else ''}{so_total}"
                  + (" (information_schema estimate)" if so_total_is_estimate else ""))
        if by_system:
            print(f"\nBy source system:")
            for sys_name, cnt in by_system:
                print(f"  {sys_name:<40} {cnt:>6}")
        if by_status:
            print(f"\nBy status:")
            for st, cnt in by_status:
                print(f"  {st:<20} {cnt:>6}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
