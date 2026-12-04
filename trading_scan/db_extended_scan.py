#!/usr/bin/env python3
"""db_extended_scan.py - read-only inventory + memecoin deep scan + cross-DB check.

READ-ONLY GUARANTEE
-------------------
Only SELECT / SHOW / DESCRIBE / EXPLAIN statements are issued. No INSERT,
UPDATE, DELETE or DDL, no exchange access, no orders.

Credentials come from ``trading_scan/db_passes_loader.py`` (env override
``DB_PASSWORDS_FILE``). Passwords are never printed, logged or written:
errors are reduced to a class name, and the ``--leak-check`` subcommand
asserts that no report file contains a literal credential value.

Usage
-----
    python3 trading_scan/db_extended_scan.py --selftest
    python3 trading_scan/db_extended_scan.py --connectivity
    python3 trading_scan/db_extended_scan.py --inventory
    python3 trading_scan/db_extended_scan.py --memecoin
    python3 trading_scan/db_extended_scan.py --cross-db
    python3 trading_scan/db_extended_scan.py --leak-check FILE [FILE ...]

All network commands accept ``--json PATH`` to also write machine-readable
results (never containing credentials).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from trading_scan.db_passes_loader import (  # noqa: E402
    DATABASES,
    DEFAULT_PATH,
    load_creds,
)

GATE_N = 30
Z_95 = 1.96
CONNECT_TIMEOUT = 10
READ_TIMEOUT = 30
MAX_TRIES = 2

# The three trading DBs get the outcome scan; the rest only a one-line purpose.
TRADING_DBS = ("ejaguiar1_stocks", "ejaguiar1_backtests", "ejaguiar1_memecoin")

PURPOSE: Dict[str, str] = {
    "ejaguiar1_backtests": "backtest runs/trades (summary tables used for cross-DB checks)",
    "ejaguiar1_backups": "pre-change database snapshots (backup bookkeeping only)",
    "ejaguiar1_deals": "deals/coupons content for the deals site",
    "ejaguiar1_events": "Toronto events listings for findtorontoevents",
    "ejaguiar1_favcreators": "FavCreators app data (favourites/creator listings)",
    "ejaguiar1_memecoin": "memecoin picks/outcomes (deep-scanned here)",
    "ejaguiar1_news": "news feed articles",
    "ejaguiar1_sportsbet": "sports betting picks/odds",
    "ejaguiar1_stocks": "main trading picks/outcomes (prior scan)",
    "ejaguiar1_tvmoviestrailers": "TV/movie trailer metadata for movieshows",
}

# Outcome tables to try, in priority order, per DB. Only those that exist are used.
OUTCOME_CANDIDATES: Sequence[Tuple[str, str, str, str, str, Optional[str]]] = (
    # (table, strategy_col, symbol_col, pnl_col, ts_col, asset_class_col)
    ("at_pick_outcomes", "strategy", "symbol", "pnl_pct", "resolved_at", "asset_class"),
    ("at_signal_outcomes", "strategy", "symbol", "pnl_pct", "closed_at", "asset_class"),
    ("trading_picks", "strategy", "symbol", "pnl_pct", "closed_at", "category"),
    ("bt_backtest_runs", "strategy", "symbol", "total_return", "imported_at", "asset_class"),
)

DATE_COLS = ("created_at", "resolved_at", "closed_at", "opened_at", "imported_at",
             "entry_time", "exit_time", "timestamp")


# --------------------------------------------------------------------------- #
# Statistics (same definitions as trading_scan/db_consistency_scan.py)
# --------------------------------------------------------------------------- #
def wilson_lower(wins: int, n: int, z: float = Z_95) -> Optional[float]:
    if n <= 0:
        return None
    p = wins / n
    denom = 1.0 + z * z / n
    centre = p + z * z / (2.0 * n)
    margin = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)
    return max(0.0, (centre - margin) / denom)


def profit_factor(pnls: Sequence[float]) -> Optional[float]:
    gp = sum(p for p in pnls if p > 0)
    gl = -sum(p for p in pnls if p < 0)
    if gl <= 0:
        return None
    return gp / gl


def thirds_means(pnls: Sequence[float]) -> List[float]:
    n = len(pnls)
    if n == 0:
        return []
    bounds = [round(i * n / 3.0) for i in range(4)]
    out = []
    for i in range(3):
        chunk = pnls[bounds[i]:bounds[i + 1]]
        out.append(statistics.fmean(chunk) if chunk else 0.0)
    return out


def pair_metrics(pnls: Sequence[float]) -> Dict[str, Any]:
    n = len(pnls)
    wins = sum(1 for p in pnls if p > 0)
    pf = profit_factor(pnls)
    wlo = wilson_lower(wins, n)
    thirds = thirds_means(pnls)
    tp = sum(1 for m in thirds if m > 0)
    distinct = len({round(p, 6) for p in pnls})
    return {
        "n": n,
        "wr": wins / n if n else None,
        "pf": pf,
        "avg": statistics.fmean(pnls) if n else None,
        "wilson_lo": wlo,
        "thirds_pos": tp,
        "distinct_pnl": distinct,
        "template": distinct <= 2,
    }


def score(m: Dict[str, Any]) -> float:
    pf = m["pf"]
    pfc = 3.0 if pf is None and (m["avg"] or 0) > 0 else min(pf or 0.0, 3.0)
    return 0.45 * (m["thirds_pos"] / 3.0) + 0.35 * (m["wilson_lo"] or 0.0) + 0.20 * (pfc / 3.0)


# --------------------------------------------------------------------------- #
# DB access - read-only, max 2 tries, redacted errors
# --------------------------------------------------------------------------- #
def err_class(exc: BaseException) -> str:
    code = getattr(exc, "args", [None])[0]
    if code in (1045, 1044):
        return "ACCESS_DENIED"
    if code in (2003, 2002, 2005, 2013):
        return "NET_UNREACHABLE"
    return f"MYSQL_ERR_{code}" if code is not None else type(exc).__name__


_CONNECT_CACHE: Dict[str, Any] = {}


def connect(db: str, creds: Dict[str, Dict[str, Any]]):
    """Return (connection, None) or (None, status) with at most MAX_TRIES attempts."""
    if db in _CONNECT_CACHE:
        return _CONNECT_CACHE[db]
    import pymysql
    c = creds[db]
    last = "UNRESOLVED"
    if not c.get("password"):
        last = "UNRESOLVED (no unambiguous credential)"
        _CONNECT_CACHE[db] = (None, last)
        return _CONNECT_CACHE[db]
    for _ in range(MAX_TRIES):
        conn = None
        try:
            conn = pymysql.connect(
                host=c["host"], user=c["user"], password=c["password"],
                database=db, port=int(c.get("port") or 3306),
                connect_timeout=CONNECT_TIMEOUT, read_timeout=READ_TIMEOUT,
                charset="utf8mb4",
            )
            _CONNECT_CACHE[db] = (conn, "OK")
            return _CONNECT_CACHE[db]
        except Exception as exc:  # noqa: BLE001 - reduced to a class name
            last = err_class(exc)
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    _CONNECT_CACHE[db] = (None, last)
    return _CONNECT_CACHE[db]


def query(conn, sql: str) -> Tuple[List[str], List[tuple]]:
    with conn.cursor() as cur:
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return cols, cur.fetchall()


def show_tables(conn) -> List[str]:
    try:
        _, rows = query(conn, "SHOW TABLES")
        return [r[0] for r in rows]
    except Exception:  # noqa: BLE001
        return []


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def cmd_connectivity(creds, json_path: Optional[str]) -> int:
    statuses: Dict[str, Dict[str, Any]] = {}
    for db in DATABASES:
        conn, status = connect(db, creds)
        tables = len(show_tables(conn)) if conn is not None else None
        statuses[db] = {"status": status, "tables": tables}
        extra = f" tables={tables}" if tables is not None else ""
        print(f"{db}: {status}{extra}")
    if json_path:
        with open(json_path, "w") as fh:
            json.dump(statuses, fh, indent=1)
    return 0


def _largest_tables(conn, n: int = 10) -> List[Tuple[str, Optional[int]]]:
    try:
        cols, rows = query(
            conn,
            "SELECT table_name, table_rows FROM information_schema.tables "
            f"WHERE table_schema = DATABASE() ORDER BY table_rows DESC LIMIT {n}")
        return [(r[0], int(r[1]) if r[1] is not None else None) for r in rows]
    except Exception:  # noqa: BLE001
        return []


def _date_range(conn, table: str) -> Optional[str]:
    try:
        _, rows = query(conn, f"DESCRIBE `{table}`")
    except Exception:  # noqa: BLE001
        return None
    cols = {r[0] for r in rows}
    for c in DATE_COLS:
        if c in cols:
            try:
                _, r = query(conn, f"SELECT MIN(`{c}`), MAX(`{c}`), COUNT(`{c}`) "
                                   f"FROM `{table}`")
                lo, hi, cnt = r[0]
                if lo is not None:
                    return f"{c} {lo} .. {hi} ({cnt} rows with a value)"
            except Exception:  # noqa: BLE001
                continue
    return None


def cmd_inventory(creds, json_path: Optional[str]) -> int:
    payload: Dict[str, Any] = {}
    for db in DATABASES:
        conn, status = connect(db, creds)
        if conn is None:
            print(f"{db}: {status}")
            payload[db] = {"status": status}
            continue
        tables = show_tables(conn)
        largest = _largest_tables(conn)
        payload[db] = {"status": "OK", "tables": len(tables),
                       "largest": largest, "purpose": PURPOSE.get(db)}
        print(f"{db}: OK tables={len(tables)} purpose={PURPOSE.get(db)}")
        for name, rows in largest:
            print(f"  {name}: ~{rows} rows")
        if db in TRADING_DBS:
            for t, *_ in [c[:1] + c[1:] for c in OUTCOME_CANDIDATES]:
                if t in tables:
                    rng = _date_range(conn, t)
                    print(f"  date range {t}: {rng or 'no recognizable date column'}")
    if json_path:
        with open(json_path, "w") as fh:
            json.dump(payload, fh, indent=1, default=str)
    return 0


def run_sql(db: str, creds: Dict[str, Dict[str, Any]], sql: str, tries: int = 3):
    """Read-only query with reconnect-on-drop (the host closes idle connections).

    Reconnecting is safe: only SELECT statements ever reach this function.
    """
    last: Optional[BaseException] = None
    for _ in range(tries):
        conn, status = connect(db, creds)
        if conn is None:
            raise RuntimeError(f"cannot connect: {status}")
        try:
            return query(conn, sql)
        except Exception as exc:  # noqa: BLE001 - connection may have dropped
            last = exc
            _CONNECT_CACHE.pop(db, None)   # force a fresh connection next try
    raise last if last else RuntimeError("query failed")


def _load_pairs(conn, table: str, strat: Optional[str], sym: str, pnl: str, ts: str,
                cls: Optional[str], db: Optional[str] = None,
                creds: Optional[Dict[str, Dict[str, Any]]] = None
                ) -> Dict[Tuple[str, str], List[Tuple[Any, float]]]:
    if strat in (None, ""):
        strat = None
    value_cols = [sym, pnl, ts] + ([cls] if cls else [])
    label_sel = f"`{strat}`" if strat else "CAST('table' AS CHAR)"
    sql = (f"SELECT {label_sel}, {', '.join(f'`{c}`' for c in value_cols)} FROM `{table}` "
           f"WHERE `{pnl}` IS NOT NULL AND `{ts}` IS NOT NULL "
           + (f"AND `{strat}` IS NOT NULL " if strat else "")
           + f"AND `{sym}` IS NOT NULL")
    if db is not None and creds is not None:
        _, rows = run_sql(db, creds, sql)
    else:
        _, rows = query(conn, sql)
    out: Dict[Tuple[str, str], List[Tuple[Any, float]]] = {}
    for r in rows:
        try:
            p = float(r[2])
        except (TypeError, ValueError):
            continue
        if not math.isfinite(p):
            continue
        out.setdefault((str(r[0]), str(r[1])), []).append((r[3], p))
    return out


# Column roles used to auto-discover outcome tables in a DB.
_SYM_COLS = ("pair", "symbol", "asset")
_PNL_COLS = ("pnl_pct", "pnl_percent", "pnl_after_slip", "outcome_pnl")
_TS_COLS = ("resolved_at", "closed_at", "exit_time", "created_at", "updated_at", "computed_at")
_LABEL_COLS = ("strategy_name", "strategy", "algo_name", "pattern_name", "hybrid_signal",
               "generic_signal", "spike_signal", "custom_signal", "pillar",
               "strat_name", "signal_type", "verdict", "tier", "ai_model", "grade")


def _pick_ts(conn, table: str, candidates: Iterable[str], db: Optional[str] = None,
             creds: Optional[Dict[str, Dict[str, Any]]] = None) -> Optional[str]:
    """First timestamp column that actually holds values (never trusts schema alone)."""
    for c in candidates:
        try:
            sql = f"SELECT COUNT(`{c}`) FROM `{table}`"
            _, r = (run_sql(db, creds, sql) if db and creds else query(conn, sql))
            if r and r[0][0] and int(r[0][0]) > 0:
                return c
        except Exception:  # noqa: BLE001
            continue
    return None


def _discover_outcome_tables(conn, db: Optional[str] = None,
                             creds: Optional[Dict[str, Dict[str, Any]]] = None
                             ) -> List[Dict[str, str]]:
    """Find tables with a symbol, a PnL, a populated timestamp and a strategy label."""
    _, rows = query(
        conn,
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = DATABASE() ORDER BY table_name, ordinal_position")
    cols: Dict[str, List[str]] = {}
    for t, c in rows:
        cols.setdefault(t, []).append(c)
    found: List[Dict[str, str]] = []
    for t, cs in sorted(cols.items()):
        s = set(cs)
        sym = next((c for c in _SYM_COLS if c in s), None)
        pnl = next((c for c in _PNL_COLS if c in s), None)
        ts_cands = [c for c in _TS_COLS if c in s]
        ts = _pick_ts(conn, t, ts_cands, db, creds) if ts_cands else None
        label = next((c for c in _LABEL_COLS if c in s), None)
        if sym and pnl and ts:
            found.append({"table": t, "symbol": sym, "pnl": pnl, "ts": ts,
                          "label": label or t})
    return found


def cmd_memecoin(creds, json_path: Optional[str]) -> int:
    db = "ejaguiar1_memecoin"
    conn, status = connect(db, creds)
    if conn is None:
        print(f"{db}: {status}")
        return 1
    tables = show_tables(conn)
    print(f"{db}: OK tables={len(tables)}")
    all_pairs: Dict[Tuple[str, str], List[Tuple[Any, float]]] = {}
    used: List[str] = []
    skipped: List[str] = []
    for spec in _discover_outcome_tables(conn, db, creds):
        table = spec["table"]
        try:
            pairs = _load_pairs(conn, table, spec["label"], spec["symbol"],
                                spec["pnl"], spec["ts"], None, db, creds)
        except Exception as exc:  # noqa: BLE001
            skipped.append(table)
            print(f"  {table}: skipped ({err_class(exc)})")
            continue
        n_rows = sum(len(v) for v in pairs.values())
        if n_rows:
            used.append(table)
            print(f"  {table}: {n_rows} rows, {len(pairs)} keys (label={spec['label']})")
        for k, v in pairs.items():
            all_pairs.setdefault(k, []).extend(v)
    # Row counts stay exact; metrics are only claimed at n >= GATE_N.
    metrics: List[Dict[str, Any]] = []
    for (s, y), rows in all_pairs.items():
        rows.sort(key=lambda t: t[0])
        m = pair_metrics([p for _, p in rows])
        m.update(strategy=s, symbol=y, score=score_metrics(m))
        metrics.append(m)
    n_rows_total = sum(m["n"] for m in metrics)
    if skipped:
        print(f"== WARNING: {len(skipped)} outcome table(s) skipped: {', '.join(skipped[:10])} ==")
    top_by_n = sorted(metrics, key=lambda m: -m["n"])[:10]
    eligible = [m for m in metrics if m["n"] >= GATE_N]
    consistent = [m for m in eligible if not m["template"]]
    ranked = sorted(consistent, key=lambda m: (-m["score"], -m["n"]))
    bottom = sorted(consistent, key=lambda m: (m["score"], -m["n"]))
    print(f"== outcome rows: {n_rows_total} across {len(metrics)} (strategy, symbol) keys ==")
    print("== largest keys by n (metrics shown only at n>=30) ==")
    print("| strategy | symbol | n | gate |")
    print("|---|---|---|---|")
    for m in top_by_n:
        print(f"| {m['strategy']} | {m['symbol']} | {m['n']} | "
              f"{'MEASURED' if m['n'] >= GATE_N else 'INSUFFICIENT_N'} |")
    print(f"== pairs n>={GATE_N}: {len(eligible)} (template excluded: {len(eligible) - len(consistent)}) ==")
    print("| # | strategy | symbol | n | WR | PF | avg | wilson_lo | thirds+ | distinct_pnl |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for i, m in enumerate(ranked[:20], 1):
        print(_row(i, m))
    print("== bottom 20 ==")
    for i, m in enumerate(bottom[:20], 1):
        print(_row(i, m))
    if json_path:
        with open(json_path, "w") as fh:
            json.dump({"tables_used": used, "outcome_rows": n_rows_total,
                       "keys": len(metrics), "top": ranked[:20], "bottom": bottom[:20],
                       "n_pairs": len(eligible)}, fh, indent=1)
    return 0


def score_metrics(m: Dict[str, Any]) -> float:
    return score(m)


def _row(i: int, m: Dict[str, Any]) -> str:
    f = lambda v, nd=3: "UNMEASURED" if v is None else f"{v:.{nd}f}"  # noqa: E731
    return (f"| {i} | {m['strategy']} | {m['symbol']} | {m['n']} | {f(m['wr'])} | "
            f"{f(m['pf'])} | {f(m['avg'])} | {f(m['wilson_lo'])} | {m['thirds_pos']}/3 | "
            f"{m['distinct_pnl']} |")


def _load_db_pairs(conn, db: str,
                   creds: Dict[str, Dict[str, Any]]) -> Dict[Tuple[str, str], List[Tuple[Any, float]]]:
    """All outcome rows of a DB via auto-discovery (same path as --memecoin)."""
    pairs: Dict[Tuple[str, str], List[Tuple[Any, float]]] = {}
    skipped = 0
    for spec in _discover_outcome_tables(conn, db, creds):
        try:
            got = _load_pairs(conn, spec["table"], spec["label"], spec["symbol"],
                              spec["pnl"], spec["ts"], None, db, creds)
        except Exception:  # noqa: BLE001
            skipped += 1
            continue
        if skipped:
            print(f"  {db}: {skipped} outcome table(s) skipped")
            skipped = 0
        for k, v in got.items():
            pairs.setdefault(k, []).extend(v)
    return pairs


def cmd_cross_db(creds, json_path: Optional[str]) -> int:
    per_db: Dict[str, Dict[Tuple[str, str], Dict[str, Any]]] = {}
    for db in TRADING_DBS:
        conn, status = connect(db, creds)
        if conn is None:
            print(f"{db}: {status}")
            continue
        pairs = _load_db_pairs(conn, db, creds)
        per_db[db] = {k: pair_metrics([p for _, p in sorted(v, key=lambda t: str(t[0]))])
                      for k, v in pairs.items()}
        print(f"{db}: {len(per_db[db])} (strategy, symbol) keys, "
              f"{sum(m['n'] for m in per_db[db].values())} outcome rows")
    shared: Dict[Tuple[str, str], Dict[str, Dict[str, Any]]] = {}
    for db, pairs in per_db.items():
        for k, m in pairs.items():
            if m["n"] >= GATE_N:
                shared.setdefault(k, {})[db] = m
    multi = {k: v for k, v in shared.items() if len(v) > 1}
    disagreements: List[Dict[str, Any]] = []
    for k, v in sorted(multi.items()):
        wrs = {db: m["wr"] for db, m in v.items() if m["wr"] is not None}
        if len(wrs) < 2:
            continue
        lo, hi = min(wrs.values()), max(wrs.values())
        rel = (hi - lo) / lo if lo > 0 else (float("inf") if hi > 0 else 0.0)
        if rel > 0.10:
            disagreements.append({"strategy": k[0], "symbol": k[1],
                                  "wrs": wrs, "rel_spread": rel,
                                  "counts": {db: m["n"] for db, m in v.items()}})
    print(f"== shared strategy-symbol keys with n>={GATE_N} in >1 DB: {len(multi)} ==")
    print(f"== disagreements >10% relative WR spread: {len(disagreements)} ==")
    for d in disagreements[:40]:
        wrs = " ".join(f"{db}={wr:.3f}" for db, wr in sorted(d["wrs"].items()))
        print(f"  {d['strategy']}|{d['symbol']}: {wrs} rel_spread={d['rel_spread']:.2f}")
    if multi:
        most_conservative = min(
            ((db, sum(m["wr"] or 0 for m in v.values()) / len(v))
             for db in {db for v in multi.values() for db in v}),
            key=lambda t: t[1])
        print(f"most conservative DB by mean WR on shared keys: {most_conservative[0]} "
              f"({most_conservative[1]:.3f})")
    if json_path:
        with open(json_path, "w") as fh:
            json.dump({"shared_keys": len(multi), "disagreements": disagreements}, fh, indent=1)
    return 0


def cmd_leak_check(path: str, files: Sequence[str]) -> int:
    from trading_scan.db_passes_loader import all_secret_values
    values = [v for v in all_secret_values(path) if len(v) >= 6]
    leaks = 0
    for f in files:
        try:
            text = open(f, encoding="utf-8", errors="replace").read()
        except OSError:
            print(f"{f}: unreadable")
            leaks += 1
            continue
        hits = sum(1 for v in values if v in text)
        leaks += hits
    print("PASS" if leaks == 0 else "FAIL")
    return 0 if leaks == 0 else 1


# --------------------------------------------------------------------------- #
# Selftest - synthetic fixture with FAKE values
# --------------------------------------------------------------------------- #
def _selftest() -> int:
    import tempfile
    from trading_scan.db_passes_loader import describe, load_creds

    fd, path = tempfile.mkstemp(suffix=".txt")
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write("notes\n"
                     "database passwords under mysql.50webs.com\n"
                     "ejaguiar1_backtests\n"
                     "ejaguiar1_memecoin\n"
                     "ejaguiar1_stocks\n"
                     "db passwords on mysql.50webs.com\n"
                     "fakepass1\n"
                     "fakepass2\n"
                     "fakepass3\n")
        os.environ["DB_PASS_STOCKS"] = "fakepass3"
        os.environ["DB_PASS_BACKTESTS"] = "fakepass1"
        creds = load_creds(path)
        assert creds["ejaguiar1_stocks"]["password"] == "fakepass3"
        assert creds["ejaguiar1_backtests"]["password"] == "fakepass1"
        assert creds["ejaguiar1_memecoin"]["password"] == "fakepass2"
        assert creds["ejaguiar1_news"]["password"] is None
        lines = describe(path)
        assert all("testpass" not in ln and "fakepass" not in ln for ln in lines), lines
        assert any(ln.startswith("ejaguiar1_stocks -> credential present") for ln in lines)
        assert any(ln.startswith("ejaguiar1_news -> no credential") for ln in lines)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
        assert not os.path.exists(path)
    print("SELFTEST PASSED (loader fixture, fake values, file deleted)")
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Read-only extended DB scan")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--connectivity", action="store_true")
    ap.add_argument("--inventory", action="store_true")
    ap.add_argument("--memecoin", action="store_true")
    ap.add_argument("--cross-db", action="store_true")
    ap.add_argument("--leak-check", nargs="+", default=None, metavar="FILE")
    ap.add_argument("--file", default=os.environ.get("DB_PASSWORDS_FILE", DEFAULT_PATH))
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest()
    if args.leak_check:
        return cmd_leak_check(args.file, args.leak_check)
    creds = load_creds(args.file)
    if args.connectivity:
        return cmd_connectivity(creds, args.json)
    if args.inventory:
        return cmd_inventory(creds, args.json)
    if args.memecoin:
        return cmd_memecoin(creds, args.json)
    if args.cross_db:
        return cmd_cross_db(creds, args.json)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
