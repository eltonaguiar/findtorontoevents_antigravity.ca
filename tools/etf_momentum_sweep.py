#!/usr/bin/env python3
"""Variation sweep for the strongest registry ETF rules (ET-01 dual momentum, ET-02 sector
momentum). Looks for a parameterisation that keeps the edge with more trades and a
higher t-stat, then writes the best variants as hub submissions.

  python3 tools/etf_momentum_sweep.py
PAPER ONLY.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import registry_measure as rm  # noqa: E402

ETF_UNIVERSE = ["SPY", "QQQ", "GLD", "TLT", "IWM"]
COST = rm.COST["ETF"]


def frames_ok(syms):
    f = {s: rm.frame(s) for s in syms}
    return {s: d for s, d in f.items() if d is not None and len(d) > 250}


def topn_momentum(syms, lookback, skip, topn, hold_days, rebalance_hold):
    """Monthly (or every `rebalance_hold` bars) hold the top-N by `lookback`-bar return,
    skipping the last `skip` bars. Each month buys an equal slice: topn positions."""
    frames = frames_ok(syms)
    cal = frames.get("SPY")
    if cal is None:
        return []
    r = {}
    for s, d in frames.items():
        r[s] = d["close"].pct_change(lookback).shift(skip)
    R = rm.pd.DataFrame(r).dropna()
    out = []
    for i in range(0, len(cal) - hold_days - 2, rebalance_hold):
        pos = R.index.searchsorted(cal.index[i]) - 1
        if pos < 0:
            continue
        top = R.iloc[pos].nlargest(topn).index
        for s in top:
            df = frames[s]
            p = df.index.searchsorted(cal.index[i])
            if p >= len(df) - hold_days - 1:
                continue
            out.append(rm.mk(s, "LONG", p, df["open"].iloc[p], p + hold_days,
                             df["open"].iloc[p + hold_days], "REBALANCE", df, COST))
    return out


def dual_momentum(syms, risky, lookback, hold_days, rebalance_hold, cash="SHY"):
    frames = frames_ok(syms + [cash])
    cal = frames.get("SPY")
    if cal is None:
        return []
    R = rm.pd.DataFrame({s: frames[s]["close"].pct_change(lookback) for s in risky + [cash]}).dropna()
    out = []
    for i in range(0, len(cal) - hold_days - 2, rebalance_hold):
        pos = R.index.searchsorted(cal.index[i]) - 1
        if pos < 0:
            continue
        row = R.iloc[pos]
        best = row[risky].idxmax()
        pick = best if row[best] > row[cash] else cash
        df = frames[pick]
        p = df.index.searchsorted(cal.index[i])
        if p >= len(df) - hold_days - 1:
            continue
        out.append(rm.mk(pick, "LONG", p, df["open"].iloc[p], p + hold_days,
                         df["open"].iloc[p + hold_days], "REBALANCE", df, COST))
    return out


def report(name, trades, params):
    st = rm.stats(trades)
    return {"name": name, "params": params, "stats": st, "trades": trades}


def main():
    results = []
    # ET-02 style: top-N momentum
    for lookback in (63, 126, 231):
        for skip in (0, 21):
            for topn in (1, 2, 3):
                for hold in (10, 21, 42):
                    trades = topn_momentum(ETF_UNIVERSE, lookback, skip, topn, hold, 21)
                    results.append(report(f"top{topn}_mom{lookback}_skip{skip}_hold{hold}",
                                          trades, dict(lookback=lookback, skip=skip,
                                                       topn=topn, hold=hold)))
    # ET-01 style: dual momentum
    for lookback in (63, 126, 231):
        for hold in (10, 21, 42):
            trades = dual_momentum(["SPY", "TLT", "GLD"], ["SPY", "TLT", "GLD"],
                                   lookback, hold, 21)
            results.append(report(f"dual_mom{lookback}_hold{hold}", trades,
                                  dict(lookback=lookback, hold=hold)))
    ok = [r for r in results if r["stats"]["n"] >= 30 and r["stats"]["t"] is not None]
    ok.sort(key=lambda r: (r["stats"]["t"], r["stats"]["pf"] or 0), reverse=True)
    print(f"{len(results)} variants, {len(ok)} with n>=30\n")
    print("=== TOP 12 (n>=30, by t) ===")
    for i, r in enumerate(ok[:12]):
        s = r["stats"]
        print(f"#{i+1:2d} {r['name']:28s} n={s['n']:4d} mean={s['mean_net_pct']:+8.4f}% "
              f"t={s['t']:6.2f} pf={str(s['pf']):>5s} wr={s['wr']:5.1f}%")
    out = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "engine": "tools/etf_momentum_sweep.py", "tier": "BACKTEST",
           "top": [{k: v for k, v in r.items() if k != "trades"} for r in ok[:20]],
           "best": ok[0]}
    p = os.path.join(ROOT, "research", "theory_lab", "etf_momentum_sweep.json")
    with open(p, "w") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", p)

    # register the best two as hub strategies
    subs = []
    for rank, r in enumerate(ok[:2]):
        s = r["stats"]
        subs.append({
            "id": f"ETF-SWEEP-{rank+1}", "name": r["name"],
            "asset_class": "ETF", "side": "LONG", "status": "OBSERVE",
            "rule": f"monthly rebalance, {r['name']} (params {r['params']})",
            "data_source": "data/cache/hub_scan (daily OHLC panel)",
            "data_kind": "BACKTEST-DAILY",
            "cost_bps_rt": COST, "hold": f"{r['params'].get('hold')}d",
            "required_n": 100, "falsifier": "mean net <= 0 at n>=100, or PF < 0.8 at n>=100",
            "evidence": {"n": s["n"], "mean_net_pct": s["mean_net_pct"], "t": s["t"],
                         "pf": s["pf"],
                         "window": f"{r['trades'][0]['entry_ts']}..{r['trades'][-1]['exit_ts']}",
                         "trades": r["trades"]},
            "code_path": "tools/etf_momentum_sweep.py",
            "source_doc": "research/theory_lab/etf_momentum_sweep.json",
            "bucket": "ETF",
            "last_marked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        })
    sub = {"agent": "buffy", "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "protocol": "strategy-record/v1",
           "notes": "ETF momentum sweep winners (BACKTEST tier)", "strategies": subs}
    sp = os.path.join(ROOT, "docs", "strategy_hub", "submissions", "buffy_etf_sweep.json")
    with open(sp, "w") as fh:
        json.dump(sub, fh, indent=2)
    print("wrote", sp)


if __name__ == "__main__":
    main()
