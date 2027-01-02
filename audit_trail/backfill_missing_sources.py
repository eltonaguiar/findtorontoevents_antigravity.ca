#!/usr/bin/env python3
"""
Backfill 5 missing sources into at_local_picks:
  1. Claude Gainer ML (claude_live_picks.json) — 32 picks
  2. Super Signals (cross_aggregation/data/super_signals.json) — 31 signals
  3. Regime Terminal (regime_terminal/data/active_signals.json) — 6 signals
  4. Genome DNA (genome/active_picks.json) — 3 picks
  5. Predictions Engine (predictions/data/active_predictions.json) — 300+ predictions

Run:  py -m audit_trail.backfill_missing_sources
"""

import functools
import json
import os
import re
import sys
import time
from pathlib import Path

try:
    import pymysql
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pymysql"],
                          stdout=subprocess.DEVNULL)
    import pymysql

REPO = Path(__file__).resolve().parent.parent

INSERT_SQL = """
    INSERT IGNORE INTO at_local_picks
    (symbol, direction, entry_price, take_profit, stop_loss, confidence,
     strategy, source_system, source_file, asset_class, status,
     exit_price, exit_reason, pnl_pct, signal_timestamp, created_at)
    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
"""


def safe_float(v):
    if v is None:
        return None
    try:
        f = float(v)
        return None if f != f else f
    except (ValueError, TypeError):
        return None


def derive_asset_class(symbol):
    s = symbol.upper().replace("-", "").replace("/", "")
    forex = {"EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF", "USD", "SEK", "NOK"}
    equity = {"SPY", "QQQ", "IWM", "TLT", "GLD", "SLV", "SOFI", "RIVN", "OPEN",
              "NFLX", "MA", "AAPL", "MSFT", "TSLA", "NVDA", "AMZN", "META", "GOOG"}
    for e in equity:
        if s.startswith(e) or s == e:
            return "EQUITY"
    for b in forex:
        if s.startswith(b) and len(s) >= 6 and not s.endswith("USDT"):
            partner = s[len(b):len(b)+3]
            if partner in forex:
                return "FOREX"
    if s.endswith("USDT") or s.endswith("USD") or s.endswith("BTC"):
        return "CRYPTO"
    return "CRYPTO"


def backfill_claude_gainer(cur):
    """Claude Gainer ML — claude_live_picks.json"""
    fpath = REPO / "claude_gainer_ml" / "tracker" / "claude_live_picks.json"
    if not fpath.exists():
        print(f"  SKIP: {fpath} not found")
        return 0

    data = json.loads(fpath.read_text(encoding="utf-8"))
    picks = data.get("picks", [])
    count = 0

    for p in picks:
        symbol = p.get("symbol", "")
        if not symbol:
            continue
        direction = "LONG"  # all gainer picks are LONG
        status = p.get("status", "OPEN")
        exit_reason = p.get("exit_reason")
        pnl = safe_float(p.get("pnl_pct"))

        # Map confidence text to numeric
        conf_map = {"VERY HIGH": 0.9, "HIGH": 0.8, "MEDIUM": 0.6, "LOW": 0.4}
        conf = conf_map.get(p.get("confidence", ""), safe_float(p.get("pump_probability")))

        ts = p.get("entry_time", data.get("updated_at"))
        params = (
            symbol, direction,
            safe_float(p.get("entry_price")),
            safe_float(p.get("tp1_price")),
            safe_float(p.get("sl_price")),
            conf,
            f"claude_gainer_{p.get('coin_id', symbol).lower()}",
            "claude_gainer_ml",
            "claude_gainer_ml/tracker/claude_live_picks.json",
            derive_asset_class(symbol),
            status,
            safe_float(p.get("exit_price")),
            exit_reason,
            pnl,
            ts, ts,
        )
        try:
            cur.execute(INSERT_SQL, params)
            if cur.rowcount == 1:
                count += 1
        except Exception as e:
            print(f"    ERR {symbol}: {e}")
    return count


