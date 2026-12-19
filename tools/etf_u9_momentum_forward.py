#!/usr/bin/env python3
"""etf_u9_momentum_forward.py — execution half of pre-registration H-324.

Doc: docs/preregistration/ETF_U9_MOMENTUM_FORWARD_2026-12-21.md

Frozen rule (registered 2026-12-19, before the first forward session):
  Universe   : 9 liquid ETFs (SPY, QQQ, IWM, GLD, TLT, HYG, LQD, IEF, SHY)
  Signal     : 252-session total return (Yahoo Adj Close) on the decision close
  Selection  : long the top 3 equal weight
  Hold       : 63 trading sessions, no skip, no stop, no target
  Cost       : 12 bps round trip charged on the first session of the holding period
  Decision   : close of 2026-12-18 (last completed session before the clock starts)
  Clock      : sessions 2026-12-21 .. 2027-03-23 (63 US trading sessions)
  Benchmark  : equal-weight total return of the same 9 ETFs over the same sessions

The only verdicts this tool can return are KILL, SURVIVE and INSUFFICIENT.
It has no PROMOTE path. One 63-session window can refute the lead. It cannot prove it.

Usage:
  python3 tools/etf_u9_momentum_forward.py --screen --as-of 2026-12-18 \
      --out state/h324/entries_2026-12-18.json
  python3 tools/etf_u9_momentum_forward.py --evaluate \
      --entries state/h324/entries_2026-12-18.json \
      --bars-cache data/cache/hub_scan
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import statistics
import sys

HYPOTHESIS_ID = "H-324"

UNIVERSE = ["SPY", "QQQ", "IWM", "GLD", "TLT", "HYG", "LQD", "IEF", "SHY"]
LOOKBACK_SESSIONS = 252
TOP_N = 3
HOLD_SESSIONS = 63
COST_RT_BP = 12.0

DECISION_DATE = "2026-12-18"
CLOCK_START = "2026-12-21"
CLOCK_END = "2027-03-23"

#: Cumulative net excess return <= 0 kills the lead. A positive result is SURVIVE only:
#: it keeps the lead eligible for a longer forward test. It is never a promotion.
KILL_EXCESS_PCT = 0.0


class ScreenError(RuntimeError):
    """Raised when the screen or evaluation cannot produce an honest result."""


def load_panel(cache_dir, symbols=UNIVERSE):
    """Load daily Adj Close total-return series from the cached hub CSVs."""
    panel = {}
    missing = []
    for sym in symbols:
        path = os.path.join(cache_dir, "%s_1d.csv" % sym)
        if not os.path.exists(path):
            missing.append(sym)
            continue
        prices = {}
        with open(path, newline="") as fh:
            for rec in csv.DictReader(fh):
                dt = (rec.get("Date") or "").strip()[:10]
                adj = rec.get("Adj Close")
                if not dt or adj in (None, ""):
                    continue
                try:
                    prices[dt] = float(adj)
                except ValueError:
                    continue
        if not prices:
            missing.append(sym)
        else:
            panel[sym] = prices
    if missing:
        raise ScreenError("missing or empty Adj Close data for: %s" % ", ".join(missing))
    return panel


def union_dates(panel):
    return sorted({d for prices in panel.values() for d in prices})


def momentum(panel, as_of, lookback=LOOKBACK_SESSIONS, top_n=TOP_N):
    """Rank the universe by trailing total return. Reads no bar after ``as_of``."""
    dates = [d for d in union_dates(panel) if d <= as_of]
    if len(dates) <= lookback:
        raise ScreenError(
            "need more than %d sessions to compute the %d-session momentum as of %s"
            % (lookback, lookback, as_of)
        )
    d_now = dates[-1]
    d_then = dates[-1 - lookback]
    moms = {}
    for sym, prices in panel.items():
        if d_now in prices and d_then in prices and prices[d_then] > 0:
            moms[sym] = prices[d_now] / prices[d_then] - 1.0
    ranked = sorted(moms.items(), key=lambda kv: (-kv[1], kv[0]))
    if len(ranked) < top_n:
        raise ScreenError("only %d candidate(s) have a full %d-session history" % (len(ranked), lookback))
    return {
        "hypothesis_id": HYPOTHESIS_ID,
        "as_of": as_of,
        "decision_date": d_now,
        "lookback_sessions": lookback,
        "top_n": top_n,
        "picks": [s for s, _ in ranked[:top_n]],
        "momentum_pct": {s: round(v * 100.0, 2) for s, v in ranked},
        "n_candidates": len(ranked),
    }


def _session_returns(panel, prev_date, date):
    rets = {}
    for sym, prices in panel.items():
        if prev_date in prices and date in prices and prices[prev_date] > 0:
            rets[sym] = prices[date] / prices[prev_date] - 1.0
    return rets


def session_series(panel, decision_date, hold_sessions=HOLD_SESSIONS):
    """Daily strategy, benchmark and excess returns for the forward clock.

    Returns one row per available session strictly after ``decision_date``, capped at
    ``hold_sessions``. Missing forward bars simply stop the series.
    """
    dates = union_dates(panel)
    if decision_date not in dates:
        raise ScreenError("decision date %s is not in the price panel" % decision_date)
    idx = dates.index(decision_date)
    sessions = dates[idx + 1: idx + 1 + hold_sessions]
    rows = []
    for k, date in enumerate(sessions):
        prev_date = dates[idx + k]
        rets = _session_returns(panel, prev_date, date)
        if not rets:
            break
        bench = sum(rets.values()) / len(rets)
        rows.append({"date": date, "prev_date": prev_date, "asset_returns": rets, "benchmark": bench})
    return rows


def evaluate(entries, panel):
    """Apply the frozen rule to the available forward sessions. No promotion path."""
    picks = list(entries["picks"])
    decision_date = entries["decision_date"]
    hold_sessions = int(entries.get("hold_sessions", HOLD_SESSIONS))
    cost_bp = float(entries.get("cost_rt_bp", COST_RT_BP))

    rows = session_series(panel, decision_date, hold_sessions)
    gross_strat = []
    net_strat = []
    bench = []
    for k, row in enumerate(rows):
        available = [s for s in picks if s in row["asset_returns"]]
        if not available:
            break
        r = sum(row["asset_returns"][s] for s in available) / len(available)
        gross_strat.append(r)
        nr = r - (cost_bp / 10000.0 if k == 0 else 0.0)
        net_strat.append(nr)
        bench.append(row["benchmark"])

    n_sessions = len(net_strat)
    excess = [s - b for s, b in zip(net_strat, bench)]
    cum_strat = 1.0
    cum_bench = 1.0
    for s, b in zip(net_strat, bench):
        cum_strat *= 1.0 + s
        cum_bench *= 1.0 + b
    cum_excess_pct = (cum_strat - cum_bench) * 100.0

    if n_sessions < hold_sessions:
        status = "INSUFFICIENT"
        reason = "only %d/%d forward sessions are available" % (n_sessions, hold_sessions)
    elif cum_excess_pct <= KILL_EXCESS_PCT:
        status = "KILL"
        reason = "net cumulative excess %.2f%% <= %.2f%%" % (cum_excess_pct, KILL_EXCESS_PCT)
    else:
        status = "SURVIVE"
        reason = (
            "net cumulative excess %.2f%% > %.2f%%; SURVIVE only — this window cannot "
            "confirm an edge and is not a promotion" % (cum_excess_pct, KILL_EXCESS_PCT)
        )

    t_excess = None
    if n_sessions > 1:
        s = statistics.stdev(excess)
        if s > 0:
            t_excess = round(statistics.fmean(excess) / (s / math.sqrt(n_sessions)), 3)

    return {
        "hypothesis_id": entries.get("hypothesis_id", HYPOTHESIS_ID),
        "decision_date": decision_date,
        "picks": picks,
        "hold_sessions": hold_sessions,
        "cost_rt_bp": cost_bp,
        "n_sessions": n_sessions,
        "first_session": rows[0]["date"] if rows else None,
        "last_session": rows[-1]["date"] if rows else None,
        "cumulative_strategy_pct": round((cum_strat - 1.0) * 100.0, 4),
        "cumulative_benchmark_pct": round((cum_bench - 1.0) * 100.0, 4),
        "cumulative_excess_pct": round(cum_excess_pct, 4),
        "t_daily_excess": t_excess,
        "status": status,
        "reason": reason,
        "gate": {
            "clock_start": CLOCK_START,
            "clock_end": CLOCK_END,
            "kill_excess_pct": KILL_EXCESS_PCT,
            "promotable": False,
        },
    }


def _write_json(path, obj):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w") as fh:
        json.dump(obj, fh, indent=2)
        fh.write("\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="H-324 ETF U9 momentum forward paper test")
    ap.add_argument("--screen", action="store_true", help="rank the universe as of --as-of")
    ap.add_argument("--as-of", default=DECISION_DATE)
    ap.add_argument("--evaluate", action="store_true", help="evaluate the frozen entries")
    ap.add_argument("--entries", default="state/h324/entries_2026-12-18.json")
    ap.add_argument("--bars-cache", default="data/cache/hub_scan")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    if not args.screen and not args.evaluate:
        ap.print_help()
        return 2

    panel = load_panel(args.bars_cache)
    if args.screen:
        out = momentum(panel, args.as_of)
        out["registered_at"] = "2026-12-19"
        out["clock_start"] = CLOCK_START
        out["clock_end"] = CLOCK_END
        out["hold_sessions"] = HOLD_SESSIONS
        out["cost_rt_bp"] = COST_RT_BP
        out["source"] = "data/cache/hub_scan/*_1d.csv Adj Close (total return)"
        if args.out:
            _write_json(args.out, out)
        print(json.dumps(out, indent=2))
        return 0

    with open(args.entries) as fh:
        entries = json.load(fh)
    out = evaluate(entries, panel)
    if args.out:
        _write_json(args.out, out)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
