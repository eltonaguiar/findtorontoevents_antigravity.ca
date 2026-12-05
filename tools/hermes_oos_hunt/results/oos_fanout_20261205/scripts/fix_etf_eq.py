#!/usr/bin/env python3
"""Fix runners for ETF + EQUITY eliminated strategies (paper-only).
Each family writes evidence_<id>_<variant>.jsonl into the output dir and prints gates.
"""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fix_lib import (OUT, load, get_series, sma, rsi, atr, mk_trade, summarize,
                     gate_battery, write_evidence)

OOS_START = pd.Timestamp("2019-01-01")

# ---------------------------------------------------------------- helpers

def next_bar_index(df, dt, side="right"):
    """Index of first bar strictly after dt (entry bar)."""
    return df.index.searchsorted(dt, side=side)

def monthly_rotate(cal, syms, pick, cost, hold=21, warmup=70):
    """Every `hold` trading days on the calendar, decide at close of cal[i],
    enter at next open of picked symbol, exit at open `hold` bars later."""
    frames = {s: load("ETF", s) for s in syms}
    frames = {s: d for s, d in frames.items() if d is not None and len(d) > 300}
    out = []
    n = len(cal)
    i = warmup
    while i + hold + 2 < n:
        D = cal.index[i]
        sym = pick(D)
        if sym is None or sym not in frames:
            i += hold
            continue
        df = frames[sym]
        p = next_bar_index(df, D)
        if p + hold >= len(df):
            i += hold
            continue
        entry = df["Open"].iloc[p]
        if not np.isfinite(entry) or entry <= 0:
            i += hold
            continue
        j = min(p + hold, len(df) - 1)
        exit_px = df["Open"].iloc[j]
        out.append(mk_trade(sym, "LONG", df.index[p], df.index[j], entry, exit_px,
                            cost, "ET_rotate", "REBALANCE"))
        i += hold
    return out

def scan_range(df, sym, long_sig, short_sig, cost, stop_mult=None, target_mult=None,
               max_bars=5, exit_long=None, exit_short=None, warmup=0, rule="scan"):
    """Signal on bar i close -> enter bar i+1 open. First stop/target/signal/time wins.
    Mirrors registry_measure.scan but on the engine loader (closed-bar signal)."""
    a = atr(df)
    if short_sig is None:
        short_sig = pd.Series(False, index=df.index)
    if long_sig is None:
        long_sig = pd.Series(False, index=df.index)
    out, n = [], len(df)
    i = warmup
    while i < n - 1:
        side = 1 if bool(long_sig.iloc[i]) else (-1 if bool(short_sig.iloc[i]) else 0)
        if not side:
            i += 1
            continue
        j0 = i + 1
        entry = df["Open"].iloc[j0]
        if not np.isfinite(entry) or entry <= 0:
            i += 1
            continue
        aa = a.iloc[i]
        stop = entry - side * stop_mult * aa if (stop_mult and np.isfinite(aa)) else None
        tgt = entry + side * target_mult * aa if (target_mult and np.isfinite(aa)) else None
        exit_px = reason = None
        j = j0
        for k in range(j0, min(j0 + max_bars, n)):
            hi, lo, cl = df["High"].iloc[k], df["Low"].iloc[k], df["Close"].iloc[k]
            if side > 0:
                if stop is not None and lo <= stop:
                    exit_px, reason, j = stop, "STOP", k; break
                if tgt is not None and hi >= tgt:
                    exit_px, reason, j = tgt, "TARGET", k; break
                if exit_long is not None and bool(exit_long.iloc[k]):
                    exit_px, reason, j = cl, "EXIT_SIGNAL", k; break
            else:
                if stop is not None and hi >= stop:
                    exit_px, reason, j = stop, "STOP", k; break
                if tgt is not None and lo <= tgt:
                    exit_px, reason, j = tgt, "TARGET", k; break
                if exit_short is not None and bool(exit_short.iloc[k]):
                    exit_px, reason, j = cl, "EXIT_SIGNAL", k; break
        if exit_px is None:
            j = min(j0 + max_bars - 1, n - 1)
            exit_px, reason = df["Close"].iloc[j], "TIME"
        out.append(mk_trade(sym, "LONG" if side > 0 else "SHORT", df.index[j0],
                            df.index[j], entry, exit_px, cost, rule, reason))
        i = j + 1
    return out

