#!/usr/bin/env python3
"""IT-25 — order-book imbalance with the CORRECT sign, at every bucket ±1…±5 %.

Binance's data dictionary: negative `percentage` = bid side (below mid), positive = ask side.
The earlier orderbook_imbalance.py computed (ask@1 % − bid@1 %) — inverted. This run fixes the
sign and adds the deeper buckets, an outer-band (2–5 %) imbalance, and a book-slope measure.

Bands reported frozen by binance-public-data issue #496 are detected per day (a band with few
distinct values in a day is frozen that day) and those days are dropped.

Writes research/OBI_DEEP_BUCKETS_2026-11-30.json
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

SYMS = ["BTCUSDT", "ETHUSDT"]
HORIZONS = {"5m": 1, "15m": 3, "30m": 6, "60m": 12}
MIN_DISTINCT = 500
COST_BP = 4.0


def load_depth(sym: str) -> pd.DataFrame:
    frames = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/bookDepth/{sym}/*.csv")):
        d = pd.read_csv(f)
        d["band"] = d["percentage"].astype(float).round(2)
        # drop snapshots where any band is frozen for the day (issue #496)
        counts = d.groupby("band")["notional"].nunique()
        bad = {b for b, c in counts.items() if c < MIN_DISTINCT}
        if bad:
            d = d[~d["band"].isin(bad)]
        d["dt"] = pd.to_datetime(d["timestamp"], utc=True)
        frames.append(d[["dt", "band", "notional"]])
    d = pd.concat(frames, ignore_index=True)
    return d.pivot_table(index="dt", columns="band", values="notional", aggfunc="mean").sort_index()


def load_close(sym: str) -> pd.Series:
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
    k["close"] = pd.to_numeric(k["close"], errors="coerce")
    k = k.dropna().drop_duplicates("ts").sort_values("ts")
    unit = "us" if k["ts"].iloc[0] > 1e15 else "ms"
    k["dt"] = pd.to_datetime(k["ts"], unit=unit, utc=True)
    return k.set_index("dt")["close"]


def main() -> int:
    out = {"prereg": "research/prereg_it23_30_2026-11-30.md", "cost_bp": COST_BP,
           "sign_convention": "bid = negative percentage; OBI = (bid - ask)/(bid + ask)", "symbols": {}}
    for sym in SYMS:
        piv = load_depth(sym)
        close = load_close(sym)
        sig = pd.DataFrame(index=piv.index)
        for b in (1.0, 2.0, 3.0, 4.0, 5.0):
            bid, ask = piv.get(-b), piv.get(b)
            sig[f"obi{b:g}"] = (bid - ask) / (bid + ask)
        bid_out = piv[[c for c in piv.columns if -5 <= c <= -2]].sum(axis=1)
        ask_out = piv[[c for c in piv.columns if 2 <= c <= 5]].sum(axis=1)
        sig["outer"] = (bid_out - ask_out) / (bid_out + ask_out)
        sig["slope"] = ((piv.get(-5.0) / piv.get(-1.0)) / (piv.get(5.0) / piv.get(1.0)))
        sig5 = sig.resample("5min").mean().dropna(how="all")
        c5 = close.resample("5min").last().dropna()
        df = pd.DataFrame({"close": c5}).join(sig5, how="inner").dropna(subset=["close"])
        for hn, hb in HORIZONS.items():
            df[f"fwd_{hn}"] = np.log(df["close"].shift(-hb) / df["close"])
        res = {"n_bins": int(len(df)), "period": [str(df.index.min()), str(df.index.max())],
               "bands_present": sorted(float(c) for c in piv.columns), "cells": {}}
        split = int(len(df) * 0.60)
        for col in [c for c in sig5.columns]:
            for hn in HORIZONS:
                sub = df.dropna(subset=[f"fwd_{hn}", col])
                if len(sub) < 400:
                    continue
                for period, sl in (("IS", slice(0, split)), ("OOS", slice(split, None))):
                    s = sub.iloc[sl]
                    if len(s) < 200:
                        continue
                    ic, p = spearmanr(s[col], s[f"fwd_{hn}"])
                    qhi, qlo = s[col].quantile(0.8), s[col].quantile(0.2)
                    ln = s.loc[s[col] >= qhi, f"fwd_{hn}"]
                    sh = s.loc[s[col] <= qlo, f"fwd_{hn}"]
                    ls = float((ln.mean() - sh.mean()) * 1e4)
                    res["cells"][f"{col}|{hn}|{period}"] = {
                        "ic": float(ic), "ic_p": float(p), "n": int(len(s)),
                        "ls_bp_gross": ls, "ls_bp_net": ls - COST_BP,
                        "acc": float(((s[col] > 0) == (s[f"fwd_{hn}"] > 0)).mean()),
                        "base": float((s[f"fwd_{hn}"] > 0).mean())}
        out["symbols"][sym] = res
        print(f"\n{sym} bins={len(df)} bands={res['bands_present']}")
        for k, v in res["cells"].items():
            if k.endswith("|OOS"):
                print(f"  {k:22s} IC={v['ic']:+.4f} p={v['ic_p']:.3f} acc={v['acc']:.3f} "
                      f"base={v['base']:.3f} LS={v['ls_bp_gross']:+6.1f} net={v['ls_bp_net']:+6.1f}")
    with open("research/OBI_DEEP_BUCKETS_2026-11-30.json", "w") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote research/OBI_DEEP_BUCKETS_2026-11-30.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
