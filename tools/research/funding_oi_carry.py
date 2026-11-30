#!/usr/bin/env python3
"""IT-23 — funding × open-interest-sign carry on the crypto cross-section.

Registered in research/prereg_it23_30_2026-11-30.md, with one honesty note added before the run:
a 6-name cross-section cannot support quintiles, so the registered ranking is terciles (2 names
per leg). Funding rate is summed over the last 3 prints (one day); OI is the last 5-min
`sum_open_interest` of each UTC day.

score = z_f * sign(dOI_10d)
  - z_f = (funding_1d - 60d median) / MAD, expanding past-only
  - dOI_10d = OI_t / OI_{t-10} - 1
Long bottom third of score, short top third, 3-day non-overlapping cohorts, 4 bp round trip.

Writes research/FUNDING_OI_CARRY_2026-11-30.json
"""
from __future__ import annotations

import glob
import json

import numpy as np
import pandas as pd

SYMS = "BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT,XRPUSDT,DOGEUSDT".split(",")
HOLD = 3
COST_BP = 4.0


def daily_close(sym: str) -> pd.Series:
    frames = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/klines5m/{sym}/*.csv")):
        df = pd.read_csv(f, header=None)
        if isinstance(df.iloc[0, 0], str) and not df.iloc[0, 0].isdigit():
            df = df.iloc[1:]
        df = df.iloc[:, :5]
        df.columns = ["ts", "o", "h", "l", "close"]
        frames.append(df)
    k = pd.concat(frames, ignore_index=True)
    k["ts"] = pd.to_numeric(k["ts"], errors="coerce")
    k["close"] = pd.to_numeric(k["close"], errors="coerce")
    k = k.dropna().drop_duplicates("ts").sort_values("ts")
    unit = "us" if k["ts"].iloc[0] > 1e15 else "ms"
    k["dt"] = pd.to_datetime(k["ts"], unit=unit, utc=True)
    return k.set_index("dt")["close"].resample("1D").last().dropna()


def daily_oi(sym: str) -> pd.Series:
    frames = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/metrics/{sym}/*.csv")):
        d = pd.read_csv(f, usecols=["create_time", "sum_open_interest"])
        frames.append(d)
    m = pd.concat(frames, ignore_index=True)
    m["dt"] = pd.to_datetime(m["create_time"], utc=True)
    m["sum_open_interest"] = pd.to_numeric(m["sum_open_interest"], errors="coerce")
    m = m.dropna().drop_duplicates("dt").sort_values("dt")
    return m.set_index("dt")["sum_open_interest"].resample("1D").last().dropna()


def daily_funding(sym: str) -> pd.Series:
    f = f"data/cache/funding/{sym}_funding.csv"
    d = pd.read_csv(f)
    d["dt"] = pd.to_datetime(pd.to_numeric(d["timestamp"], errors="coerce"), unit="ms", utc=True)
    d["fundingRate"] = pd.to_numeric(d["fundingRate"], errors="coerce")
    d = d.dropna().drop_duplicates("dt").sort_values("dt")
    return d.set_index("dt")["fundingRate"].resample("1D").sum(min_count=1)


def build(sym: str) -> pd.DataFrame:
    c, oi, fr = daily_close(sym), daily_oi(sym), daily_funding(sym)
    df = pd.DataFrame({"close": c}).join(oi.rename("oi"), how="inner").join(fr.rename("f"), how="outer")
    df["f"] = df["f"].ffill()
    df = df.dropna(subset=["close"])
    df["z_f"] = (df["f"] - df["f"].rolling(60, min_periods=30).median()) / (
        (df["f"] - df["f"].rolling(60, min_periods=30).median()).abs()
        .rolling(60, min_periods=30).median().replace(0, np.nan))
    df["dOI_10d"] = df["oi"] / df["oi"].shift(10) - 1.0
    df["score"] = df["z_f"] * np.sign(df["dOI_10d"])
    df["fwd"] = np.log(df["close"].shift(-HOLD) / df["close"])
    return df.replace([np.inf, -np.inf], np.nan)


def nw_t(x: np.ndarray, lags: int = 2) -> float:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 5:
        return float("nan")
    mu = x.mean()
    e = x - mu
    var = (e @ e) / n
    for l in range(1, lags + 1):
        var += 2 * (1 - l / (lags + 1)) * (e[l:] @ e[:-l]) / n
    return float(mu / np.sqrt(var / n))


def main() -> int:
    panels = {s: build(s) for s in SYMS}
    idx = sorted(set().union(*[set(p.index) for p in panels.values()]))
    rows = []
    for i in range(0, len(idx) - HOLD, HOLD):
        day = idx[i]
        cs = []
        for s, p in panels.items():
            if day not in p.index:
                continue
            r = p.loc[day]
            if pd.isna(r["score"]) or pd.isna(r["fwd"]) or pd.isna(r["dOI_10d"]):
                continue
            cs.append((s, r["score"], r["fwd"], r["z_f"], r["dOI_10d"]))
        if len(cs) < 6:
            continue
        cs.sort(key=lambda t: t[1])
        k = max(1, len(cs) // 3)
        lo = np.mean([c[2] for c in cs[:k]])
        hi = np.mean([c[2] for c in cs[-k:]])
        rows.append({"date": str(day.date()), "n": len(cs), "long": [c[0] for c in cs[:k]],
                     "short": [c[0] for c in cs[-k:]], "ls_bp": float((lo - hi) * 1e4),
                     "gross_long_bp": float(lo * 1e4), "gross_short_bp": float(hi * 1e4)})
    d = pd.DataFrame(rows)
    out = {"prereg": "research/prereg_it23_30_2026-11-30.md", "symbols": SYMS,
           "hold_days": HOLD, "cost_bp": COST_BP, "n_cohorts": int(len(d)),
           "window": [d["date"].iloc[0], d["date"].iloc[-1]] if len(d) else None}
    if len(d) >= 10:
        split = int(len(d) * 0.60)
        for period, sl in (("IS", slice(0, split)), ("OOS", slice(split, None))):
            x = d.iloc[sl]["ls_bp"].to_numpy()
            out[period] = {"n": int(len(x)), "mean_ls_bp": float(x.mean()),
                           "net_bp": float(x.mean() - COST_BP), "nw_t": nw_t(x),
                           "hit_rate": float((x > 0).mean()),
                           "cum_bp": float(x.sum())}
            print(f"{period}: n={len(x)} LS={x.mean():+.2f} bp net={x.mean()-COST_BP:+.2f} "
                  f"NW t={nw_t(x):+.2f} hit={(x>0).mean():.2f}")
    else:
        out["verdict"] = "INCONCLUSIVE"
    o = out.get("OOS", {})
    out["verdict"] = ("INCONCLUSIVE" if o.get("n", 0) < 5 else
                      "CONFIRMED" if o.get("nw_t", 0) >= 2 and o.get("net_bp", 0) >= 4
                      else "REFUTED")
    out["verdict_note"] = ("net bar is 4 bp per 3-day trade, per the sealed prereg"
                           if out["verdict"] == "REFUTED" else "")
    out["cohort_preview"] = d.head(5).to_dict("records") if len(d) else []
    with open("research/FUNDING_OI_CARRY_2026-11-30.json", "w") as fh:
        json.dump(out, fh, indent=1)
    print("verdict:", out["verdict"], "| wrote research/FUNDING_OI_CARRY_2026-11-30.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
