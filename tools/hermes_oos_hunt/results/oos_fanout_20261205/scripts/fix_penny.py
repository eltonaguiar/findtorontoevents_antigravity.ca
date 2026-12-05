#!/usr/bin/env python3
"""Penny-class fix runners (PC-11 family, PC_VOL_DIP_BUY, PC-09 january, PC-02 reverse-split).
Paper-only; signals on closed bars, entry next bar open; 30 bps RT floor.
"""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fix_lib import (OUT, load, sma, rsi, atr, mk_trade, summarize,
                     gate_battery, write_evidence)

PENNY = ["ABEV","ACB","AKBA","APPS","BATL","BBD","BDN","BMBL","BTE","BUR","CCC","CIG","CLVT","COTY","CRON","CYH","CYPH","DDD","DNUT","EVH","EVTL","GAU","GENI","GGB","GORO","GRAB","GROY","GSM","HIVE","HNST","HRZN","IQ","ITRG","KOS","LPL","LX","MDXG","MNKD","MQ","MVST","NWL","NXDR","OLPX","PSEC","REI","RLX","RPAY","SFIX","SMJF","SNDL","SVC","TDUP","TRX","UWMC","VFF","WIT","XRX","YEXT"]
COST = 30

def pc11_family(P_hi, R, N, P_lo=0.5, guard=True):
    """close < P_hi, close > P_lo(>SMA50, RSI14 < R -> long N bars. Entry next open."""
    out = []
    for s in PENNY:
        df = load("PENNY", s)
        if df is None or len(df) < 300:
            continue
        c = df["Close"]
        over50 = c > sma(c, 50)
        r = rsi(c, 14)
        sig = (c < P_hi) & (c > P_lo) & over50 & (r < R)
        # one open position per symbol at a time
        open_until = None
        n = len(df)
        i = 60
        while i < n - N:
            if open_until is not None and i <= open_until:
                i += 1
                continue
            if bool(sig.iloc[i]):
                entry = df["Open"].iloc[i + 1]
                if not np.isfinite(entry) or entry <= 0:
                    i += 1
                    continue
                j = min(i + N, n - 1)
                exit_px = df["Close"].iloc[j]
                out.append(mk_trade(s, "LONG", df.index[i + 1], df.index[j], entry,
                                    exit_px, COST, "PC-11_cheap_oversold_uptrend"))
                open_until = j
                i = j + 1
            else:
                i += 1
    return out

def pc_vol_dip(P_hi=2.0, R=30, N=5, vol_mult=5.0):
    out = []
    for s in PENNY:
        df = load("PENNY", s)
        if df is None or len(df) < 300 or "Volume" not in df.columns:
            continue
        c = df["Close"]
        v = df["Volume"]
        sig = (c < P_hi) & (rsi(c, 14) < R) & (v > vol_mult * v.rolling(20).mean())
        open_until = None
        n = len(df)
        i = 60
        while i < n - N:
            if open_until is not None and i <= open_until:
                i += 1
                continue
            if bool(sig.iloc[i]):
                entry = df["Open"].iloc[i + 1]
                if not np.isfinite(entry) or entry <= 0:
                    i += 1
                    continue
                j = min(i + N, n - 1)
                exit_px = df["Close"].iloc[j]
                out.append(mk_trade(s, "LONG", df.index[i + 1], df.index[j], entry,
                                    exit_px, COST, "PC_VOL_DIP_BUY"))
                open_until = j
                i = j + 1
            else:
                i += 1
    return out

def pc09_january(P_hi=2.0, last_days=5, P_lo=0.5):
    out = []
    for s in PENNY:
        df = load("PENNY", s)
        if df is None or len(df) < 300:
            continue
        idx = df.index
        ym = pd.Series([(d.year, d.month) for d in idx], index=idx)
        # December last `last_days` trading days per year
        for (y, m), g in ym.groupby(ym):
            if m != 12:
                continue
            if y >= 2026:
                continue  # Dec 2026 window incomplete
            days = list(g.index)
            if len(days) < last_days + 2:
                continue
            sig_days = days[-last_days:]
            # find the January exit: last trading day of next January
            jan = idx[(idx.year == y + 1) & (idx.month == 1)]
            if len(jan) < 5:
                continue
            exit_day = jan[-1]
            # entry = next open after first signal day in the Dec window
            sig_day = sig_days[0]
            pos = df.index.get_loc(sig_day)
            if pos + 1 >= len(df):
                continue
            px = df["Close"].iloc[pos]
            if not (px < P_hi and px > P_lo):
                continue
            entry = df["Open"].iloc[pos + 1]
            if not np.isfinite(entry) or entry <= 0:
                continue
            j = df.index.get_loc(exit_day)
            if j <= pos:
                continue
            exit_px = df["Close"].iloc[j]
            out.append(mk_trade(s, "LONG", df.index[pos + 1], df.index[j], entry,
                                exit_px, COST, "PC-09_january_microcap"))
    return out

