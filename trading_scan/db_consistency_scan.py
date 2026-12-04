#!/usr/bin/env python3
"""
db_consistency_scan.py - read-only strategy x symbol consistency scan over the
project MySQL databases (ejaguiar1_stocks, ejaguiar1_backtests, ejaguiar1_memecoin).

READ-ONLY GUARANTEE
-------------------
This tool only ever issues SELECT / SHOW statements. It never writes, never
runs DDL or DML, and never talks to an exchange. Credentials come exclusively
from environment variables (via tools/db_env.py for the stocks/backtests DBs and
DB_HOST_MEMECOIN / DB_USER_MEMECOIN / DB_PASS_MEMECOIN for memecoin). Passwords
are never printed, never logged, and never embedded in output.

Usage
-----
    python3 trading_scan/db_consistency_scan.py --selftest
    python3 trading_scan/db_consistency_scan.py --db-scan
    python3 trading_scan/db_consistency_scan.py --db-scan --include-heavy-backtests
    python3 trading_scan/db_consistency_scan.py --db-scan --json out.json

What is computed
----------------
Per (strategy, symbol) over deduplicated closed outcomes with a numeric PnL:
    n, wins, losses, scratches, WR, PF, avg PnL, median PnL, Wilson 95% lower
    bound on WR, per-third mean PnL (3 chronological thirds), thirds-positive
    count, and a consistency score in [0, 1]:

        score = 0.45 * (thirds_positive / 3)
              + 0.35 * wilson_lo
              + 0.20 * min(PF, 3.0) / 3.0        (PF capped at 3; INF -> 3)

    Rationale: thirds positivity (45%) is the "consistent over time" core,
    Wilson lower bound (35%) is the statistical confidence that WR beats a coin
    flip, and capped PF (20%) rewards payoff without letting one huge winner
    dominate.

A pair PASSES the protocol gates when:
    n >= 30  AND  thirds_positive >= 2  AND  wilson_lo > 0.50

Deduplication: rows are keyed on (symbol, direction, timestamp, strategy); the
first occurrence wins and the number of removed duplicates and PnL conflicts is
reported. Rows with a missing strategy, symbol, timestamp or PnL are dropped
and counted.

The selftest uses an in-memory sqlite fixture - clearly labelled synthetic data
for asserting the math, NOT market evidence.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

# Evidence gates (mirrors updates/2026-12-03-extensive-scan-protocol.md).
GATE_SUBPOP_N = 30
GATE_CLASS_N = 100
GATE_COINFLIP = 0.50

Z_95 = 1.96
PF_CAP = 3.0

# Weighting of the consistency score (must sum to 1.0).
W_THIRDS = 0.45
W_WILSON = 0.35
W_PF = 0.20


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #
def wilson_lower(wins: int, n: int, z: float = Z_95) -> Optional[float]:
    """Wilson score interval lower bound for a binomial proportion."""
    if n <= 0:
        return None
    p = wins / n
    denom = 1.0 + z * z / n
    centre = p + z * z / (2.0 * n)
    margin = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)
    return max(0.0, (centre - margin) / denom)


def profit_factor(pnls: Sequence[float]) -> Optional[float]:
    """gross profit / |gross loss|. None when there is no loss (INF) or no profit."""
    gross_profit = sum(p for p in pnls if p > 0)
    gross_loss = -sum(p for p in pnls if p < 0)
    if gross_loss <= 0:
        return None  # INF when gross_profit > 0, UNMEASURED when 0
    return gross_profit / gross_loss


def _pf_for_score(pf: Optional[float], pnls: Sequence[float]) -> float:
    """Capped PF used in the score; INF (no losses, some profit) counts as the cap."""
    if pf is None:
        return PF_CAP if any(p > 0 for p in pnls) else 0.0
    return min(pf, PF_CAP)


def thirds_split(sorted_pnls: Sequence[float]) -> List[float]:
    """Mean PnL of each chronological third (even split by index)."""
    n = len(sorted_pnls)
    if n == 0:
        return []
    bounds = [round(i * n / 3.0) for i in range(4)]
    means: List[float] = []
    for i in range(3):
        chunk = sorted_pnls[bounds[i]:bounds[i + 1]]
        means.append(statistics.fmean(chunk) if chunk else 0.0)
    return means


def thirds_positive(sorted_pnls: Sequence[float]) -> int:
    """Number of thirds with a positive mean PnL."""
    return sum(1 for m in thirds_split(sorted_pnls) if m > 0)


def consistency_score(thirds_pos: int, wilson_lo: Optional[float], pf: Optional[float],
                      pnls: Sequence[float]) -> float:
    """Weighted score in [0, 1] - see the module docstring for the rationale."""
    w = wilson_lo if wilson_lo is not None else 0.0
    return (W_THIRDS * (thirds_pos / 3.0)
            + W_WILSON * w
            + W_PF * (_pf_for_score(pf, pnls) / PF_CAP))


# --------------------------------------------------------------------------- #
# Row normalisation / dedup / aggregation
# --------------------------------------------------------------------------- #
# A normalised row is a dict with:
#   source, strategy, symbol, direction, ts, pnl, asset_class
def normalise(source: str, strategy: Any, symbol: Any, direction: Any, ts: Any,
              pnl: Any, asset_class: Any = None) -> Optional[Dict[str, Any]]:
    """Return a normalised row or None when a required field is missing."""
    if strategy is None or symbol is None or ts is None or pnl is None:
        return None
    strategy = str(strategy).strip()
    symbol = str(symbol).strip()
    if not strategy or not symbol:
        return None
    try:
        pnl = float(pnl)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(pnl):
        return None
    return {
        "source": source,
        "strategy": strategy,
        "symbol": symbol,
        "direction": (str(direction).strip().upper() if direction is not None else None),
        "ts": ts,
        "pnl": pnl,
        "asset_class": (str(asset_class).strip().lower() if asset_class else None),
    }


def dedup_rows(rows: Iterable[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int, int]:
    """Deduplicate on (symbol, direction, ts, strategy).

    Returns (kept, removed_count, pnl_conflicts) where a conflict is a duplicate
    key whose PnL differs from the kept row.
    """
    seen: Dict[Tuple[Any, ...], float] = {}
    kept: List[Dict[str, Any]] = []
    removed = 0
    conflicts = 0
    for r in rows:
        key = (r["symbol"], r["direction"], r["ts"], r["strategy"])
        if key in seen:
            removed += 1
            if abs(seen[key] - r["pnl"]) > 1e-9:
                conflicts += 1
            continue
        seen[key] = r["pnl"]
        kept.append(r)
    return kept, removed, conflicts


# A pair whose PnL takes this few distinct values is a TEMPLATE outcome
# (e.g. every row is exactly +3.5 or -2.0): the recorded PnL looks like a
# target/stop constant, not a measured exit, so WR/PF/thirds on it are not
# evidence. 2 is the default; see --min-distinct-pnl.
TEMPLATE_DISTINCT_PNL = 2


def pair_stats(rows: Sequence[Dict[str, Any]],
               template_threshold: int = TEMPLATE_DISTINCT_PNL) -> Dict[str, Any]:
    """Compute the per-(strategy, symbol) statistics for one pair's rows."""
    ordered = sorted(rows, key=lambda r: r["ts"])
    pnls = [r["pnl"] for r in ordered]
    n = len(pnls)
    wins = sum(1 for p in pnls if p > 0)
    losses = sum(1 for p in pnls if p < 0)
    scratches = n - wins - losses
    pf = profit_factor(pnls)
    wlo = wilson_lower(wins, n)
    tp = thirds_positive(pnls)
    distinct = len({round(p, 6) for p in pnls})
    template = distinct <= template_threshold
    sources: Dict[str, int] = {}
    for r in rows:
        sources[r["source"]] = sources.get(r["source"], 0) + 1
    return {
        "distinct_pnl": distinct,
        "template": template,
        "n": n,
        "wins": wins,
        "losses": losses,
        "scratches": scratches,
        "wr": (wins / n) if n else None,
        "pf": pf,
        "avg": statistics.fmean(pnls) if n else None,
        "median": statistics.median(pnls) if n else None,
        "wilson_lo": wlo,
        "thirds_means": thirds_split(pnls),
        "thirds_pos": tp,
        "score": consistency_score(tp, wlo, pf, pnls),
        "passes": bool(n >= GATE_SUBPOP_N and tp >= 2 and wlo is not None
                       and wlo > GATE_COINFLIP and not template),
        "sources": sources,
    }