# ---------------------------------------------------------------- ET-06 carry (re-measure with 30bps floor)
def et06_carry(cost=30):
    cal = load("ETF", "SPY")
    hyg = load("ETF", "HYG"); lqd = load("ETF", "LQD")
    ratio = (hyg["Close"] / lqd["Close"]).dropna()
    rise = ratio > ratio.rolling(20).mean()
    def pick(D):
        pos = rise.index.searchsorted(D, side="right") - 1
        if pos < 0:
            return "LQD"
        return "HYG" if bool(rise.iloc[pos]) else "LQD"
    return monthly_rotate(cal, ["HYG", "LQD"], pick, cost)

# ---------------------------------------------------------------- ET-09 duration rotation with real DGS10
def et09_duration(dgs10_path, cost=30):
    cal = load("ETF", "SPY")
    dgs = pd.read_csv(dgs10_path)
    dgs["observation_date"] = pd.to_datetime(dgs["observation_date"])
    dgs = dgs.set_index("observation_date").sort_index()
    dgs["DGS10"] = pd.to_numeric(dgs["DGS10"], errors="coerce")
    dgs = dgs.dropna(subset=["DGS10"])
    chg = dgs["DGS10"].diff(20)
    yields_down = chg < 0
    def pick(D):
        pos = yields_down.index.searchsorted(D, side="right") - 1
        if pos < 0:
            return "SHY"
        return "TLT" if bool(yields_down.iloc[pos]) else "SHY"
    return monthly_rotate(cal, ["TLT", "SHY"], pick, cost, warmup=40)

# ---------------------------------------------------------------- ET-11 inside bar continuation
def et11_inside(trend_filter=False, cost=30):
    out = []
    for s in ["SPY", "QQQ", "GLD", "TLT", "IWM"]:
        df = load("ETF", s)
        if df is None:
            continue
        inside = (df["High"] < df["High"].shift(1)) & (df["Low"] > df["Low"].shift(1))
        move = df["Close"].pct_change(10).abs() > 0.05
        sig = inside & move
        up = df["Close"].shift(1) > df["Open"].shift(1)
        long_sig, short_sig = sig & up, sig & ~up
        if trend_filter:
            above = df["Close"] > sma(df["Close"], 200)
            long_sig = long_sig & above
            short_sig = short_sig & ~above
        out += scan_range(df, s, long_sig, short_sig, cost, stop_mult=1.5,
                          max_bars=3, warmup=21, rule="ET-11_inside")
    return out

# ---------------------------------------------------------------- ET-12 gap down reclaim
def et12_gap_reclaim(vol_filter=False, regime_filter=False, cost=30):
    out = []
    for s in ["SPY", "QQQ", "GLD", "TLT", "IWM"]:
        df = load("ETF", s)
        if df is None:
            continue
        sig = (df["Open"] < df["Low"].shift(1)) & (df["Close"] > df["Close"].shift(1))
        if vol_filter and "Volume" in df.columns:
            sig = sig & (df["Volume"] > 1.5 * df["Volume"].rolling(20).mean())
        if regime_filter:
            sig = sig & (df["Close"] > sma(df["Close"], 200))
        out += scan_range(df, s, sig, None, cost, max_bars=3, warmup=21,
                          rule="ET-12_gap_reclaim")
    return out

# ---------------------------------------------------------------- SPY MACD cross (EQUITY_MACD_CROSS)
def macd(close, fast=12, slow=26, signal=9):
    ema_f = close.ewm(span=fast, adjust=False).mean()
    ema_s = close.ewm(span=slow, adjust=False).mean()
    macd_line = ema_f - ema_s
    sig = macd_line.ewm(span=signal, adjust=False).mean()
    return macd_line, sig