def pc02_reverse_split(event_mult=1.0, hold=10, min_ago=5, max_ago=30):
    """Reverse split 5-30d ago, price above post-split low, volume drying -> long 10d.
    Uses yfinance .actions (free) for current universe; delisted names unavailable."""
    import yfinance as yf
    out = []
    for s in PENNY:
        df = load("PENNY", s)
        if df is None or len(df) < 300:
            continue
        try:
            tk = yf.Ticker(s)
            act = tk.actions
        except Exception:
            continue
        if act is None or len(act) == 0 or "Stock Splits" not in act.columns:
            continue
        splits = act[act["Stock Splits"] < 1.0]  # reverse split: ratio < 1
        if len(splits) == 0:
            continue
        v = df["Volume"] if "Volume" in df.columns else None
        n = len(df)
        for dt0 in splits.index:
            dt0 = pd.Timestamp(dt0)
            if dt0.tz is not None:
                dt0 = dt0.tz_localize(None)
            if dt0 < df.index[0] or dt0 > df.index[-1]:
                continue
            pos0 = df.index.searchsorted(dt0, side="right")  # first bar after split
            if pos0 + max_ago >= n:
                continue
            for k in range(pos0 + min_ago, min(pos0 + max_ago + 1, n - hold)):
                lo_since = df["Low"].iloc[pos0:k + 1].min()
                if df["Close"].iloc[k] <= lo_since:
                    continue
                if v is not None:
                    drying = v.iloc[k] < v.rolling(20).mean().iloc[k]
                else:
                    drying = True
                if not drying:
                    continue
                entry = df["Open"].iloc[k + 1]
                if not np.isfinite(entry) or entry <= 0:
                    continue
                j = min(k + hold, n - 1)
                exit_px = df["Close"].iloc[j]
                out.append(mk_trade(s, "LONG", df.index[k + 1], df.index[j], entry,
                                    exit_px, COST, "PC-02_reverse_split_recovery"))
                break
    return out

def run_all():
    results = {}
    def record(key, trades, cls="PENNY"):
        s = summarize(trades)
        g = gate_battery(trades, cls)
        ev = write_evidence(key, trades)
        results[key] = {"n": s["n"] if s else 0, "mean": s["mean_net"] if s else None,
                        "t": s["t"] if s else None, "pf": s["pf"] if s else None,
                        "verdict": g["verdict"], "gates": g["gates"],
                        "oos_n": s["oos"]["n"] if s else 0,
                        "is_n": s["is_"]["n"] if s else 0,
                        "oos_t": round(s["oos"]["t"], 3) if s and s["oos"]["t"] is not None else None,
                        "tail": round(s["tail_mean"], 4) if s else None,
                        "wr": round(s["wr"], 1) if s else None,
                        "skew": round(s["skew"], 2) if s else None,
                        "evidence": ev}
        print(f"{key:34s} n={results[key]['n']:5d} mean={results[key]['mean']} t={results[key]['t']} "
              f"pf={results[key]['pf']} IS={results[key]['is_n']} OOS={results[key]['oos_n']} "
              f"oosT={results[key]['oos_t']} {g['verdict']} {g['gates']}")
        return results[key]

    record("PC-11_base_5_40_5", pc11_family(5.0, 40, 5))
    record("PC-11_V1_2_35_10", pc11_family(2.0, 35, 10))
    record("PC-11_V2_2_40_10", pc11_family(2.0, 40, 10))
    record("PC-11_V3_3_35_10", pc11_family(3.0, 35, 10))
    record("PC-11_V4_2_30_10", pc11_family(2.0, 30, 10))
    record("PC-11_V5_1.5_35_10", pc11_family(1.5, 35, 10))
    record("PC-11_V6_2_35_5", pc11_family(2.0, 35, 5))
    record("PC-11_V7_3_40_10", pc11_family(3.0, 40, 10))
    record("PC_VOL_DIP_BUY_V1", pc_vol_dip(2.0, 30, 5))
    record("PC_VOL_DIP_BUY_V2", pc_vol_dip(2.0, 35, 10))
    record("PC-09_january_2", pc09_january(2.0))
    record("PC-09_january_1", pc09_january(1.0))

    with open(os.path.join(OUT, "fix_results_penny.json"), "w") as f:
        json.dump(results, f, indent=1, default=str)
    print("\nwrote fix_results_penny.json")

if __name__ == "__main__":
    run_all()