def aggregate_pairs(rows: Sequence[Dict[str, Any]], min_n: int = GATE_SUBPOP_N,
                    template_threshold: int = TEMPLATE_DISTINCT_PNL
                    ) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """Aggregate normalised rows into (strategy, symbol) stats with n >= min_n."""
    grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in rows:
        grouped.setdefault((r["strategy"], r["symbol"]), []).append(r)
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for key, group in grouped.items():
        if len(group) < min_n:
            continue
        out[key] = pair_stats(group, template_threshold=template_threshold)
    return out


def aggregate_classes(rows: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Aggregate normalised rows per asset_class (n >= 1; gate flag per protocol)."""
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        grouped.setdefault(r["asset_class"] or "UNKNOWN", []).append(r)
    out: Dict[str, Dict[str, Any]] = {}
    for cls, group in grouped.items():
        stats = pair_stats(group)
        stats["n_total"] = len(group)
        stats["class_gate"] = stats["n"] >= GATE_CLASS_N
        out[cls] = stats
    return out


def strategy_symbol_dominance(rows: Sequence[Dict[str, Any]],
                              min_n: int = GATE_SUBPOP_N) -> Dict[str, Dict[str, Any]]:
    """Per strategy: top-symbol share (by row count and by |PnL|) - dominance guard."""
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        grouped.setdefault(r["strategy"], []).append(r)
    out: Dict[str, Dict[str, Any]] = {}
    for strat, group in grouped.items():
        if len(group) < min_n:
            continue
        by_symbol_n: Dict[str, int] = {}
        by_symbol_abs: Dict[str, float] = {}
        total_abs = 0.0
        for r in group:
            by_symbol_n[r["symbol"]] = by_symbol_n.get(r["symbol"], 0) + 1
            a = abs(r["pnl"])
            by_symbol_abs[r["symbol"]] = by_symbol_abs.get(r["symbol"], 0.0) + a
            total_abs += a
        top_n = max(by_symbol_n.items(), key=lambda kv: kv[1])
        top_abs = max(by_symbol_abs.items(), key=lambda kv: kv[1])
        out[strat] = {
            "n": len(group),
            "symbols": len(by_symbol_n),
            "top_symbol": top_n[0],
            "top_symbol_n_share": top_n[1] / len(group),
            "top_symbol_abs_pnl_share": (top_abs[1] / total_abs) if total_abs else None,
        }
    return out


def rank_pairs(pairs: Dict[Tuple[str, str], Dict[str, Any]], k: int = 20,
               exclude_templates: bool = False
               ) -> Tuple[List[Tuple[Tuple[str, str], Dict[str, Any]]],
                          List[Tuple[Tuple[str, str], Dict[str, Any]]]]:
    """Return (top k, bottom k) by consistency score.

    exclude_templates=True drops template-outcome pairs (see TEMPLATE_DISTINCT_PNL)
    from the ranking - recommended for a "what is consistent" leaderboard.
    """
    pool = pairs
    if exclude_templates:
        pool = {key: s for key, s in pairs.items() if not s.get("template")}
    ordered = sorted(pool.items(), key=lambda kv: (-kv[1]["score"], -kv[1]["n"]))
    top = ordered[:k]
    bottom = sorted(pool.items(), key=lambda kv: (kv[1]["score"], -kv[1]["n"]))[:k]
    return top, bottom


def fmt_metric(v: Optional[float], nd: int = 3) -> str:
    return "UNMEASURED" if v is None else f"{v:.{nd}f}"


# --------------------------------------------------------------------------- #
# Database access (read-only, env-only credentials)
# --------------------------------------------------------------------------- #
PICK_STATUSES = ("TP_HIT", "SL_HIT", "TIME_EXIT", "LOST", "EXPIRED")
OUTCOME_STATUSES = ("WON", "LOST", "EXPIRED", "FLAT")
SIGNAL_OUTCOMES = ("WON", "LOST", "TP_HIT", "SL_HIT", "EXPIRED")

SOURCES_STOCKS: Sequence[Tuple[str, str, Dict[str, str]]] = (
    (
        "stocks.trading_picks",
        "SELECT symbol, direction, strategy, status, pnl_pct, closed_at, category "
        "FROM trading_picks "
        "WHERE status IN ('TP_HIT','SL_HIT','TIME_EXIT','LOST','EXPIRED') "
        "AND pnl_pct IS NOT NULL AND closed_at IS NOT NULL",
        {"strategy": "strategy", "symbol": "symbol", "direction": "direction",
         "ts": "closed_at", "pnl": "pnl_pct", "asset_class": "category"},
    ),
    (
        "stocks.at_pick_outcomes",
        "SELECT symbol, strategy, status, pnl_pct, resolved_at, asset_class "
        "FROM at_pick_outcomes "
        "WHERE status IN ('WON','LOST','EXPIRED','FLAT') "
        "AND pnl_pct IS NOT NULL AND resolved_at IS NOT NULL",
        {"strategy": "strategy", "symbol": "symbol", "direction": None,
         "ts": "resolved_at", "pnl": "pnl_pct", "asset_class": "asset_class"},
    ),
    (
        "stocks.at_signal_outcomes",
        "SELECT symbol, direction, strategy, outcome, pnl_pct, closed_at, asset_class "
        "FROM at_signal_outcomes "
        "WHERE outcome IN ('WON','LOST','TP_HIT','SL_HIT','EXPIRED') "
        "AND pnl_pct IS NOT NULL AND closed_at IS NOT NULL",
        {"strategy": "strategy", "symbol": "symbol", "direction": "direction",
         "ts": "closed_at", "pnl": "pnl_pct", "asset_class": "asset_class"},
    ),
)


def _connect(creds: Dict[str, Any]):
    import pymysql  # local import so --selftest needs no driver
    c = dict(creds)
    c.update(connect_timeout=10, read_timeout=180, charset="utf8mb4")
    return pymysql.connect(**c)


def _fetch(creds: Dict[str, Any], sql: str, retries: int = 3):
    """Run one read-only query with reconnect-on-drop. Never prints credentials."""
    import pymysql
    last: Optional[Exception] = None
    for attempt in range(retries):
        conn = None
        try:
            conn = _connect(creds)
            with conn.cursor() as cur:
                cur.execute(sql)
                cols = [d[0] for d in cur.description]
                return cols, cur.fetchall()
        except (pymysql.err.InterfaceError, pymysql.err.OperationalError) as exc:
            last = exc
            import time
            time.sleep(2 * (attempt + 1))
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    raise last if last else RuntimeError("query failed")


def _safe_creds(fn) -> Tuple[Optional[Dict[str, Any]], str]:
    """Resolve creds; return (creds, status) without ever revealing the password."""
    try:
        creds = fn(raise_on_missing=False)
    except Exception as exc:  # pragma: no cover - defensive
        return None, f"CONFIG_ERROR {type(exc).__name__}"
    if not creds.get("password"):
        return None, "DB_LOCKED (no credential in environment)"
    return creds, "OK"


def probe(db_label: str, creds: Optional[Dict[str, Any]], status: str) -> str:
    """Probe a DB read-only and return a one-line status string (no secrets)."""
    if creds is None:
        return f"{db_label}: {status}"
    host, user, db = creds.get("host"), creds.get("user"), creds.get("database")
    try:
        cols, rows = _fetch(creds, "SELECT VERSION(), DATABASE()", retries=1)
        ver, curdb = rows[0]
        _, tables = _fetch(creds, "SHOW TABLES", retries=1)
        return f"{db_label}: OK host={host} user={user} db={curdb} tables={len(tables)} server={ver}"
    except Exception as exc:
        code = getattr(exc, "args", [None])[0]
        klass = "ACCESS_DENIED" if code in (1045, 1044) else (
            "NET_UNREACHABLE" if code in (2003, 2002, 2005, 2013) else f"MYSQL_ERR_{code}")
        return f"{db_label}: DB_LOCKED host={host} user={user} db={db} error_class={klass}"


def _memecoin_creds() -> Dict[str, Any]:
    import os
    return {
        "host": os.environ.get("DB_HOST_MEMECOIN", "mysql.50webs.com"),
        "user": os.environ.get("DB_USER_MEMECOIN", "ejaguiar1_memecoin"),
        "password": os.environ.get("DB_PASS_MEMECOIN"),
        "database": os.environ.get("DB_NAME_MEMECOIN", "ejaguiar1_memecoin"),
        "port": int(os.environ.get("DB_PORT_MEMECOIN", "3306")),
    }


def load_rows(creds: Dict[str, Any], sources: Sequence[Tuple[str, str, Dict[str, str]]],
              errors: List[str]) -> List[Dict[str, Any]]:
    """Pull and normalise rows from each source; record errors without secrets."""
    rows: List[Dict[str, Any]] = []
    for label, sql, mapping in sources:
        try:
            cols, raw = _fetch(creds, sql)
        except Exception as exc:
            code = getattr(exc, "args", [None])[0]
            errors.append(f"{label}: QUERY_FAILED error_class=MYSQL_ERR_{code}")
            continue
        idx = {c: i for i, c in enumerate(cols)}
        for r in raw:
            row = normalise(
                source=label,
                strategy=r[idx[mapping["strategy"]]] if mapping["strategy"] else None,
                symbol=r[idx[mapping["symbol"]]],
                direction=r[idx[mapping["direction"]]] if mapping["direction"] else None,
                ts=r[idx[mapping["ts"]]],
                pnl=r[idx[mapping["pnl"]]],
                asset_class=r[idx[mapping["asset_class"]]] if mapping.get("asset_class") in idx else None,
            )
            if row is not None:
                rows.append(row)
        print(f"  {label}: {len(raw)} raw rows fetched")
    return rows


def load_backtest_runs(creds: Dict[str, Any], errors: List[str]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """Aggregate bt_backtest_runs per (strategy, symbol) - cheap summary table."""
    sql = ("SELECT strategy, symbol, asset_class, total_trades, wins, losses, "
           "win_rate, profit_factor, total_return, sharpe, imported_at "
           "FROM bt_backtest_runs")
    try:
        cols, raw = _fetch(creds, sql)
    except Exception as exc:
        code = getattr(exc, "args", [None])[0]
        errors.append(f"backtests.bt_backtest_runs: QUERY_FAILED error_class=MYSQL_ERR_{code}")
        return {}
    idx = {c: i for i, c in enumerate(cols)}
    agg: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for r in raw:
        strat, sym = r[idx["strategy"]], r[idx["symbol"]]
        if not strat or not sym:
            continue
        key = (str(strat), str(sym))
        a = agg.setdefault(key, {"runs": 0, "trades": 0, "wins": 0, "losses": 0,
                                 "pf_sum": 0.0, "pf_n": 0, "sharpe_sum": 0.0,
                                 "sharpe_n": 0, "return_sum": 0.0, "last": None,
                                 "asset_class": r[idx["asset_class"]]})
        a["runs"] += 1
        a["trades"] += int(r[idx["total_trades"]] or 0)
        a["wins"] += int(r[idx["wins"]] or 0)
        a["losses"] += int(r[idx["losses"]] or 0)
        pf = r[idx["profit_factor"]]
        if pf is not None:
            a["pf_sum"] += float(pf)
            a["pf_n"] += 1
        sh = r[idx["sharpe"]]
        if sh is not None:
            a["sharpe_sum"] += float(sh)
            a["sharpe_n"] += 1
        tr = r[idx["total_return"]]
        if tr is not None:
            a["return_sum"] += float(tr)
        ts = r[idx["imported_at"]]
        if ts is not None and (a["last"] is None or ts > a["last"]):
            a["last"] = ts
    for a in agg.values():
        a["wr"] = (a["wins"] / a["trades"]) if a["trades"] else None
        a["mean_pf"] = (a["pf_sum"] / a["pf_n"]) if a["pf_n"] else None
        a["mean_sharpe"] = (a["sharpe_sum"] / a["sharpe_n"]) if a["sharpe_n"] else None
    return agg


def heavy_backtest_status(creds: Dict[str, Any], errors: List[str]) -> str:
    """Try the 32.9M-row bt_backtest_trades status rollup once; report exact outcome."""
    sql = ("SELECT status, COUNT(*), MIN(entry_time), MAX(exit_time), "
           "COUNT(DISTINCT strategy), COUNT(DISTINCT symbol) "
           "FROM bt_backtest_trades GROUP BY status")
    try:
        cols, rows = _fetch(creds, sql, retries=1)
        lines = [f"bt_backtest_trades: OK rows={sum(int(r[1]) for r in rows)}"]
        for r in rows:
            lines.append(f"  status={r[0]} n={r[1]} time=[{r[2]} .. {r[3]}] "
                         f"strategies={r[4]} symbols={r[5]}")
        return "\n".join(lines)
    except Exception as exc:
        code = getattr(exc, "args", [None])[0]
        msg = f"bt_backtest_trades: PARTIAL error_class=MYSQL_ERR_{code}"
        errors.append(msg)
        return msg + " (row count readable, full GROUP BY exceeds read_timeout; use bt_backtest_runs)"


# --------------------------------------------------------------------------- #
# DB scan orchestration
# --------------------------------------------------------------------------- #
def db_scan(include_heavy: bool, json_path: Optional[str], min_distinct: int = TEMPLATE_DISTINCT_PNL,
            include_templates: bool = False) -> int:
    sys.path.insert(0, ".")
    from tools.db_env import get_stocks_creds, get_backtests_creds

    errors: List[str] = []
    print("== Connection status (read-only) ==")
    stocks_creds, stocks_status = _safe_creds(get_stocks_creds)
    backtests_creds, backtests_status = _safe_creds(get_backtests_creds)
    memecoin_creds = _memecoin_creds()
    memecoin_status = "OK" if memecoin_creds.get("password") else "DB_LOCKED (no credential in environment)"
    print("  " + probe("ejaguiar1_stocks", stocks_creds, stocks_status))
    print("  " + probe("ejaguiar1_backtests", backtests_creds, backtests_status))
    print("  " + probe("ejaguiar1_memecoin", memecoin_creds if memecoin_creds.get("password") else None,
                       memecoin_status))

    all_rows: List[Dict[str, Any]] = []
    if stocks_creds is not None:
        print("== Fetching stocks-DB closed outcomes (SELECT only) ==")
        all_rows.extend(load_rows(stocks_creds, SOURCES_STOCKS, errors))

    kept, removed, conflicts = dedup_rows(all_rows)
    print(f"== Dedup: kept={len(kept)} removed_duplicates={removed} pnl_conflicts={conflicts} ==")

    pairs = aggregate_pairs(kept, min_n=GATE_SUBPOP_N, template_threshold=min_distinct)
    top, bottom = rank_pairs(pairs, k=20, exclude_templates=not include_templates)
    classes = aggregate_classes(kept)
    dominance = strategy_symbol_dominance(kept, min_n=GATE_SUBPOP_N)
    n_templates = sum(1 for s in pairs.values() if s["template"])

    print(f"== {len(pairs)} (strategy, symbol) pairs with n>={GATE_SUBPOP_N}; "
          f"template-outcome pairs (<= {min_distinct} distinct PnL values): {n_templates} ==")
    print(f"== Top 20 by consistency score (templates {'included' if include_templates else 'excluded'}) ==")
    print("| # | strategy | symbol | n | WR | PF | avg | median | wilson_lo | thirds+ | distinct_pnl | score | gate |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for i, ((strat, sym), s) in enumerate(top, 1):
        gate = "PASS" if s["passes"] else ("TEMPLATE" if s["template"] else
                                          ("FAIL" if s["n"] >= GATE_SUBPOP_N else "INSUFFICIENT_N"))
        print(f"| {i} | {strat} | {sym} | {s['n']} | {fmt_metric(s['wr'])} | "
              f"{fmt_metric(s['pf'])} | {fmt_metric(s['avg'])} | {fmt_metric(s['median'], 4)} | "
              f"{fmt_metric(s['wilson_lo'])} | {s['thirds_pos']}/3 | {s['distinct_pnl']} | "
              f"{fmt_metric(s['score'])} | {gate} |")
    print("== Bottom 20 by consistency score ==")
    print("| # | strategy | symbol | n | WR | PF | avg | wilson_lo | thirds+ | distinct_pnl | score |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for i, ((strat, sym), s) in enumerate(bottom, 1):
        print(f"| {i} | {strat} | {sym} | {s['n']} | {fmt_metric(s['wr'])} | "
              f"{fmt_metric(s['pf'])} | {fmt_metric(s['avg'])} | {fmt_metric(s['wilson_lo'])} | "
              f"{s['thirds_pos']}/3 | {s['distinct_pnl']} | {fmt_metric(s['score'])} |")

    print("== Per asset_class ==")
    print("| asset_class | n | WR | PF | avg | wilson_lo | thirds+ | class_gate n>=100 |")
    print("|---|---|---|---|---|---|---|---|")
    for cls, s in sorted(classes.items(), key=lambda kv: -kv[1]["n"]):
        print(f"| {cls} | {s['n']} | {fmt_metric(s['wr'])} | {fmt_metric(s['pf'])} | "
              f"{fmt_metric(s['avg'])} | {fmt_metric(s['wilson_lo'])} | {s['thirds_pos']}/3 | "
              f"{'PASS' if s['class_gate'] else 'INSUFFICIENT_N'} |")

    print("== Single-symbol dominance (strategies with n>=30) ==")
    print("| strategy | n | symbols | top_symbol | top_symbol_n_share | top_symbol_abs_pnl_share |")
    print("|---|---|---|---|---|---|")
    for strat, d in sorted(dominance.items(), key=lambda kv: -kv[1]["top_symbol_n_share"])[:25]:
        print(f"| {strat} | {d['n']} | {d['symbols']} | {d['top_symbol']} | "
              f"{d['top_symbol_n_share']:.3f} | {fmt_metric(d['top_symbol_abs_pnl_share'])} |")

    bt_runs: Dict[Tuple[str, str], Dict[str, Any]] = {}
    heavy = ""
    if backtests_creds is not None:
        print("== Backtests DB (SELECT only) ==")
        bt_runs = load_backtest_runs(backtests_creds, errors)
        ranked = sorted(
            ((k, v) for k, v in bt_runs.items() if v["trades"] >= GATE_SUBPOP_N),
            key=lambda kv: (-(kv[1]["wr"] or 0), -kv[1]["trades"]))
        print(f"  bt_backtest_runs aggregated pairs with trades>=30: {len(ranked)}")
        print("| strategy | symbol | runs | trades | WR | mean_pf | mean_sharpe | last_import |")
        print("|---|---|---|---|---|---|---|---|")
        for (strat, sym), v in ranked[:20]:
            print(f"| {strat} | {sym} | {v['runs']} | {v['trades']} | {fmt_metric(v['wr'])} | "
                  f"{fmt_metric(v['mean_pf'])} | {fmt_metric(v['mean_sharpe'])} | {v['last']} |")
        if include_heavy:
            heavy = heavy_backtest_status(backtests_creds, errors)
            print("  " + heavy)

    if errors:
        print("== Errors (no credentials included) ==")
        for e in errors:
            print(f"  {e}")

    if json_path:
        payload = {
            "generated_by": "trading_scan/db_consistency_scan.py",
            "pairs_n_ge_30": len(pairs),
            "top": [{"strategy": k[0], "symbol": k[1], **{kk: vv for kk, vv in v.items() if kk != "sources"},
                     "sources": v["sources"]} for k, v in top],
            "bottom": [{"strategy": k[0], "symbol": k[1], "n": v["n"], "wr": v["wr"],
                        "pf": v["pf"], "avg": v["avg"], "wilson_lo": v["wilson_lo"],
                        "thirds_pos": v["thirds_pos"], "score": v["score"]} for k, v in bottom],
            "classes": {c: {kk: vv for kk, vv in s.items() if kk != "sources"}
                        for c, s in classes.items()},
            "dominance": dominance,
            "backtests_runs": {f"{k[0]}|{k[1]}": {kk: vv for kk, vv in v.items() if kk != "last"}
                               | {"last_import": str(v["last"])} for k, v in bt_runs.items()},
            "errors": errors,
        }
        with open(json_path, "w") as fh:
            json.dump(payload, fh, indent=1, default=str)
        print(f"wrote {json_path}")
    return 0


# --------------------------------------------------------------------------- #
# Selftest - sqlite in-memory fixture (SYNTHETIC, not market data)
# --------------------------------------------------------------------------- #
def _selftest() -> int:
    import sqlite3

    # 1. Wilson lower bound against a hand-computed value.
    w = wilson_lower(15, 30)
    z = Z_95
    p = 0.5
    denom = 1 + z * z / 30
    centre = p + z * z / 60
    margin = z * math.sqrt((p * (1 - p) + z * z / 120) / 30)
    expected = (centre - margin) / denom
    assert abs(w - expected) < 1e-12, (w, expected)
    assert wilson_lower(30, 30) > 0.8
    assert wilson_lower(0, 30) < 0.2

    # 2. Profit factor.
    assert profit_factor([1.0, 1.0, -1.0]) == 2.0
    assert profit_factor([1.0, 1.0]) is None          # no losses -> INF
    assert profit_factor([-1.0, -1.0]) == 0.0
    assert profit_factor([]) is None

    # 3. Thirds split and thirds-positive.
    assert thirds_split([1, 1, 1, -1, -1, -1, 1, 1, 1]) == [1.0, -1.0, 1.0]
    assert thirds_positive([1, 1, 1, -1, -1, -1, 1, 1, 1]) == 2
    assert thirds_positive([1] * 9) == 3
    assert thirds_positive([-1] * 9) == 0
    assert len(thirds_split([])) == 0
    assert len(thirds_split(list(range(31)))) == 3     # uneven n still yields 3 chunks

    # 4. Consistency score: range, exact value, monotonicity.
    s = consistency_score(2, 0.5, 1.5, [1.0, -0.5])
    assert abs(s - (0.45 * 2 / 3 + 0.35 * 0.5 + 0.20 * 1.5 / 3)) < 1e-12, s
    hi = consistency_score(3, 0.8, 5.0, [1.0])
    lo = consistency_score(1, 0.2, 0.5, [1.0])
    assert 0.0 <= lo < s < hi <= 1.0, (lo, s, hi)
    assert consistency_score(3, 1.0, None, [1.0]) == 1.0   # INF PF caps, perfect thirds/wilson

    # 5. Normalisation drops incomplete rows.
    assert normalise("t", None, "BTC", "LONG", "2026-01-01", 1.0) is None
    assert normalise("t", "s", "BTC", "LONG", "2026-01-01", None) is None
    assert normalise("t", "s", "BTC", "LONG", "2026-01-01", float("nan")) is None
    assert normalise("t", "s", "BTC", "LONG", "2026-01-01", 2) ["pnl"] == 2.0

    # 6. Dedup on (symbol, direction, ts, strategy).
    dup = [
        normalise("t", "s1", "BTC", "LONG", "2026-01-01", 1.0),
        normalise("t", "s1", "BTC", "LONG", "2026-01-01", 1.0),   # exact dup
        normalise("t", "s1", "BTC", "LONG", "2026-01-01", 2.0),   # pnl conflict
        normalise("t", "s1", "BTC", "SHORT", "2026-01-01", 1.0),  # different direction
    ]
    kept, removed, conflicts = dedup_rows(dup)
    assert len(kept) == 2 and removed == 2 and conflicts == 1, (len(kept), removed, conflicts)

    # 7. Full pipeline over an in-memory sqlite fixture (SYNTHETIC - not market data).
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE outcomes (strategy TEXT, symbol TEXT, direction TEXT, "
                 "ts TEXT, pnl REAL)")
    rows = []
    # Pair A: 30 rows, wins in all 3 thirds, small wins / tiny losses -> consistent.
    for i in range(30):
        pnl = 1.0 if i % 3 != 0 else -0.2
        rows.append(("stratA", "SYMA", "LONG", f"2026-01-{i + 1:02d}", pnl))
    # Pair B: 30 rows, all profit concentrated in the first third, losses after.
    for i in range(30):
        pnl = 2.0 if i < 10 else -1.0
        rows.append(("stratB", "SYMB", "LONG", f"2026-01-{i + 1:02d}", pnl))
    # Pair C: only 29 rows -> must be excluded by the n>=30 gate.
    for i in range(29):
        rows.append(("stratC", "SYMC", "LONG", f"2026-01-{i + 1:02d}", 1.0))
    conn.executemany("INSERT INTO outcomes VALUES (?,?,?,?,?)", rows)
    cur = conn.execute("SELECT strategy, symbol, direction, ts, pnl FROM outcomes ORDER BY ts")
    fixture = [normalise("fixture", r[0], r[1], r[2], r[3], r[4]) for r in cur.fetchall()]
    pairs = aggregate_pairs(fixture, min_n=GATE_SUBPOP_N)
    assert set(pairs) == {("stratA", "SYMA"), ("stratB", "SYMB")}, set(pairs)
    a, b = pairs[("stratA", "SYMA")], pairs[("stratB", "SYMB")]
    assert a["n"] == 30 and a["thirds_pos"] == 3, a
    assert b["thirds_pos"] == 1, b
    assert a["score"] > b["score"], (a["score"], b["score"])
    top, bottom = rank_pairs(pairs, k=20)
    assert top[0][0] == ("stratA", "SYMA") and bottom[0][0] == ("stratB", "SYMB")
    # class aggregation and dominance guard
    classes = aggregate_classes(fixture)
    assert classes["UNKNOWN"]["n"] == 89
    dom = strategy_symbol_dominance(fixture)
    assert dom["stratA"]["top_symbol"] == "SYMA" and dom["stratA"]["top_symbol_n_share"] == 1.0
    conn.close()

    # 8. Template-outcome guard: 30 identical +3.5 rows must be flagged TEMPLATE
    #    and must never PASS, while the varied-pnl pair keeps its gate.
    template_rows = [normalise("fixture", "stratT", "SYMT", "LONG", f"2026-02-{i + 1:02d}", 3.5)
                     for i in range(30)]
    # 3 distinct PnL values -> measured exits, not a binary target/stop template
    varied_rows = [normalise("fixture", "stratV", "SYMV", "LONG", f"2026-02-{i + 1:02d}",
                             (1.0, -0.5, 0.2)[i % 3]) for i in range(30)]
    tpairs = aggregate_pairs(template_rows + varied_rows, min_n=GATE_SUBPOP_N)
    t, v = tpairs[("stratT", "SYMT")], tpairs[("stratV", "SYMV")]
    assert t["template"] is True and t["passes"] is False and t["distinct_pnl"] == 1, t
    assert v["template"] is False and v["distinct_pnl"] == 3, v
    # exactly 2 distinct values is still a template (binary target/stop outcome)
    assert pair_stats([normalise("f", "s", "X", None, i, (2.0, -2.0)[i % 2])
                       for i in range(30)])["template"] is True
    ttop, _ = rank_pairs(tpairs, k=20, exclude_templates=True)
    assert all(k[0] != "stratT" for k, _ in ttop), ttop
    ttop_all, _ = rank_pairs(tpairs, k=20, exclude_templates=False)
    assert ttop_all[0][0] == ("stratT", "SYMT"), ttop_all  # template still ranks #1 by score

    print("SELFTEST PASSED (wilson, PF, thirds, score, dedup, n-gate, template guard, sqlite pipeline)")
    return 0


# --------------------------------------------------------------------------- #
# Theory generation + paper-trading tracker methodology (read-only; no orders)
# --------------------------------------------------------------------------- #
# Each theory is a falsifiable rule with a pre-registered test. "R" = rule,
# "T" = pre-registered test, "P" = pass criterion. The market-cap / liquidity /
# sector variants are written as filters so the same framework can test them.
THEORY_BANK: Dict[str, List[Dict[str, str]]] = {
    "crypto": [
        {"name": "C1 momentum continuation", "R": "24h gainer with volume > 2x its 20d median keeps going for 4h",
         "T": "enter next 4h bar, exit after 4h", "P": "n>=30, wilson_lo>0.5, boot_lo>0"},
        {"name": "C2 overextension fade", "R": "RSI(1h) > 80 AND price > 3 ATR above VWAP mean-reverts within 8h",
         "T": "short next bar, exit at 8h or VWAP touch", "P": "n>=30, wilson_lo>0.5, boot_lo>0"},
        {"name": "C3 volume shock", "R": "single-bar volume > 5x median predicts a directional move in the next 2 bars",
         "T": "trade with the bar's direction, exit 2 bars", "P": "n>=30, wilson_lo>0.5"},
        {"name": "C4 low-cap beta", "R": "smaller market-cap coins outperform the majors when BTC is up on the day",
         "T": "long the bottom-decile cap basket vs BTC benchmark, daily rebalance", "P": "excess boot_lo>0, n>=100 days"},
        {"name": "C5 funding squeeze", "R": "negative funding + rising open interest precedes a long squeeze",
         "T": "long on first funding flip, exit 12h", "P": "n>=30, wilson_lo>0.5"},
        {"name": "C6 weekend effect", "R": "weekend-hour returns are negative for alts and positive for BTC",
         "T": "compare weekend vs weekday returns per symbol", "P": "paired n>=100, CI excludes 0"},
        {"name": "C7 stablecoin flow", "R": "exchange stablecoin inflow precedes alt rallies within 24h",
         "T": "long the alt index on inflow z>2, exit 24h", "P": "n>=30, boot_lo>0"},
        {"name": "C8 new-listing momentum", "R": "first-30-day listings keep trending after day 1",
         "T": "long at day 1 close, exit day 5", "P": "n>=30"},
        {"name": "C9 correlation breakdown", "R": "BTC-ETH 30d correlation < 0.5 precedes dispersion",
         "T": "pair-trade under-performer vs BTC", "P": "n>=30"},
        {"name": "C10 liquidation cascade", "R": "long liquidation spike > 3x median marks a local bottom",
         "T": "long 1 bar after cascade, exit 6h", "P": "n>=30, wilson_lo>0.5"},
        {"name": "C11 hour-of-day seasonality", "R": "returns concentrate in the US session (14-21 UTC)",
         "T": "compare session vs off-session means", "P": "n>=100 per bucket"},
        {"name": "C12 memecoin rotation", "R": "meme-coin 24h gainers lead broader alt gains by 1 day",
         "T": "long alt basket when the meme basket is hot", "P": "n>=30, boot_lo>0"},
        {"name": "C13 volatility contraction", "R": "Bollinger width in the bottom decile precedes breakouts",
         "T": "trade the breakout direction, exit 2 ATR", "P": "n>=30, wilson_lo>0.5"},
        {"name": "C14 whale netflow divergence", "R": "exchange outflow + flat price precedes upside",
         "T": "long on divergence, exit 24h", "P": "n>=30"},
        {"name": "C15 perpetual premium", "R": "perp basis > 0.1% precedes short-term reversal",
         "T": "short, exit 4h", "P": "n>=30, wilson_lo>0.5"},
    ],
    "equity": [
        {"name": "E1 2-day RSI reversal", "R": "RSI(2) < 10 on liquid stocks mean-reverts within 5 days",
         "T": "long next open, exit at 5 days or RSI>60", "P": "n>=30, wilson_lo>0.5, boot_lo>0"},
        {"name": "E2 volume breakout", "R": "close > 20d high on 2x volume continues 10 days",
         "T": "long next open, exit 10 days or stop 1 ATR", "P": "n>=30, wilson_lo>0.5"},
        {"name": "E3 post-earnings drift", "R": "positive earnings surprise drifts for 20 trading days",
         "T": "long at day+1 open, exit day+20", "P": "n>=30, boot_lo>0"},
        {"name": "E4 low-vol quality", "R": "low-volatility + high-ROE basket beats the market",
         "T": "monthly rebalance vs SPY", "P": "n>=100 months, excess boot_lo>0"},
        {"name": "E5 penny-stock liquidity filter", "R": "sub-$5 stocks with dollar volume > $5M behave like equities rather than lottery tickets",
         "T": "apply the RSI reversal inside the filtered universe", "P": "filtered n>=30, wilson_lo>0.5"},
        {"name": "E6 sector rotation", "R": "sectors in the top momentum quintile keep leading for 1 month",
         "T": "long top quintile sectors, monthly", "P": "n>=100 months"},
        {"name": "E7 gap fade", "R": "gaps > 3% on no news fade within 3 days",
         "T": "short at open, exit 3 days", "P": "n>=30"},
        {"name": "E8 breadth divergence", "R": "index at a high but advance-decline negative precedes a pullback",
         "T": "reduce/short index, exit 10 days", "P": "n>=30"},
        {"name": "E9 seasonal month", "R": "November-April outperforms May-October (sell in May)",
         "T": "long SPY in the strong half", "P": "n>=100 months"},
        {"name": "E10 buyback announcement", "R": "new buyback announcements outperform 30 days",
         "T": "long at announcement, exit 30 days", "P": "n>=30"},
        {"name": "E11 52-week high", "R": "stocks near a 52-week high keep rising",
         "T": "long at 1% off the high, exit 20 days", "P": "n>=30, wilson_lo>0.5"},
        {"name": "E12 short squeeze", "R": "high short interest + a positive catalyst squeezes",
         "T": "long on catalyst, exit 5 days", "P": "n>=30"},
        {"name": "E13 insider buying", "R": "cluster insider buying precedes 3-month outperformance",
         "T": "long, exit 3 months", "P": "n>=30"},
        {"name": "E14 cheap + profitable", "R": "low P/E AND positive earnings growth beats the market",
         "T": "quarterly rebalance", "P": "n>=100 months"},
        {"name": "E15 options volume skew", "R": "call/put volume ratio > 2 precedes continuation",
         "T": "long, exit 5 days", "P": "n>=30"},
    ],
    "forex": [
        {"name": "F1 carry", "R": "high-yield minus low-yield pairs earn the rate differential",
         "T": "long high-yielder vs low-yielder, monthly", "P": "n>=100 months"},
        {"name": "F2 RSI-2 in majors", "R": "RSI(2) < 5 in EURUSD/USDJPY mean-reverts in 3 days",
         "T": "long, exit 3 days", "P": "n>=30, wilson_lo>0.5"},
        {"name": "F3 London breakout", "R": "the Asian range breaks and follows through in the London session",
         "T": "enter on the break, exit at the London close", "P": "n>=30"},
        {"name": "F4 trend on the 200d", "R": "price > 200d SMA trends",
         "T": "long on cross, exit on cross back", "P": "n>=30"},
        {"name": "F5 dollar factor", "R": "DXY momentum explains commodity-currency moves",
         "T": "regression factor, trade residuals", "P": "n>=100"},
        {"name": "F6 event drift", "R": "central-bank surprises drift 5 days",
         "T": "trade in the surprise direction", "P": "n>=30"},
        {"name": "F7 volatility compression", "R": "tight ranges precede expansion",
         "T": "straddle-style trade after compression", "P": "n>=30"},
        {"name": "F8 cross-pair correlation", "R": "EURGBP leads GBPUSD",
         "T": "trade the follower", "P": "n>=100"},
        {"name": "F9 Friday reversal", "R": "late-Friday moves reverse Monday",
         "T": "fade Friday's last 2h, exit Monday", "P": "n>=30"},
        {"name": "F10 session volatility", "R": "volatility by session is stable and tradeable",
         "T": "size by session", "P": "n>=100"},
    ],
    "etf": [
        {"name": "T1 sector momentum", "R": "top-3 sector ETFs over 3 months keep leading",
         "T": "monthly rotation vs SPY", "P": "n>=100 months"},
        {"name": "T2 mean reversion pairs", "R": "SPY/QQQ spread reverts after a 2-sigma gap",
         "T": "pair trade, exit on z=0", "P": "n>=30"},
        {"name": "T3 low-vol anomaly", "R": "USMV beats SPY risk-adjusted",
         "T": "annual comparison", "P": "n>=60 months"},
        {"name": "T4 commodities vs dollar", "R": "DXY down -> commodity ETFs up",
         "T": "monthly, DXY regime filter", "P": "n>=100"},
        {"name": "T5 bond ETF duration", "R": "TLT rallies when yields fall on weak data",
         "T": "event-driven", "P": "n>=30"},
        {"name": "T6 EM vs US", "R": "EM outperforms when the dollar weakens",
         "T": "monthly", "P": "n>=100"},
        {"name": "T7 crack spread", "R": "XLE tracks crude crack spreads",
         "T": "monthly", "P": "n>=100"},
        {"name": "T8 gold-real yields", "R": "GLD moves inversely to real yields",
         "T": "monthly", "P": "n>=100"},
        {"name": "T9 options-implied", "R": "VIX > 30 precedes positive SPY 1-month returns",
         "T": "long SPY, exit 1 month", "P": "n>=30"},
        {"name": "T10 IPO/theme rotation", "R": "new-theme ETFs keep trending for a quarter",
         "T": "long on launch+20d, exit 90d", "P": "n>=30"},
    ],
    "bond": [
        {"name": "B1 yield-curve slope", "R": "steep curve precedes curve flattening",
         "T": "long the long end vs the short end", "P": "n>=100 months"},
        {"name": "B2 momentum on TLT", "R": "TLT has 12-month momentum",
         "T": "long when > 200d SMA", "P": "n>=100 months"},
        {"name": "B3 credit spread", "R": "widening HY spreads precede equity weakness",
         "T": "risk-off signal", "P": "n>=30"},
        {"name": "B4 rate surprise drift", "R": "CPI surprises move yields for 5 days",
         "T": "short TLT on hot CPI", "P": "n>=30"},
        {"name": "B5 seasonality", "R": "January bond rallies",
         "T": "long TLT mid-December to end-January", "P": "n>=60 years"},
        {"name": "B6 roll-down carry", "R": "carry from roll-down earns when the curve is steep",
         "T": "long the 10y, monthly", "P": "n>=100 months"},
        {"name": "B7 muni-Treasury ratio", "R": "muni ratios mean-revert",
         "T": "pair trade", "P": "n>=30"},
        {"name": "B8 international rates", "R": "US yields lead other G7 yields",
         "T": "trade the follower", "P": "n>=100"},
        {"name": "B9 convexity", "R": "long duration wins in risk-off shocks",
         "T": "conditional on VIX > 30", "P": "n>=30 events"},
        {"name": "B10 inflation breakevens", "R": "breakevens mean-revert",
         "T": "pair trade TIP vs nominal", "P": "n>=30"},
    ],
    "futures": [
        {"name": "U1 commodity momentum", "R": "12-month momentum in commodities persists",
         "T": "long the top tercile, monthly", "P": "n>=100 months"},
        {"name": "U2 term-structure carry", "R": "backwardated commodities outperform",
         "T": "long carry-weighted basket", "P": "n>=100 months"},
        {"name": "U3 inventory surprise", "R": "EIA/COT surprises move price 3 days",
         "T": "trade in the surprise direction", "P": "n>=30"},
        {"name": "U4 index futures overnight", "R": "overnight ES return predicts the open",
         "T": "long at open on positive overnight", "P": "n>=30"},
        {"name": "U5 Cot positioning extreme", "R": "commercial net-short extremes precede bottoms",
         "T": "long, exit 20 days", "P": "n>=30"},
        {"name": "U6 gold in stress", "R": "gold outperforms in risk-off",
         "T": "long GC when VIX spikes", "P": "n>=30"},
        {"name": "U7 crude seasonality", "R": "crude rallies pre-summer driving season",
         "T": "long Feb-Apr", "P": "n>=30 years"},
        {"name": "U8 vol risk premium", "R": "short vol from futures carries a premium",
         "T": "short VX, monthly", "P": "n>=100 months; tail-risk capped"},
        {"name": "U9 ag weather", "R": "grain price moves with weather anomalies",
         "T": "long in drought years", "P": "n>=30"},
        {"name": "U10 curve roll", "R": "curve rolls in ES/CL persist",
         "T": "calendar spread", "P": "n>=30"},
    ],
    "commodity": [
        {"name": "M1 supply shock", "R": "mine/OPEC supply cuts precede 3-month gains",
         "T": "long, exit 3 months", "P": "n>=30"},
        {"name": "M2 gold-real yields", "R": "inverse to real yields",
         "T": "monthly", "P": "n>=100 months"},
        {"name": "M3 copper growth", "R": "copper leads equities by 1 month",
         "T": "long equities on copper strength", "P": "n>=100"},
        {"name": "M4 oil inventories", "R": "drawdowns precede rallies",
         "T": "weekly EIA", "P": "n>=30"},
        {"name": "M5 soft commodity weather", "R": "El Nino patterns move grains",
         "T": "seasonal basket", "P": "n>=30 years"},
        {"name": "M6 silver-gold ratio", "R": "the ratio extremes mean-revert",
         "T": "pair trade", "P": "n>=30"},
        {"name": "M7 nat gas seasonality", "R": "winter demand premium",
         "T": "long Sep expiration", "P": "n>=30 years"},
        {"name": "M8 commodity currencies", "R": "AUD/CAD lead commodities",
         "T": "trade the commodity on FX strength", "P": "n>=100"},
    ],
    "prediction": [
        {"name": "H1 longshot bias", "R": "contracts priced < 10% are overpriced (buy NO)",
         "T": "buy NO at <10c, hold to resolution", "P": "n>=30, wilson_lo>0.5"},
        {"name": "H2 favorite bias", "R": "contracts > 90c are underpriced",
         "T": "buy YES at >90c", "P": "n>=30"},
        {"name": "H3 calendar mispricing", "R": "near-resolution contracts move late",
         "T": "trade 7 days before resolution", "P": "n>=30"},
        {"name": "H4 cross-market arbitrage", "R": "related markets disagree",
         "T": "pairs arbitrage", "P": "n>=30"},
        {"name": "H5 news momentum", "R": "a price jump after news persists 24h",
         "T": "follow the jump", "P": "n>=30"},
        {"name": "H6 volume-price divergence", "R": "thin markets misprice",
         "T": "liquidity-weighted fade", "P": "n>=30"},
        {"name": "H7 overround", "R": "sum of probabilities > 1 in a market set",
         "T": "sell the overround basket", "P": "n>=30"},
        {"name": "H8 poll drift", "R": "polls move contracts before the market",
         "T": "trade on poll deltas", "P": "n>=30"},
    ],
}

# Hourly tracker contract, executed by another agent from COMS.
TRACKER_PROTOCOL: List[str] = [
    "Hourly tick (agent): read the tracker state file, fetch marks from free sources, "
    "append one row per open paper position, re-evaluate elimination, post a COMS note.",
    "Free data: yfinance for equity/ETF/futures/forex/bonds, ccxt public REST for crypto "
    "(no keys), Polymarket/Kalshi public APIs for prediction markets.",
    "One position = one theory x symbol entry with entry price, timestamp, size and TP/SL "
    "from the theory's rule. Marks are closes, never intrabar highs.",
    "Never write to the production picks tables. The tracker writes its own append-only "
    "state file and reports over COMS.",
]

ELIMINATION_CRITERIA: List[str] = [
    "HARD STOP: a drawdown > 20% of the allocated paper bankroll, or 5 consecutive losses "
    "with a mean PnL < 0 - eliminate immediately, regardless of n.",
    "STATISTICAL STOP: after n >= 30 closed paper trades, eliminate if wilson_lo <= 0.50 "
    "AND boot_lo <= 0 (two of the protocol gates fail).",
    "TIME STOP: after 30 calendar days with n < 10 (the theory cannot be tested), mark "
    "INCONCLUSIVE and park it instead of silently keeping it.",
    "PROMOTION: n >= 30 AND wilson_lo > 0.50 AND boot_lo > 0 AND thirds_pos >= 2 -> "
    "eligibility for a forward test; never an automatic promotion.",
    "SURVIVORSHIP GUARD: keep every eliminated theory in the file with its verdict; never "
    "delete history.",
]


def theory_scan(asset_class: Optional[str], output: Optional[str]) -> int:
    """Print the theory bank for one class (or all) plus the tracker methodology."""
    classes = [asset_class] if asset_class else list(THEORY_BANK)
    out: List[str] = []
    for cls in classes:
        theories = THEORY_BANK.get(cls)
        if theories is None:
            out.append(f"UNMEASURED: no theory bank for {cls}")
            continue
        out.append(f"## {cls} - {len(theories)} theories")
        out.append("| # | theory | rule | test | pass criterion |")
        out.append("|---|---|---|---|---|")
        for i, t in enumerate(theories, 1):
            out.append(f"| {i} | {t['name']} | {t['R']} | {t['T']} | {t['P']} |")
        out.append("")
    out.append("## Paper-trading tracker protocol (hourly, another agent)")
    out.extend(f"- {line}" for line in TRACKER_PROTOCOL)
    out.append("")
    out.append("## Elimination / promotion criteria")
    out.extend(f"- {line}" for line in ELIMINATION_CRITERIA)
    text = "\n".join(out)
    print(text)
    if output:
        with open(output, "w") as fh:
            fh.write(text + "\n")
        print(f"wrote {output}")
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1] if __doc__ else "")
    ap.add_argument("--selftest", action="store_true", help="run the sqlite-fixture selftest")
    ap.add_argument("--db-scan", action="store_true", help="run the read-only MySQL scan")
    ap.add_argument("--include-heavy-backtests", action="store_true",
                    help="also attempt the 32.9M-row bt_backtest_trades rollup (slow)")
    ap.add_argument("--min-distinct-pnl", type=int, default=TEMPLATE_DISTINCT_PNL,
                    help="a pair whose PnL takes <= this many distinct values is a "
                         "template outcome and cannot PASS (default: %(default)s)")
    ap.add_argument("--include-templates", action="store_true",
                    help="keep template-outcome pairs in the top/bottom rankings")
    ap.add_argument("--theories", action="store_true",
                    help="print the per-asset-class theory bank + paper-trading tracker methodology")
    ap.add_argument("--asset-class", default=None,
                    help="limit --theories to one class (crypto, equity, forex, etf, bond, "
                         "futures, commodity, prediction)")
    ap.add_argument("--out", default=None, help="write the --theories text to PATH")
    ap.add_argument("--json", default=None, help="write machine-readable results to PATH")
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest()
    if args.theories:
        return theory_scan(args.asset_class, args.out)
    if args.db_scan:
        return db_scan(args.include_heavy_backtests, args.json,
                       args.min_distinct_pnl, args.include_templates)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