def spy_macd_cross(cost=30, rsi_filter=False):
    df = load("ETF", "SPY")
    c = df["Close"]
    macd_line, sig = macd(c)
    above = c > sma(c, 200)
    cross_up = (macd_line > sig) & (macd_line.shift(1) <= sig.shift(1))
    cross_dn = (macd_line < sig) & (macd_line.shift(1) >= sig.shift(1))
    long_sig = cross_up & above
    if rsi_filter:
        long_sig = long_sig & (rsi(c) > 50)
    return scan_range(df, "SPY", long_sig, None, cost, max_bars=60,
                      exit_long=cross_dn, warmup=210, rule="EQUITY_MACD_CROSS")

# ---------------------------------------------------------------- HERMES-ETF-MOM63-T3 sector rotation
SECTORS = ["XLK","XLF","XLE","XLV","XLI","XLP","XLU","XLB","XLY","XLRE","XLC"]
def etf_mom_topK(K=3, mom=63, pos_only=True, cost=30, hold=21):
    cal = load("ETF", "SPY")
    frames = {}
    for s in SECTORS:
        d = load("ETF", s)
        if d is not None and len(d) > 300:
            frames[s] = d
    out = []
    n = len(cal)
    i = mom + 5
    while i + hold + 2 < n:
        D = cal.index[i]
        scores = {}
        for s, df in frames.items():
            p = df.index.searchsorted(D, side="right") - 1
            if p - mom < 0:
                continue
            r = df["Close"].iloc[p] / df["Close"].iloc[p - mom] - 1
            if np.isfinite(r):
                scores[s] = r
        if not scores:
            i += hold
            continue
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        if pos_only:
            ranked = [(s, r) for s, r in ranked if r > 0]
        top = ranked[:K]
        if not top:
            i += hold
            continue
        for s, _ in top:
            df = frames[s]
            p = df.index.searchsorted(D, side="right")
            if p + hold >= len(df):
                continue
            entry = df["Open"].iloc[p]
            if not np.isfinite(entry) or entry <= 0:
                continue
            j = min(p + hold, len(df) - 1)
            exit_px = df["Open"].iloc[j]
            out.append(mk_trade(s, "LONG", df.index[p], df.index[j], entry, exit_px,
                                cost, "HERMES-ETF-MOM63-T3", "REBALANCE"))
        i += hold
    return out

# ---------------------------------------------------------------- CH-A2 monday long SPY
def monday_long_spy(cost=30):
    df = load("ETF", "SPY")
    out = []
    mon = df.index.day_of_week == 0
    idx = np.where(mon)[0]
    for i in idx:
        if i + 1 >= len(df):
            continue
        entry = df["Open"].iloc[i]
        exit_px = df["Close"].iloc[i]
        if not np.isfinite(entry) or entry <= 0:
            continue
        out.append(mk_trade("SPY", "LONG", df.index[i], df.index[i], entry, exit_px,
                            cost, "CH-A2_monday_long_spy"))
    return out

# ---------------------------------------------------------------- EQ-01 / EQ-02 on large-cap universe
EQLARGE = ["AAPL","MSFT","NVDA","AMZN","GOOGL","META","AVGO","TSLA","BRK-B","JPM","LLY","V","UNH","XOM","MA","COST","HD","PG","NFLX","WMT","ORCL","JNJ","BAC","CRM","ABBV","CVX","MRK","AMD","KO","PEP","ADBE","TMO","LIN","ACN","MCD","CSCO","IBM","QCOM","GE","ABT","WFC","PM","INTU","TXN","DIS","CAT","RTX","AMAT","VZ","PFE"]

def eq01_gap_up(trend_filter=False, gap_mult=1.5, cost=30):
    out = []
    for s in EQLARGE:
        df = load("EQUITY", s)
        if df is None or len(df) < 260:
            continue
        a = atr(df)
        gap = (df["Open"] > df["High"].shift(1)) & \
              (df["Open"] > df["Close"].shift(1) + gap_mult * a.shift(1))
        sig = gap
        if trend_filter:
            sig = sig & (df["Close"] > sma(df["Close"], 200))
        out += scan_range(df, s, sig, None, cost, max_bars=1, warmup=21,
                          rule="EQ-01_gap_up")
    return out

