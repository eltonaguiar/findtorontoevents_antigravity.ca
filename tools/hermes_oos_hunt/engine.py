#!/usr/bin/env python3
"""OOS-hunt backtest engine.

Conventions (match the hub so comparisons are apples-to-apples):
- Signals computed on FINISHED bars only; entries fill at NEXT bar open, exits at
  next bar open or at close of the exit bar.
- Net = gross - cost_bps_rt/10000 per round trip (cost floor per class).
- Metrics: n, mean_net_pct, t = mean/(std/sqrt(n)), PF = gross_wins/gross_losses,
  WR, IS (<2019-01-01) vs OOS (>=2019-01-01) split; per-trade hold days.
- Benchmark: buy-and-hold of the same symbol(s) over the same backtest window,
  equal-weighted close-to-close, annualized; strategy CAGR from compounded net.
"""
import os, math, csv, datetime
import pandas as pd
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, "data", "cache", "ooshunt")
OOS_START = pd.Timestamp("2019-01-01")

def load(cls, symbol):
    p = os.path.join(CACHE, cls, symbol.replace("=", "_") + ".csv")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p)
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date").sort_index()
    for c in ["Open","High","Low","Close"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["Open","High","Low","Close"])
    return df

def save_csv(path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)

class Trade:
    __slots__ = ("symbol","side","entry_dt","exit_dt","entry_px","exit_px","gross_pct","net_pct","hold_days","rule")
    def __init__(self, symbol, side, entry_dt, exit_dt, entry_px, exit_px, cost_bps, rule):
        self.symbol = symbol; self.side = side
        self.entry_dt = entry_dt; self.exit_dt = exit_dt
        self.entry_px = float(entry_px); self.exit_px = float(exit_px)
        self.gross_pct = (self.exit_px/self.entry_px - 1.0) * 100.0 * (1 if side=="LONG" else -1)
        self.net_pct = self.gross_pct - cost_bps/100.0
        self.hold_days = max(1, (exit_dt - entry_dt).days)
        self.rule = rule

def summarize(trades):
    if not trades:
        return None
    nets = np.array([t.net_pct for t in trades])
    gross = np.array([t.gross_pct for t in trades])
    n = len(nets)
    mean = nets.mean()
    std = nets.std(ddof=1) if n > 1 else 0.0
    t = mean/(std/math.sqrt(n)) if std > 0 else 0.0
    wins = gross[gross > 0].sum(); losses = -gross[gross < 0].sum()
    pf = wins/losses if losses > 0 else float("inf")
    wr = (gross > 0).mean()*100
    is_t = [t for t in trades if t.entry_dt < OOS_START]
    oos_t = [t for t in trades if t.entry_dt >= OOS_START]
    def sub(ts):
        if not ts: return None
        nn = np.array([t.net_pct for t in ts])
        gg = np.array([t.gross_pct for t in ts])
        m = nn.mean(); s = nn.std(ddof=1) if len(nn)>1 else 0.0
        tt = m/(s/math.sqrt(len(nn))) if s>0 else 0.0
        w = gg[gg>0].sum(); l = -gg[gg<0].sum()
        return dict(n=len(nn), mean=m, t=tt, pf=(w/l if l>0 else float("inf")), wr=(gg>0).mean()*100)
    # years spanned
    y0 = min(t.entry_dt for t in trades); y1 = max(t.exit_dt for t in trades)
    years = max((y1-y0).days/365.25, 0.5)
    prod = np.prod(1.0 + nets/100.0)
    cagr = (prod**(1/years) - 1.0)*100.0 if prod > 0 else -100.0
    return dict(n=n, mean_net=mean, t=t, pf=pf, wr=wr,
                is_=sub(is_t), oos=sub(oos_t), cagr=cagr, years=years,
                symbols=sorted(set(t.symbol for t in trades)))

def bnh_benchmark(trades):
    """equal-weight B&H annualized over the window spanned by the trades for each symbol"""
    if not trades:
        return None
    bysym = {}
    for t in trades:
        bysym.setdefault(t.symbol, []).append(t)
    anns = []
    for sym, ts in bysym.items():
        y0 = min(t.entry_dt for t in ts); y1 = max(t.exit_dt for t in ts)
        # find series among cached (keyed by (cls, sym))
        found = None
        for (cls, s), df in CACHE_SERIES.items():
            if s == sym:
                found = df
                break
        if found is None:
            continue
        df = found.loc[(found.index >= y0) & (found.index <= y1)]
        if len(df) > 20:
            ret = df["Close"].iloc[-1]/df["Close"].iloc[0] - 1
            yrs = max((df.index[-1]-df.index[0]).days/365.25, 0.5)
            anns.append((ret+1)**(1/yrs)-1)
    return float(np.mean(anns))*100 if anns else None

CACHE_SERIES = {}
def get_series(cls, symbol):
    key = (cls, symbol)
    if key not in CACHE_SERIES:
        CACHE_SERIES[key] = load(cls, symbol)
    return CACHE_SERIES[key]

def sma(s, n): return s.rolling(n).mean()
def rsi(close, n=14):
    delta = close.diff()
    up = delta.clip(lower=0); down = -delta.clip(upper=0)
    ru = up.ewm(alpha=1/n, adjust=False).mean()
    rd = down.ewm(alpha=1/n, adjust=False).mean()
    rs = ru/rd
    return 100 - 100/(1+rs)
def atr(df, n=14):
    h = df["High"]; l = df["Low"]; c = df["Close"]
    tr = pd.concat([h-l, (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()
