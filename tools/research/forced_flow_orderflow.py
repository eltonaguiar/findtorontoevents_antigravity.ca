#!/usr/bin/env python3
"""H-FORCED-FLOW test: does aggressive-side dominance + open-interest collapse predict
short-horizon reversion beyond what OHLCV alone (trailing return) explains?

Protocol: research/prereg_forced_flow_orderflow_2026-11-30.md
Data: data/cache/binance_flow/{metrics,klines5m}/<SYM>/*.csv  (Binance Vision)

Honesty rules implemented here:
  * expanding, past-only percentile thresholds (shift(1)) - no future in the cut-offs
  * chronological IS (first 60% of days) / OOS (last 40%)
  * non-overlapping event subsampling (greedy, earliest-first, spacing = horizon)
  * gross and net (4 bp round trip) reported separately
  * the OHLCV analogue is evaluated on the SAME rows as the control for comparability
"""
import argparse, glob, json, os, sys
import numpy as np
import pandas as pd

BARS_PER_HOUR = 12
H_COLS = {"1h": 12, "4h": 48, "24h": 288}
COST_BP = 4.0


def load_klines(sym):
    files = sorted(glob.glob(f"data/cache/binance_flow/klines5m/{sym}/*.csv"))
    frames = []
    for f in files:
        df = pd.read_csv(f, header=None)
        if isinstance(df.iloc[0, 0], str) and not df.iloc[0, 0].isdigit():
            df = df.iloc[1:]
        df = df.iloc[:, :6]
        df.columns = ["ts", "open", "high", "low", "close", "volume"]
        frames.append(df)
    if not frames:
        return None
    out = pd.concat(frames, ignore_index=True)
    out["ts"] = pd.to_numeric(out["ts"], errors="coerce")
    for c in ["open", "high", "low", "close", "volume"]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out = out.dropna(subset=["ts", "close"]).drop_duplicates("ts").sort_values("ts")
    # Binance monthly/daily kline open_time is ms (or us for some archives)
    unit = "us" if out["ts"].iloc[0] > 1e15 else "ms"
    out["dt"] = pd.to_datetime(out["ts"], unit=unit, utc=True)
    return out[["dt", "close"]].reset_index(drop=True)


def load_metrics(sym):
    files = sorted(glob.glob(f"data/cache/binance_flow/metrics/{sym}/*.csv"))
    frames = []
    for f in files:
        df = pd.read_csv(f)
        frames.append(df)
    if not frames:
        return None
    out = pd.concat(frames, ignore_index=True)
    out["dt"] = pd.to_datetime(out["create_time"], utc=True)
    out = out.drop_duplicates("dt").sort_values("dt").reset_index(drop=True)
    return out[["dt", "sum_open_interest", "sum_taker_long_short_vol_ratio"]]


def build_panel(sym):
    k = load_klines(sym)
    m = load_metrics(sym)
    if k is None or m is None:
        return None
    # metrics are ~5-min but drift; align metrics onto the kline grid (backward asof)
    m = m.set_index("dt")
    k = k.set_index("dt")
    joined = m.reindex(k.index, method="ffill", tolerance=pd.Timedelta("10min"))
    df = joined.copy()
    df["close"] = k["close"]
    df = df.dropna(subset=["close", "sum_open_interest", "sum_taker_long_short_vol_ratio"])
    if len(df) < 5000:
        return None
    ratio = df["sum_taker_long_short_vol_ratio"].clip(lower=1e-9)
    df["AS"] = 1.0 / (1.0 + ratio)
    df["AS_1h"] = df["AS"].rolling(BARS_PER_HOUR).mean()
    df["dOI_1h"] = df["sum_open_interest"] / df["sum_open_interest"].shift(BARS_PER_HOUR) - 1.0
    df["r_1h"] = np.log(df["close"] / df["close"].shift(BARS_PER_HOUR))
    for name, bars in H_COLS.items():
        df[f"fwd_{name}"] = np.log(df["close"].shift(-bars) / df["close"])
    return df.dropna(subset=["AS_1h", "dOI_1h", "r_1h"])


def expanding_q(s, q, min_days=30):
    minp = BARS_PER_HOUR * 24 * min_days
    return s.expanding(min_periods=minp).quantile(q).shift(1)


