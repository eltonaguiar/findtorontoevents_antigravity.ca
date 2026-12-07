#!/usr/bin/env python3
"""HRV ledger recovery (strategy-review cycle 26).

The six HRV-* rows in docs/strategy_hub/submissions/hermes_harvest_20261205.json
declared headline stats but carry no per-trade ledger, and their original
code_path (tools/harvest_results_repro.py) only reprints the captured evidence
blocks. The harvest pass itself was not preserved.

This script re-runs each row's FULLY WRITTEN rule from its own submission text
against yfinance daily bars and writes a per-trade ledger. It is a measurement,
not a claim of parity: the declared stats are compared to the reproduced ones
and any divergence is reported, never patched over.

Engine conventions match tools/build_hermes_submissions.py (the engine behind
HERMES-N01..N06): signal at close t, entry at next open t+1, ATR(14) on bars up
to t, intrabar stop-first, time exit at the close of the hold-th session, cost
= declared round-trip bps subtracted from each trade.

PAPER ONLY. Not investment advice.
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import yfinance as yf

CACHE = os.environ.get("HRV_CACHE", r"C:\Users\zerou\AppData\Local\hermes\cache\scratch\hrv_cache")
START = "2012-01-01"
OOS_CUT = "2019-01-01"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "research", "theory_lab", "hrv_ledgers.json")


def load(sym: str) -> pd.DataFrame:
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, sym.replace("=", "_").replace("^", "IDX_") + "_1d.csv")  # panel-filename-ok: private yfinance cache under HRV_CACHE, written and read only by this tool; it never holds two spellings of one symbol, so there is nothing to resolve
    if os.path.exists(path) and os.path.getsize(path) > 2000:
        df = pd.read_csv(path, index_col=0, parse_dates=True)
    else:
        df = yf.download(sym, start=START, auto_adjust=False, progress=False)
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] for c in df.columns]
        df = df[["Open", "High", "Low", "Close", "Volume"]]
        df.columns = ["open", "high", "low", "close", "volume"]
        df = df.dropna()
        df.to_csv(path)
    df.columns = [c.lower() for c in df.columns]
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    df.index = idx
    return df.sort_index().astype(float)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def rvolf(df: pd.DataFrame, n: int = 20) -> pd.Series:
    return df["close"].pct_change().rolling(n).std() * math.sqrt(252)


def replay(df, sig, side, cost_bps, hold, atr_mult=None, name="X"):
    a = atr(df)
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    trades, pos = [], None
    sig = pd.Series(sig).fillna(False).astype(bool)
    sig_set = set(sig[sig].index)
    for i in range(1, len(df)):
        t = df.index[i - 1]
        if pos is None and t in sig_set:
            e = float(o.iloc[i])
            stop = None
            if atr_mult and not math.isnan(a.iloc[i - 1]):
                stop = e - atr_mult * a.iloc[i - 1] if side == "LONG" else e + atr_mult * a.iloc[i - 1]
            pos = dict(ei=i, ets=df.index[i], epx=e, stop=stop, side=side)
            continue
        if pos is None:
            continue
        exit_i = reason = px = None
        if pos["stop"] is not None:
            hit = (l.iloc[i] <= pos["stop"]) if pos["side"] == "LONG" else (h.iloc[i] >= pos["stop"])
            if hit:
                # Gap-aware fill: an open through the stop is the fill, not the stop.
                px = (min(float(o.iloc[i]), pos["stop"]) if pos["side"] == "LONG"
                      else max(float(o.iloc[i]), pos["stop"]))
                exit_i, reason = i, "STOP"
        if exit_i is None and i >= pos["ei"] + hold:
            exit_i, reason, px = i, "TIME", float(c.iloc[i])
        if exit_i is not None:
            mult = 1 if pos["side"] == "LONG" else -1
            gross = mult * (px / pos["epx"] - 1) * 100
            trades.append(dict(symbol=name, side=pos["side"],
                               entry_ts=str(pos["ets"].date()), exit_ts=str(df.index[exit_i].date()),
                               hold_days=int(exit_i - pos["ei"]),
                               entry_px=round(pos["epx"], 6), exit_px=round(px, 6),
                               exit_reason=reason, cost_bps_rt=cost_bps,
                               gross_pct=round(gross, 4),
                               net_pct=round(gross - cost_bps / 100, 4)))
            pos = None
    return trades


def replay_open_open(syms, lookback, skip, topn, hold, cost_bps, step, gate_df=None):
    frames = {s: load(s) for s in syms}
    cal = frames["SPY"]
    gate_ok = None
    if gate_df is not None:
        gate_ok = gate_df["close"] > sma(gate_df["close"], 200)
    R = pd.DataFrame({s: d["close"].pct_change(lookback).shift(skip) for s, d in frames.items()}).dropna()
    trades = []
    for i in range(0, len(cal) - hold - 2, step):
        sig_date = cal.index[i]
        pos = R.index.searchsorted(sig_date) - 1
        if pos < 0:
            continue
        if gate_ok is not None and sig_date in gate_ok.index:
            g = gate_ok.loc[sig_date]
            if pd.isna(g) or not bool(g):
                continue
        for s in R.iloc[pos].nlargest(topn).index:
            df = frames[s]
            p = df.index.searchsorted(sig_date)
            if p >= len(df) - hold - 1:
                continue
            epx = float(df["open"].iloc[p])
            xpx = float(df["open"].iloc[p + hold])
            gross = (xpx / epx - 1) * 100
            trades.append(dict(symbol=s, side="LONG",
                               entry_ts=str(df.index[p].date()), exit_ts=str(df.index[p + hold].date()),
                               hold_days=hold, entry_px=round(epx, 6), exit_px=round(xpx, 6),
                               exit_reason="REBALANCE", cost_bps_rt=cost_bps,
                               gross_pct=round(gross, 4),
                               net_pct=round(gross - cost_bps / 100, 4)))
    return trades


def stats(trades):
    if not trades:
        return dict(n=0)
    x = np.array([t["net_pct"] for t in trades], dtype=float)
    n = len(x)
    mean = float(x.mean())
    sd = float(x.std(ddof=1)) if n > 1 else float("nan")
    t_iid = mean / (sd / math.sqrt(n)) if n > 1 and sd > 0 else None
    df = pd.DataFrame(trades)
    df["m"] = pd.to_datetime(df["entry_ts"]).dt.to_period("M")
    cl = df.groupby("m")["net_pct"].mean()
    t_cl = (cl.mean() / (cl.std(ddof=1) / math.sqrt(len(cl)))) if len(cl) > 1 and cl.std(ddof=1) > 0 else None
    wins = float(x[x > 0].sum())
    losses = float(-x[x < 0].sum())
    pf = wins / losses if losses > 0 else None
    eq, peak, mdd = 1.0, 1.0, 0.0
    for v in x:
        eq *= (1 + v / 100.0)
        peak = max(peak, eq)
        mdd = min(mdd, (eq - peak) / peak * 100.0)
    return dict(n=n, mean_net_pct=round(mean, 4),
                t=round(t_iid, 2) if t_iid is not None else None,
                t_clustered=round(t_cl, 2) if t_cl is not None else None,
                pf=round(pf, 2) if pf is not None else None,
                win_pct=round(float((x > 0).mean() * 100), 1),
                max_dd_pct_seq_conc_ignored=round(mdd, 2),
                window=f"{min(t['entry_ts'] for t in trades)}..{max(t['exit_ts'] for t in trades)}")


def oos(trades):
    return [t for t in trades if t["entry_ts"] >= OOS_CUT]


DECLARED = {
    "HRV-ETF-1": dict(n=237, mean_net_pct=5.185, t=8.16, t_clustered=6.34, pf=3.58, win_pct=71.7),
    "HRV-EQU-1": dict(n=133, mean_net_pct=4.898, t=5.84, t_clustered=5.85, pf=5.1, win_pct=69.9),
    "HRV-COM-1": dict(n=163, mean_net_pct=3.419, t=2.17, t_clustered=2.22, pf=1.79, win_pct=33.7),
    "HRV-FUT-1": dict(n=123, mean_net_pct=3.267, t=2.27, t_clustered=2.21, pf=1.92, win_pct=43.9),
    "HRV-MEM-1": dict(n=148, mean_net_pct=7.775, t=2.4, t_clustered=2.4, pf=2.56, win_pct=46.6),
    "HRV-OPT-1": dict(n=122, mean_net_pct=1.873, t=2.16, t_clustered=2.16, pf=1.67, win_pct=63.9),
}


def build_rules():
    out = {}
    tr = []
    for s in ["NVDA", "MSFT", "AAPL", "SPY", "QQQ"]:
        df = load(s)
        rv = rvolf(df, 20)
        thr = rv.rolling(252).quantile(0.20)
        sig = (rv < thr) & (df["close"] > sma(df["close"], 100)) & (df["close"] > df["close"].shift(1))
        tr += replay(df, sig, "LONG", 5, 30, None, name=s)
    out["HRV-EQU-1"] = tr
    tr = []
    for s in ["GC=F", "SI=F", "CL=F", "HG=F", "NG=F", "GLD"]:
        df = load(s)
        sig = df["close"] > sma(df["close"], 200)
        tr += replay(df, sig, "LONG", 10, 90, 2.5, name=s)
    out["HRV-COM-1"] = tr
    tr = []
    for s in ["CL=F", "GC=F", "HG=F", "NG=F", "SI=F"]:
        df = load(s)
        sig = df["close"] > df["high"].rolling(40).max().shift(1)
        tr += replay(df, sig, "LONG", 10, 40, 2.5, name=s)
    out["HRV-FUT-1"] = tr
    df = load("DOGE-USD")
    sig = df["close"] > sma(df["close"], 50)
    out["HRV-MEM-1"] = replay(df, sig, "LONG", 20, 10, 2.0, name="DOGE-USD")
    vix, vix3m, vxx = load("^VIX"), load("^VIX3M"), load("VXX")
    va = vix["close"].reindex(vxx.index).ffill()
    v3a = vix3m["close"].reindex(vxx.index).ffill()
    sig = (va < v3a) & (va <= va.shift(10) * 0.97)
    out["HRV-OPT-1"] = replay(vxx, sig, "SHORT", 20, 10, None, name="VXX")
    spy = load("SPY")
    out["HRV-ETF-1"] = replay_open_open(["SPY", "QQQ", "GLD", "TLT", "IWM"], 126, 21, 3, 84, 8, 21, gate_df=spy)
    return out


def main():
    rules = build_rules()
    out = dict(generated_at=datetime.now(timezone.utc).isoformat(), protocol="hrv-ledger-recovery/v1",
               engine="tools/hrv_ledger_recovery.py",
               note=("Re-run of each HRV row's written rule on yfinance daily bars. Entries at next open, "
                     "ATR(14) stop-first, time exits at close, declared round-trip bps per trade. "
                     "OOS = entry_ts >= 2019-01-01. max_dd is a sequential compounded curve and ignores "
                     "position concurrency. BACKTEST only."),
               oos_cut=OOS_CUT, rules={})
    for k, tr in rules.items():
        s_all, s_oos = stats(tr), stats(oos(tr))
        d = DECLARED[k]
        out["rules"][k] = dict(params=d, full=s_all, oos=s_oos,
                               declared_parity=dict(n=(s_oos.get("n"), d["n"]),
                                                    mean_net_pct=(s_oos.get("mean_net_pct"), d["mean_net_pct"]),
                                                    t=(s_oos.get("t"), d["t"]),
                                                    pf=(s_oos.get("pf"), d["pf"])),
                               trades=tr)
        print(f"{k}: oos n={s_oos.get('n')} (decl {d['n']}) mean={s_oos.get('mean_net_pct')} "
              f"(decl {d['mean_net_pct']}) t={s_oos.get('t')} (decl {d['t']}) "
              f"clt={s_oos.get('t_clustered')} (decl {d['t_clustered']}) pf={s_oos.get('pf')} "
              f"(decl {d['pf']}) | full n={s_all.get('n')} mean={s_all.get('mean_net_pct')} t={s_all.get('t')}")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print("wrote", OUT, os.path.getsize(OUT), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
