#!/usr/bin/env python3
"""Day-level event study for the 1h sell-cascade cell (the estimator the trade-level t-stat
is not allowed to use, because events cluster inside cascade days).

Unit of observation = cascade DAY, not trade. For each symbol-day with >=1 non-overlapping
event row we compute
    effect_day = mean(fwd_1h | event rows that day) - mean(fwd_1h | all rows that day)
then pool across symbols (equal weight) and test E[effect_day] = 0 across days with a
stationary block bootstrap over days (block = 8 days, 2000 reps).
"""
import json, sys
import numpy as np
import pandas as pd
sys.path.insert(0, "tools/research")
from forced_flow_orderflow import build_panel, annotate, nonoverlap

SYMS = "BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT,XRPUSDT,DOGEUSDT".split(",")
H, HB = "1h", 12


def main():
    recs = []
    for sym in SYMS:
        df = annotate(build_panel(sym))
        split = int(len(df) * 0.60)
        df = df.assign(period=np.where(np.arange(len(df)) < split, "IS", "OOS"))
        for period in ["IS", "OOS"]:
            sub = df[df["period"] == period]
            ev = nonoverlap(sub, "sell_cascade", HB).dropna(subset=[f"fwd_{H}"])
            days = sub.assign(day=sub.index.date).groupby("day")[f"fwd_{H}"].mean()
            for day, grp in ev.assign(day=ev.index.date).groupby("day"):
                base = days.get(day, np.nan)
                recs.append({"symbol": sym, "period": period, "day": str(day),
                             "n": len(grp),
                             "ev_bp": grp[f"fwd_{H}"].mean() * 1e4,
                             "day_all_bp": base * 1e4,
                             "effect_bp": (grp[f"fwd_{H}"].mean() - base) * 1e4})
    d = pd.DataFrame(recs)
    # pool across symbols per day (equal weight)
    pooled = d.groupby(["period", "day"])["effect_bp"].mean().reset_index()
    out = {"note": "unit = day; effect = event mean minus that day's all-row mean, pooled across symbols"}
    for period in ["IS", "OOS"]:
        x = pooled[pooled["period"] == period]["effect_bp"].to_numpy()
        if len(x) < 5:
            continue
        t = x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))
        rng = np.random.default_rng(3)
        boot = []
        for _ in range(2000):
            idx = np.concatenate([np.arange(s, s + 8) % len(x) for s in rng.integers(0, len(x), len(x) // 8 + 1)])[:len(x)]
            boot.append(x[idx].mean())
        boot = np.array(boot)
        out[period] = {"n_days": int(len(x)), "mean_effect_bp": float(x.mean()),
                       "median_effect_bp": float(np.median(x)),
                       "t": float(t), "hit_rate": float((x > 0).mean()),
                       "boot_ci95": [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))],
                       "boot_p_two_sided": float(2 * min((boot <= 0).mean(), (boot >= 0).mean()))}
    # how many days carry the OOS result
    x = pooled[pooled["period"] == "OOS"]["effect_bp"].sort_values(ascending=False)
    out["oos_top5_days"] = {str(k): round(float(v), 1) for k, v in x.head(5).items()}
    out["oos_sum"] = float(x.sum())
    out["oos_share_top5"] = float(x.head(5).sum() / x.sum()) if x.sum() else np.nan
    with open("research/FORCED_FLOW_DAYLEVEL_2026-11-30.json", "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1)[:2000])


if __name__ == "__main__":
    main()
