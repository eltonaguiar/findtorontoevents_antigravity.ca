#!/usr/bin/env python3
"""Exact generator for hub row HEN-Z_FADE_200_09_VIX25.

Rule as published on the row: z-score of close vs SMA(200)/std(200) on the 7-pair
FX basket; long when z <= -0.9, short when z >= +0.9, exit when z crosses zero;
entries only while ^VIX < 25 (regime filter); 3 bps round-trip cost.

The row previously cited tools/hub_variation_lab.py, but that lab only sweeps
lookbacks (100,200,300) x thresholds (0.75,1.0,1.25,1.5) and has no VIX filter, so
it cannot reproduce this row's parameters. This script is the exact, runnable
generator and emits the per-trade ledger used as the row's evidence.

  python3 tools/hermes_z_fade_vix25.py            # writes ledger json + prints stats
PAPER ONLY.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd
import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYMBOLS = ["EURUSD=X", "GBPUSD=X", "NZDUSD=X", "USDCAD=X",
           "USDCHF=X", "AUDUSD=X", "USDJPY=X"]
LOOKBACK = 200
THRESH = 0.9
VIX_CAP = 25.0
COST_BPS = 3.0
START = "2019-01-01"
CACHE = os.path.join(ROOT, "data", "cache", "hub_var")
OUT = os.path.join(ROOT, "research", "theory_lab", "hermes_z_fade_vix25_ledger.json")


_START_TOL_DAYS = 7


def _naive(ts):
    ts = pd.Timestamp(ts)
    return ts.tz_localize(None) if ts.tz is not None else ts


def fetch(sym, start, cache):
    """Daily bars, cached by symbol.

    A cache file records no requested window, so a file written for a LATER start used to
    be reused for an earlier one and silently truncated history. A cached frame that does
    not reach back to `start` (7-day tolerance for weekends/holidays) is refetched once;
    if the refetch still does not reach it, the symbol itself has no earlier bars and the
    actual first bar is printed rather than silently assumed.
    """
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, sym.replace("=", "_") + ".csv")
    want = _naive(pd.Timestamp(start))
    df = None
    if os.path.exists(path) and os.path.getsize(path) > 2000:
        df = pd.read_csv(path, index_col=0, parse_dates=True)
        first = _naive(pd.to_datetime(df.index).min())
        if first > want + pd.Timedelta(days=_START_TOL_DAYS):
            print("CACHE TOO SHORT %s starts %s, %s requested - refetching"
                  % (sym, first.date(), want.date()), flush=True)
            df = None
    if df is None:
        df = yf.download(sym, start=start, auto_adjust=False, progress=False)
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] for c in df.columns]
        df = df[["Open", "High", "Low", "Close"]].dropna()
        df.to_csv(path)
        df.index = pd.to_datetime(df.index)
        first = _naive(df.index.min()) if len(df) else None
        if first is not None and first > want + pd.Timedelta(days=_START_TOL_DAYS):
            print("SHORT HISTORY %s starts %s (%s requested) - symbol has no earlier bars"
                  % (sym, first.date(), want.date()), flush=True)
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    df.index = idx
    return df.sort_index()


def z_fade_vix(df, vix, lookback, thresh, cost_bps, vix_cap, after=None):
    """Entries gated on VIX < vix_cap; exits unaffected.

    `after` (default None) makes the book start FLAT at that timestamp: bars at or
    before it are skipped entirely, so no leg opened before the rule was filed can
    be counted. tools/hub_prereg_forward.py passes its forward_start here so the
    forward test runs this exact function rather than a re-implementation.
    """
    close = df["Close"].astype(float)
    z = (close - close.rolling(lookback).mean()) / close.rolling(lookback).std()
    v = vix.reindex(df.index).ffill()
    trades, pos, entry_i = [], 0, None
    for i in range(lookback, len(df)):
        if after is not None and df.index[i] <= after:
            continue
        zi = z.iloc[i]
        if pd.isna(zi):
            continue
        vi = v.iloc[i]
        if pos == 0:
            if pd.isna(vi) or float(vi) >= vix_cap:
                continue                      # regime filter gates ENTRIES only
            if zi <= -thresh:
                pos, entry_i = 1, i
            elif zi >= thresh:
                pos, entry_i = -1, i
        elif (pos == 1 and zi >= 0) or (pos == -1 and zi <= 0):
            ep, xp = float(close.iloc[entry_i]), float(close.iloc[i])
            gross = (xp / ep - 1.0) * 100.0 * pos
            trades.append({
                "entry_ts": str(df.index[entry_i].date()),
                "exit_ts": str(df.index[i].date()),
                "side": "LONG" if pos > 0 else "SHORT",
                "entry_px": round(ep, 6), "exit_px": round(xp, 6),
                "gross_pct": round(gross, 4),
                "net_pct": round(gross - cost_bps / 100.0, 4),
                "vix_at_entry": round(float(v.iloc[entry_i]), 4),
            })
            pos = 0
    return trades


def metrics(trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    if not n:
        return {"n": 0}
    mean = float(np.mean(nets)); sd = float(np.std(nets, ddof=1)) if n > 1 else 0.0
    t = mean / (sd / np.sqrt(n)) if sd > 0 else None
    wins = sum(x for x in nets if x > 0); loss = abs(sum(x for x in nets if x <= 0))
    eq = np.cumprod(1.0 + np.array(nets) / 100.0)
    peak = np.maximum.accumulate(eq)
    dd = np.where(peak > 0, (peak - eq) / peak, 0.0)
    return {"n": n, "mean_pct": round(mean, 4),
            "t": round(float(t), 2) if t is not None else None,
            "PF": round(wins / loss, 2) if loss else None,
            "win_pct": round(100.0 * sum(1 for x in nets if x > 0) / n, 1),
            "compounded_pct": round((float(eq[-1]) - 1.0) * 100.0, 1),
            "maxDD_pct": round(-float(dd.max()) * 100.0, 1)}


def main():
    frames, cache = {}, CACHE
    for sym in SYMBOLS:
        try:
            frames[sym] = fetch(sym, START, cache)
        except Exception as e:
            print("FETCH FAILED", sym, e)
    vix = fetch("^VIX", START, cache)["Close"].astype(float)
    trades = []
    for sym, df in frames.items():
        for t in z_fade_vix(df, vix, LOOKBACK, THRESH, COST_BPS, VIX_CAP):
            t["symbol"] = sym
            t["cost_bps_rt"] = COST_BPS
            trades.append(t)
    trades.sort(key=lambda x: (x["entry_ts"], x["symbol"]))
    m = metrics(trades)
    print(json.dumps(m, indent=1))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    payload = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
               "engine": "tools/hermes_z_fade_vix25.py",
               "rule": {"symbols": SYMBOLS, "lookback": LOOKBACK, "threshold": THRESH,
                        "vix_cap": VIX_CAP, "cost_bps_rt": COST_BPS,
                        "start": START, "exit": "z crosses zero"},
               "stats": m, "trades": trades}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1)
    print("wrote", OUT, len(trades), "trades")


if __name__ == "__main__":
    main()