def eq02_gap_down(oversold=False, cost=30):
    out = []
    for s in EQLARGE:
        df = load("EQUITY", s)
        if df is None or len(df) < 260:
            continue
        a = atr(df)
        sig = (df["Open"] < df["Low"].shift(1)) & \
              (df["Open"] < df["Close"].shift(1) - 1.5 * a.shift(1))
        if oversold:
            sig = sig & (rsi(df["Close"]) < 40)
        out += scan_range(df, s, sig, None, cost, stop_mult=1.5, max_bars=2,
                          warmup=21, rule="EQ-02_gap_down")
    return out

# ---------------------------------------------------------------- runner
def run_all():
    results = {}
    def record(key, trades, cls="ETF"):
        s = summarize(trades)
        g = gate_battery(trades, cls)
        ev = write_evidence(key, trades)
        results[key] = {"n": s["n"] if s else 0, "mean": s["mean_net"] if s else None,
                        "t": s["t"] if s else None, "pf": s["pf"] if s else None,
                        "verdict": g["verdict"], "gates": g["gates"],
                        "oos_n": s["oos"]["n"] if s else 0,
                        "is_n": s["is_"]["n"] if s else 0,
                        "oos_t": round(s["oos"]["t"], 3) if s and s["oos"]["t"] is not None else None,
                        "oos_mean": round(s["oos"]["mean"], 4) if s and s["oos"]["mean"] is not None else None,
                        "tail": round(s["tail_mean"], 4) if s else None,
                        "wr": round(s["wr"], 1) if s else None, "skew": round(s["skew"], 2) if s else None,
                        "evidence": ev}
        print(f"{key:28s} n={results[key]['n']:5d} mean={results[key]['mean']} t={results[key]['t']} pf={results[key]['pf']} verdict={g['verdict']}")
        return results[key]

    DGS = r"C:/Users/zerou/fte_repo/data/cache/ooshunt/DGS10_raw.csv"

    # ETF families
    record("ET-06_carry_30bps", et06_carry(30), "ETF")
    record("ET-09_duration_dgs10", et09_duration(DGS, 30), "ETF")
    record("ET-11_inside_base", et11_inside(False, 30), "ETF")
    record("ET-11_inside_trend", et11_inside(True, 30), "ETF")
    record("ET-12_gapreclaim_base", et12_gap_reclaim(False, False, 30), "ETF")
    record("ET-12_gapreclaim_vol", et12_gap_reclaim(True, False, 30), "ETF")
    record("ET-12_gapreclaim_regime", et12_gap_reclaim(False, True, 30), "ETF")
    record("EQUITY_MACD_CROSS_base", spy_macd_cross(30, False), "EQUITY")
    record("EQUITY_MACD_CROSS_rsi", spy_macd_cross(30, True), "EQUITY")
    record("HERMES-ETF-MOM63-T3_K3", etf_mom_topK(3, 63, False, 30), "ETF")
    record("HERMES-ETF-MOM63-T3_K3_pos", etf_mom_topK(3, 63, True, 30), "ETF")
    record("HERMES-ETF-MOM63-T3_K2_pos", etf_mom_topK(2, 63, True, 30), "ETF")
    record("HERMES-ETF-MOM126-T3_pos", etf_mom_topK(3, 126, True, 30), "ETF")
    record("HERMES-ETF-MOM42-T3_pos", etf_mom_topK(3, 42, True, 30), "ETF")
    record("CH-A2_monday_long_spy", monday_long_spy(30), "ETF")
    # equity families
    record("EQ-01_gap_up_base", eq01_gap_up(False, 1.5, 30), "EQUITY")
    record("EQ-01_gap_up_trend", eq01_gap_up(True, 1.5, 30), "EQUITY")
    record("EQ-02_gap_down_base", eq02_gap_down(False, 30), "EQUITY")
    record("EQ-02_gap_down_oversold", eq02_gap_down(True, 30), "EQUITY")

    with open(os.path.join(OUT, "fix_results_etf_eq.json"), "w") as f:
        json.dump(results, f, indent=1, default=str)
    print("\nwrote fix_results_etf_eq.json")

if __name__ == "__main__":
    run_all()
