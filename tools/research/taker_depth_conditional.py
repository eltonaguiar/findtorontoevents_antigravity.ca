#!/usr/bin/env python3
"""IT-28 — taker-flow imbalance conditioned on book thickness (adverse selection).

Registered in research/prereg_it23_30_2026-11-30.md.

Story: thin book + one-sided taker flow = the flow is picking off stale quotes, so fade it;
thick book + one-sided flow = someone informed is absorbing size, so follow it. This is the one
conditional that could rescue the (refuted) raw taker-flow signal.

Data: binance_flow/metrics (taker long/short volume ratio, 5-min) and bookDepth total notional
at ±1 % (bid = negative band; days with frozen inner bands from issue #496 are dropped).
Thickness ranking uses an expanding past-only 33rd / 67th percentile with a 30-day minimum.

Writes research/TAKER_DEPTH_CONDITIONAL_2026-11-30.json
"""
from __future__ import annotations

import glob
import json

import numpy as np
import pandas as pd

SYMS = ["BTCUSDT", "ETHUSDT"]
COST_BP = 4.0
MIN_DISTINCT = 500


def depth_total(sym: str) -> pd.Series:
    frames = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/bookDepth/{sym}/*.csv")):
        d = pd.read_csv(f)
        d["band"] = d["percentage"].astype(float).round(2)
        counts = d.groupby("band")["notional"].nunique()
        bad = {b for b, c in counts.items() if c < MIN_DISTINCT}
        if bad:
            d = d[~d["band"].isin(bad)]
        d = d[d["band"].isin([-1.0, 1.0])]
        d["dt"] = pd.to_datetime(d["timestamp"], utc=True)
        frames.append(d.groupby("dt")["notional"].sum())
    return pd.concat(frames).sort_index().resample("5min").mean()


def panel(sym: str) -> pd.DataFrame:
    frames = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/metrics/{sym}/*.csv")):
        frames.append(pd.read_csv(f))
    m = pd.concat(frames, ignore_index=True)
    m["dt"] = pd.to_datetime(m["create_time"], utc=True)
    m = m.drop_duplicates("dt").sort_values("dt").set_index("dt")
    r = pd.to_numeric(m["sum_taker_long_short_vol_ratio"], errors="coerce").clip(lower=1e-9)
    as_ = 1.0 / (1.0 + r)
    as_1h = as_.rolling(12).mean().resample("5min").last()
    k = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/klines5m/{sym}/*.csv")):
        df = pd.read_csv(f, header=None)
        if isinstance(df.iloc[0, 0], str) and not df.iloc[0, 0].isdigit():
            df = df.iloc[1:]
        df = df.iloc[:, :5]
        df.columns = ["ts", "o", "h", "l", "close"]
        k.append(df)
    kk = pd.concat(k, ignore_index=True)
    kk["ts"] = pd.to_numeric(kk["ts"], errors="coerce")
    kk["close"] = pd.to_numeric(kk["close"], errors="coerce")
    kk = kk.dropna().drop_duplicates("ts").sort_values("ts")
    unit = "us" if kk["ts"].iloc[0] > 1e15 else "ms"
    kk["dt"] = pd.to_datetime(kk["ts"], unit=unit, utc=True)
    close = kk.set_index("dt")["close"].resample("5min").last()
    d = pd.DataFrame({"as_1h": as_1h, "close": close, "depth": depth_total(sym)})
    d = d.dropna(subset=["as_1h", "close", "depth"])
    d["fwd_1h"] = np.log(d["close"].shift(-12) / d["close"])
    minp = 12 * 24 * 30
    d["q33"] = d["depth"].expanding(min_periods=minp).quantile(0.33).shift(1)
    d["q67"] = d["depth"].expanding(min_periods=minp).quantile(0.67).shift(1)
    return d.dropna(subset=["q33", "q67"])


def cell(s: pd.DataFrame) -> dict:
    """Non-overlapping quintile long-short on AS_1h at 1h horizon."""
    s = s.dropna(subset=["fwd_1h"]).iloc[::12]
    if len(s) < 60:
        return {"n": int(len(s)), "note": "too few non-overlapping rows"}
    qhi, qlo = s["as_1h"].quantile(0.8), s["as_1h"].quantile(0.2)
    ln = s.loc[s["as_1h"] >= qhi, "fwd_1h"]
    sh = s.loc[s["as_1h"] <= qlo, "fwd_1h"]
    ls = float((ln.mean() - sh.mean()) * 1e4)
    se = np.sqrt(ln.var(ddof=1) / len(ln) + sh.var(ddof=1) / len(sh))
    return {"n": int(len(s)), "n_long": int(len(ln)), "n_short": int(len(sh)),
            "long_bp": float(ln.mean() * 1e4), "short_bp": float(sh.mean() * 1e4),
            "ls_bp_gross": ls, "ls_bp_net": ls - COST_BP,
            "t": float(ls / (se * 1e4)) if se > 0 else float("nan")}


def main() -> int:
    out = {"prereg": "research/prereg_it23_30_2026-11-30.md", "cost_bp": COST_BP, "symbols": {}}
    for sym in SYMS:
        d = panel(sym)
        split = int(len(d) * 0.60)
        d = d.assign(period=np.where(np.arange(len(d)) < split, "IS", "OOS"))
        res = {"rows": int(len(d)), "window": [str(d.index.min()), str(d.index.max())], "cells": {}}
        for period in ("IS", "OOS"):
            s = d[d["period"] == period]
            res["cells"][f"all|{period}"] = cell(s)
            res["cells"][f"thin|{period}"] = cell(s[s["depth"] <= s["q33"]])
            res["cells"][f"thick|{period}"] = cell(s[s["depth"] >= s["q67"]])
        out["symbols"][sym] = res
        print(f"\n{sym} rows={len(d)} {res['window'][0][:10]}..{res['window'][1][:10]}")
        for k, v in res["cells"].items():
            if "ls_bp_gross" in v:
                print(f"  {k:12s} n={v['n']:5d} LS={v['ls_bp_gross']:+7.1f} "
                      f"net={v['ls_bp_net']:+7.1f} t={v['t']:+5.2f}")
    # registered falsifier: thin/thick must beat the unconditional by >= 4 bp
    verdicts = {}
    for sym, r in out["symbols"].items():
        base = r["cells"].get("all|OOS", {}).get("ls_bp_gross", np.nan)
        thin = r["cells"].get("thin|OOS", {}).get("ls_bp_gross", np.nan)
        thick = r["cells"].get("thick|OOS", {}).get("ls_bp_gross", np.nan)
        best = np.nanmax([thin, thick])
        verdicts[sym] = {"unconditional_ls_bp": base, "thin_ls_bp": thin, "thick_ls_bp": thick,
                         "gain_bp": float(best - base) if base == base and best == best else None,
                         "verdict": "PASS" if base == base and best == best and best - base >= 4
                         else "REFUTED"}
    out["verdicts"] = verdicts
    with open("research/TAKER_DEPTH_CONDITIONAL_2026-11-30.json", "w") as fh:
        json.dump(out, fh, indent=1)
    print("\n", json.dumps(verdicts, indent=1))
    print("wrote research/TAKER_DEPTH_CONDITIONAL_2026-11-30.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
