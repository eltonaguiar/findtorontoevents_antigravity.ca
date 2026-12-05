#!/usr/bin/env python3
"""Fetch pre-2019 (and full) yfinance daily history for IS coverage of crypto fixes.
Writes ONLY into OUTDIR/cache_fix/ as yf_<sym>.csv
(Date,Open,High,Low,Close,Volume) matching the repo cache schema.
"""
import os, sys, time, csv
import yfinance as yf
import pandas as pd

OUTDIR = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/oos_fanout_20261205"
CACHE_FIX = os.path.join(OUTDIR, "cache_fix")
os.makedirs(CACHE_FIX, exist_ok=True)

SYMS = {"BTC-USD": "BTCUSDT", "ETH-USD": "ETHUSDT", "DOGE-USD": "DOGEUSDT"}

for ysym, tag in SYMS.items():
    out = os.path.join(CACHE_FIX, f"yf_{ysym}.csv")
    try:
        df = yf.download(ysym, start="2013-01-01", interval="1d", progress=False,
                         auto_adjust=False, threads=False)
        if df is None or df.empty:
            print("EMPTY", ysym)
            continue
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df.reset_index()
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Date", "Open", "High", "Low", "Close", "Volume"])
            for _, r in df.iterrows():
                d = r["Date"]
                if hasattr(d, "strftime"):
                    d = d.strftime("%Y-%m-%d")
                w.writerow([d, r["Open"], r["High"], r["Low"], r["Close"], r["Volume"]])
        print("WROTE", out, len(df), "rows", df["Date"].iloc[0], "->", df["Date"].iloc[-1])
    except Exception as e:
        print("ERR", ysym, repr(e))
    time.sleep(1.5)
print("DONE")
