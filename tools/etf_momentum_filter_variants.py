#!/usr/bin/env python3
"""ETF momentum variants: hold 42/60/84d x SPY>200dMA filter (cash override).
Compares t/PF/n for top3_mom126_skip21 against base."""
from __future__ import annotations
import json, os, sys, math

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import registry_measure as rm

ETF_UNIVERSE = ["SPY", "QQQ", "GLD", "TLT", "IWM"]
COST = rm.COST["ETF"]
LOOKBACK, SKIP, TOPN = 126, 21, 3

def frames_ok(syms):
    f = {s: rm.frame(s) for s in syms}
    return {s: d for s, d in f.items() if d is not None and len(d) > 250}

def stock5(syms, lookback, skip, topn, hold_days, rebalance_hold, spy_filter):
    frames = frames_ok(syms)
    cal = frames.get("SPY")
    if cal is None:
        return []
    r = {}
    for s, d in frames.items():
        r[s] = d["close"].pct_change(lookback).shift(skip)
    R = rm.pd.DataFrame(r).dropna()
    # SPY 200dMA series
    spy_ma = frames["SPY"]["close"].rolling(200).mean()
    out = []
    for i in range(0, len(cal) - hold_days - 2, rebalance_hold):
        pos = R.index.searchsorted(cal.index[i]) - 1
        if pos < 0:
            continue
        # market filter: SPY close > SPY 200dMA at decision bar -> else cash (skip)
        if spy_filter:
            bar = cal.index[i]
            spy_close = frames["SPY"]["close"].asof(bar)
            spy_ma_v = spy_ma.asof(bar)
            if spy_ma_v != spy_ma_v or spy_close < spy_ma_v:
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

def metrics(trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    if n == 0:
        return {"n": 0}
    mean = sum(nets) / n
    sd = (sum((x - mean) ** 2 for x in nets) / (n - 1)) ** 0.5 if n > 1 else 0.0
    t = mean / (sd / math.sqrt(n)) if sd else None
    gains = sum(x for x in nets if x > 0)
    losses = abs(sum(x for x in nets if x <= 0))
    eq, peak, mdd = 1.0, 1.0, 0.0
    for x in nets:
        eq *= 1 + x / 100.0
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "pf": round(gains / losses, 2) if losses else None,
            "win_pct": round(100.0 * sum(1 for x in nets if x > 0) / n, 1),
            "compounded_pct": round((eq - 1) * 100, 1),
            "max_dd_pct": round(mdd * 100, 1)}

def main():
    results = {}
    for hold in (42, 60, 84):
        for filt in (False, True):
            trades = stock5(ETF_UNIVERSE, LOOKBACK, SKIP, TOPN, hold, hold, filt)
            m = metrics(trades)
            m["hold"] = hold
            m["spy_filter"] = filt
            key = f"hold{hold}_filt{filt}"
            results[key] = m
            print(key, json.dumps(m))
    path = "research/theory_lab/etf_momentum_filter_variants.json"
    with open(path, "w") as f:
        json.dump(results, f, indent=2)
    print("saved", path)

if __name__ == "__main__":
    main()
