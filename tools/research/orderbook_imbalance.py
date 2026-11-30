#!/usr/bin/env python3
"""Order-book imbalance (OBI) test on real Binance depth snapshots (BTC/ETH).

Depth files are percentage buckets (-5..+5 % from mid). OBI here:
    OBI = (notional_bid@1% - notional_ask@1%) / (notional_bid@1% + notional_ask@1%)
averaged over 5-minute bins, then tested against forward mid-price returns at
5m / 15m / 30m / 60m: Spearman IC, sign-accuracy vs the base rate, and a chronological
OOS split. This is the "book side" of the forced-flow story; exploratory per the prereg.
"""
import glob, json
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

SYMS = ["BTCUSDT", "ETHUSDT"]
HORIZONS = {"5m": 1, "15m": 3, "30m": 6, "60m": 12}


def load_depth(sym):
    frames = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/bookDepth/{sym}/*.csv")):
        df = pd.read_csv(f)
        frames.append(df)
    d = pd.concat(frames, ignore_index=True)
    d["dt"] = pd.to_datetime(d["timestamp"], utc=True)
    d = d[~d["percentage"].isin([0.0])]
    piv = d.pivot_table(index="dt", columns="percentage", values="notional", aggfunc="mean")
    return piv.sort_index()


def load_close(sym):
    frames = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/klines5m/{sym}/*.csv")):
        df = pd.read_csv(f, header=None)
        if isinstance(df.iloc[0, 0], str) and not df.iloc[0, 0].isdigit():
            df = df.iloc[1:]
        df = df.iloc[:, :5]
        df.columns = ["ts", "open", "high", "low", "close"]
        frames.append(df)
    k = pd.concat(frames, ignore_index=True)
    k["ts"] = pd.to_numeric(k["ts"], errors="coerce")
    for c in ["close"]:
        k[c] = pd.to_numeric(k[c], errors="coerce")
    k = k.dropna().drop_duplicates("ts").sort_values("ts")
    unit = "us" if k["ts"].iloc[0] > 1e15 else "ms"
    k["dt"] = pd.to_datetime(k["ts"], unit=unit, utc=True)
    return k.set_index("dt")["close"]


def main():
    out = {}
    for sym in SYMS:
        piv = load_depth(sym)
        close = load_close(sym)
        # 5-min bins
        obi = (piv.get(1.0) - piv.get(-1.0)) / (piv.get(1.0) + piv.get(-1.0))
        obi5 = obi.resample("5min").mean().dropna()
        c5 = close.resample("5min").last().dropna()
        df = pd.DataFrame({"obi": obi5, "close": c5}).dropna()
        if len(df) < 500:
            out[sym] = {"error": "insufficient overlap", "n": int(len(df))}
            continue
        for hname, hb in HORIZONS.items():
            df[f"fwd_{hname}"] = np.log(df["close"].shift(-hb) / df["close"])
        res = {"n_bins": int(len(df)), "period": [str(df.index.min()), str(df.index.max())],
               "cells": {}}
        split = int(len(df) * 0.60)
        for hname in HORIZONS:
            sub = df.dropna(subset=[f"fwd_{hname}"])
            for period, sl in [("IS", slice(0, split)), ("OOS", slice(split, None))]:
                s = sub.iloc[sl]
                if len(s) < 200:
                    continue
                ic, p = spearmanr(s["obi"], s[f"fwd_{hname}"])
                acc = float(((s["obi"] > 0) == (s[f"fwd_{hname}"] > 0)).mean())
                base = float((s[f"fwd_{hname}"] > 0).mean())
                # rule: long when OBI extreme positive, short when extreme negative
                q_hi, q_lo = s["obi"].quantile(0.8), s["obi"].quantile(0.2)
                long_r = s.loc[s["obi"] >= q_hi, f"fwd_{hname}"]
                short_r = s.loc[s["obi"] <= q_lo, f"fwd_{hname}"]
                ls_bp = float((long_r.mean() - short_r.mean()) * 1e4) if len(long_r) and len(short_r) else np.nan
                res["cells"][f"{hname}|{period}"] = {
                    "ic": float(ic), "ic_p": float(p), "acc": acc, "base": base,
                    "n_long": int(len(long_r)), "long_bp": float(long_r.mean() * 1e4),
                    "n_short": int(len(short_r)), "short_bp": float(short_r.mean() * 1e4),
                    "ls_bp_gross": ls_bp, "ls_bp_net": ls_bp - 4.0 if ls_bp == ls_bp else np.nan}
        out[sym] = res
        print(sym, res.get("n_bins"), res.get("period"))
        for k, v in res["cells"].items():
            print(f"  {k:9s} IC={v['ic']:+.4f} p={v['ic_p']:.3f} acc={v['acc']:.3f} "
                  f"base={v['base']:.3f} LS={v['ls_bp_gross']:+7.1f} net={v['ls_bp_net']:+7.1f}")
    with open("research/ORDERBOOK_IMBALANCE_2026-11-30.json", "w") as f:
        json.dump(out, f, indent=1)
    print("wrote research/ORDERBOOK_IMBALANCE_2026-11-30.json")


if __name__ == "__main__":
    main()