def backfill_super_signals(cur):
    """Super Signals — cross_aggregation/data/super_signals.json"""
    fpath = REPO / "cross_aggregation" / "data" / "super_signals.json"
    if not fpath.exists():
        print(f"  SKIP: {fpath} not found")
        return 0

    data = json.loads(fpath.read_text(encoding="utf-8"))
    signals = data.get("super_signals", [])
    ts = data.get("generated_at")
    count = 0

    for s in signals:
        symbol = s.get("symbol", "")
        if not symbol:
            continue
        agreeing = s.get("agreeing_systems", [])
        strategy = f"super_signal_{s.get('signal_tier', 'STANDARD').lower()}"

        params = (
            symbol, s.get("direction", "LONG"),
            safe_float(s.get("entry_price")),
            safe_float(s.get("take_profit")),
            safe_float(s.get("stop_loss")),
            safe_float(s.get("confidence")),
            strategy,
            "super_signals",
            "cross_aggregation/data/super_signals.json",
            derive_asset_class(symbol),
            "ACTIVE",
            None, None, None,
            ts, ts,
        )
        try:
            cur.execute(INSERT_SQL, params)
            if cur.rowcount == 1:
                count += 1
        except Exception as e:
            print(f"    ERR {symbol}: {e}")
    return count


def backfill_regime_terminal(cur):
    """Regime Terminal — regime_terminal/data/active_signals.json"""
    fpath = REPO / "regime_terminal" / "data" / "active_signals.json"
    if not fpath.exists():
        print(f"  SKIP: {fpath} not found")
        return 0

    data = json.loads(fpath.read_text(encoding="utf-8"))
    signals = data.get("signals", [])
    ts = data.get("generated_at")
    count = 0

    for s in signals:
        ticker = s.get("ticker", "")
        if not ticker:
            continue
        direction = s.get("signal", "LONG").upper()
        if direction == "SHORT":
            direction = "SHORT"
        else:
            direction = "LONG"

        strategy = f"regime_{s.get('regime', 'unknown').lower().replace(' ', '_')}"

        params = (
            ticker, direction,
            safe_float(s.get("price")),
            None, None,  # no TP/SL for regime signals
            safe_float(s.get("confidence")),
            strategy,
            "regime_terminal",
            "regime_terminal/data/active_signals.json",
            derive_asset_class(ticker),
            "ACTIVE",
            None, None, None,
            ts, ts,
        )
        try:
            cur.execute(INSERT_SQL, params)
            if cur.rowcount == 1:
                count += 1
        except Exception as e:
            print(f"    ERR {ticker}: {e}")
    return count


def backfill_genome(cur):
    """Genome DNA — genome/active_picks.json"""
    fpath = REPO / "genome" / "active_picks.json"
    if not fpath.exists():
        print(f"  SKIP: {fpath} not found")
        return 0

    data = json.loads(fpath.read_text(encoding="utf-8"))
    picks = data.get("picks", [])
    ts = data.get("metadata", {}).get("generated_at")
    count = 0

    for p in picks:
        symbol = p.get("symbol", "")
        if not symbol:
            continue

        dna = p.get("strategy_dna", {})
        if isinstance(dna, str):
            strategy = dna or "genome_unknown"
        elif isinstance(dna, dict):
            strategy = dna.get("strategy_id", "genome_unknown")
        else:
            strategy = "genome_unknown"

        params = (
            symbol, p.get("direction", "LONG"),
            safe_float(p.get("entry_price")),
            safe_float(p.get("take_profit")),
            safe_float(p.get("stop_loss")),
            safe_float(p.get("confidence")),
            strategy,
            "genome_dna",
            "genome/active_picks.json",
            derive_asset_class(symbol),
            p.get("status", "OPEN").upper(),
            None, None, None,
            ts, ts,
        )
        try:
            cur.execute(INSERT_SQL, params)
            if cur.rowcount == 1:
                count += 1
        except Exception as e:
            print(f"    ERR {symbol}: {e}")
    return count