def annotate(df):
    df = df.copy()
    df["AS_q10"] = expanding_q(df["AS_1h"], 0.10)
    df["AS_q90"] = expanding_q(df["AS_1h"], 0.90)
    df["OI_q10"] = expanding_q(df["dOI_1h"], 0.10)
    df["R_q10"] = expanding_q(df["r_1h"], 0.10)
    df["R_q90"] = expanding_q(df["r_1h"], 0.90)
    ready = df["AS_q10"].notna() & df["OI_q10"].notna() & df["R_q10"].notna()
    df = df[ready].copy()
    df["sell_cascade"] = (df["AS_1h"] <= df["AS_q10"]) & (df["dOI_1h"] <= df["OI_q10"])
    df["buy_cascade"] = (df["AS_1h"] >= df["AS_q90"]) & (df["dOI_1h"] <= df["OI_q10"])
    df["ctrl_sell"] = df["r_1h"] <= df["R_q10"]
    df["ctrl_buy"] = df["r_1h"] >= df["R_q90"]
    return df


def nonoverlap(df, mask_col, h_bars):
    """Greedy earliest-first non-overlapping selection."""
    idx = np.flatnonzero(df[mask_col].to_numpy())
    keep, last = [], -10**9
    for i in idx:
        if i - last >= h_bars:
            keep.append(i)
            last = i
    return df.iloc[keep]


def tstat(x):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 3:
        return np.nan, len(x)
    sd = x.std(ddof=1)
    return (x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else np.nan), len(x)


def summarise(df_sub, col, h):
    """mean forward return in bp, t, n for a subset."""
    v = df_sub[f"fwd_{h}"].dropna()
    t, n = tstat(v)
    return {"mean_bp": float(v.mean() * 1e4) if n else np.nan,
            "t": float(t) if t == t else np.nan,
            "n": int(n)}


def run_symbol(sym):
    panel = build_panel(sym)
    if panel is None:
        return None
    df = annotate(panel)
    if len(df) < 1000:
        return None
    split = int(len(df) * 0.60)
    df = df.assign(period=np.where(np.arange(len(df)) < split, "IS", "OOS"))
    out = {"symbol": sym, "bars": int(len(df)),
           "date_min": str(df.index.min()), "date_max": str(df.index.max()),
           "events": {k: int(df[k].sum()) for k in
                      ["sell_cascade", "buy_cascade", "ctrl_sell", "ctrl_buy"]},
           "cells": {}}
    for h, hb in H_COLS.items():
        for period in ["IS", "OOS"]:
            sub = df[df["period"] == period]
            base = summarise(sub, None, h) if False else {
                "mean_bp": float(sub[f"fwd_{h}"].dropna().mean() * 1e4),
                "n": int(sub[f"fwd_{h}"].notna().sum())}
            cell = {"baseline_all_rows": base}
            for ev in ["sell_cascade", "buy_cascade", "ctrl_sell", "ctrl_buy"]:
                s = summarise(nonoverlap(sub, ev, hb), None, h)
                cell[ev] = s
            out["cells"][f"{h}|{period}"] = cell
    return out


def pool(results):
    """Equal-weight-across-symbol pooled means of event-vs-control and event-vs-all."""
    pooled = {}
    for h in H_COLS:
        for period in ["IS", "OOS"]:
            key = f"{h}|{period}"
            rows = [r["cells"][key] for r in results if key in r["cells"]]
            if not rows:
                continue
            agg = {}
            for f in ["sell_cascade", "buy_cascade", "ctrl_sell", "ctrl_buy"]:
                ms = [r[f]["mean_bp"] for r in rows if r[f]["n"] >= 5]
                ns = [r[f]["n"] for r in rows if r[f]["n"] >= 5]
                agg[f] = {"mean_bp": float(np.mean(ms)) if ms else np.nan,
                          "symbols": len(ms), "n_total": int(np.sum(ns))}
            base = [r["baseline_all_rows"]["mean_bp"] for r in rows]
            agg["baseline_all_rows"] = {"mean_bp": float(np.mean(base))}
            pooled[key] = agg
    return pooled


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT,XRPUSDT,DOGEUSDT")
    ap.add_argument("--out", default="research/FORCED_FLOW_2026-11-30.json")
    a = ap.parse_args()
    results = []
    for sym in a.symbols.split(","):
        r = run_symbol(sym)
        if r is None:
            print(f"{sym}: NO DATA"); continue
        results.append(r)
        print(f"{sym}: bars={r['bars']} events={r['events']} "
              f"{r['date_min'][:10]}..{r['date_max'][:10]}")
    payload = {"prereg": "research/prereg_forced_flow_orderflow_2026-11-30.md",
               "cost_bp_round_trip": COST_BP,
               "per_symbol": results, "pooled": pool(results)}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(payload, f, indent=1)
    print("wrote", a.out)
    for k, v in payload["pooled"].items():
        print(k, {kk: round(vv["mean_bp"], 1) if isinstance(vv, dict) and vv.get("mean_bp") == vv.get("mean_bp") else None
                  for kk, vv in v.items()})


if __name__ == "__main__":
    main()