def backfill_predictions(cur):
    """Predictions Engine — predictions/data/active_predictions.json"""
    fpath = REPO / "predictions" / "data" / "active_predictions.json"
    if not fpath.exists():
        print(f"  SKIP: {fpath} not found")
        return 0

    data = json.loads(fpath.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        data = data.get("predictions", [])
    count = 0

    for p in data:
        symbol = p.get("symbol", "")
        if not symbol:
            continue

        conf = safe_float(p.get("sentiment_score"))
        strategy = f"predictions_{p.get('analyst_category', 'community')}"
        ts = p.get("scraped_at")
        status = p.get("status", "ACTIVE").upper()

        params = (
            symbol, p.get("direction", "LONG"),
            safe_float(p.get("entry_price")),
            safe_float(p.get("take_profit")),
            safe_float(p.get("stop_loss")),
            conf,
            strategy,
            "predictions_engine",
            "predictions/data/active_predictions.json",
            derive_asset_class(symbol),
            status,
            safe_float(p.get("resolution_price")),
            p.get("resolved_at"),
            safe_float(p.get("outcome_pnl_pct")),
            ts, ts,
        )
        try:
            cur.execute(INSERT_SQL, params)
            if cur.rowcount == 1:
                count += 1
        except Exception as e:
            print(f"    ERR {symbol}: {e}")
    return count


# A lost connection to the shared MySQL host is the canonical transient: the job
# runs every two hours, so one 30-second read timeout used to red the whole run
# and then wait two hours for the next attempt (run #2372, 2026-12-08:
# pymysql.err.OperationalError (2013, 'Lost connection to MySQL server during
# query (timed out)')). The backfill only INSERT IGNOREs missing rows, so
# re-running the session is safe.
TRANSIENT_DB_ERRORS = frozenset({2006, 2013})   # server gone away / lost connection
DB_RETRY_ATTEMPTS = 3


def _db_error_code(exc):
    """The MySQL error number carried by a driver exception, or None."""
    args = getattr(exc, "args", ()) or ()
    return args[0] if args and isinstance(args[0], int) else None


def _is_transient_db_error(exc):
    return _db_error_code(exc) in TRANSIENT_DB_ERRORS


def _db_failure_annotation(exc, host):
    """One ::error:: line naming the host and a credential-free cause.

    A digest that only shows a bare exit 1 forces every reviewer to open the
    full log to find out why (#2795 triage: the cause was the DNS outage,
    #2816). The exception is still raised afterwards, so the run fails exactly
    as it did before.
    """
    code = _db_error_code(exc)
    args = getattr(exc, "args", ()) or ()
    cause = str(args[1]) if len(args) > 1 and args[1] else str(exc)
    # pymysql can quote the account in a connect error: keep host and reason only.
    cause = re.sub(r"\(using password: [A-Z]+\)", "", cause)
    cause = re.sub(r"for user '[^']*'(@'[^']*')?", "for user ***", cause)
    cause = " ".join(cause.split())[:200]
    detail = f"{type(exc).__name__} {code}" if code is not None else type(exc).__name__
    return f"::error::DB connect failed host={host} {detail}: {cause}"


def _with_transient_retry(fn, attempts=DB_RETRY_ATTEMPTS, sleeper=None):
    """Run `fn()`, retrying only on a transient connection loss.

    A non-transient error (auth, unknown column, syntax) is raised on the first
    attempt: retrying those turns a clear failure into a slow one.
    """
    sleeper = sleeper or time.sleep
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:                      # noqa: BLE001
            if not _is_transient_db_error(exc) or attempt == attempts:
                raise
            wait = 5 * attempt
            print("  transient MySQL %s on attempt %d/%d (%s) - retrying in %ds"
                  % (_db_error_code(exc), attempt, attempts, exc, wait))
            sleeper(wait)


def main():
    # Resolve credentials via tools.db_env so the 2026-05-13 rotation
    # (DB_PASS_STOCKS) is picked up. Previous hardcoded password="stocks123"
    # broke after the secret rotation and caused
    # "Packet sequence number wrong - got 4 expected 2" on the auth handshake.
    # See docs/DB_ROTATION_RUNBOOK_2026-05-13.md.
    try:
        from tools.db_env import get_stocks_creds
        creds = get_stocks_creds()
    except Exception as _e:
        import logging as _lg2
        _lg2.getLogger(__name__).warning(
            "get_stocks_creds() failed (%s) — set DB_PASS_STOCKS env var; proceeding without password", _e)
        creds = dict(
            host="mysql.50webs.com", user="ejaguiar1_stocks",
            password="", database="ejaguiar1_stocks",
        )
    creds.setdefault("connect_timeout", 30)
    # 30s was tight for a backfill query against a remote shared host; 60s keeps
    # a hung query from blocking forever while not tripping on a slow minute.
    # Override with BACKFILL_READ_TIMEOUT when the server needs longer.
    try:
        read_timeout = int(os.environ.get("BACKFILL_READ_TIMEOUT") or 60)
    except ValueError:
        print(f"  BACKFILL_READ_TIMEOUT={os.environ.get('BACKFILL_READ_TIMEOUT')!r} is not a number - using 60")
        read_timeout = 60
    creds.setdefault("read_timeout", read_timeout)
    creds.setdefault("write_timeout", 60)
    creds.setdefault("autocommit", True)

    total = 0
    for name, fn in SOURCES:
        # One connection per source: a lost connection retries just this source,
        # not all five from the start (which is what made a slow query red the
        # whole run, #backfill). INSERT IGNORE keeps a retry safe.
        # partial, not a closure: a late-bound lambda would run the last source
        # five times if this ever became deferred (a retry queue, a pool)
        call = functools.partial(_run_source, creds, name, fn)
        try:
            total += _with_transient_retry(call, attempts=DB_RETRY_ATTEMPTS + 2)
        except Exception as exc:  # noqa: BLE001 - annotate, then fail exactly as before
            if isinstance(exc, (pymysql.MySQLError, OSError)):
                print(_db_failure_annotation(exc, creds.get("host", "unknown")))
            raise

    _print_inventory(creds, total)


SOURCES = [
    ("Claude Gainer ML", backfill_claude_gainer),
    ("Super Signals", backfill_super_signals),
    ("Regime Terminal", backfill_regime_terminal),
    ("Genome DNA", backfill_genome),
    ("Predictions Engine", backfill_predictions),
]


def _run_source(creds, name, fn):
    conn = pymysql.connect(**creds)
    try:
        cur = conn.cursor()
        print(f"\n--- {name} ---")
        n = fn(cur)
        print(f"  Inserted: {n}")
        return n
    finally:
        conn.close()


def _print_inventory(creds, total):
    """Print the per-system row counts.

    2026-12-22: this is a REPORT, not part of the backfill. Run 50955805581
    inserted all 28 rows (Claude Gainer ML 2, Super Signals 18, Regime
    Terminal 8, the other two 0) and then reded the whole run because the
    final `GROUP BY source_system` scan over at_local_picks exceeded the 60s
    read_timeout on the shared host (02:39:13 start, 02:40:18 "Lost
    connection to MySQL server during query (timed out)", 118s total). With
    autocommit=True the rows were already durable, so the red build was pure
    noise that hid the real result. Any failure here is a warning.
    """
    try:
        conn = pymysql.connect(**creds)
    except Exception as _e:  # noqa: BLE001 - a report must not fail the run
        print(f"\n=== COMPLETE INVENTORY ({total} new rows) ===")
        print(f"  (inventory unavailable - could not connect: {_e})")
        return
    try:
        cur = conn.cursor()
        try:
            cur.execute(
                "SELECT source_system, COUNT(*) FROM at_local_picks "
                "GROUP BY source_system ORDER BY 2 DESC"
            )
            rows = cur.fetchall()
        except Exception as _e:  # noqa: BLE001 - a slow group-by is not a backfill failure
            print(f"\n=== COMPLETE INVENTORY ({total} new rows) ===")
            print(f"  (inventory query did not finish: {type(_e).__name__}: {_e})")
            print("  the inserted rows above are committed; only this summary is missing")
            return
        print(f"\n=== COMPLETE INVENTORY ({total} new rows) ===")
        grand = 0
        for sys, cnt in rows:
            print(f"  {sys:<40} {cnt:>5}")
            grand += cnt
        print(f"  {'TOTAL':<40} {grand:>5}")
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    main()
