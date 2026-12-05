#!/usr/bin/env python3
"""Shared conventions for the CRYPTO/MEMECOIN fix pass.

Reuses the repo engine's loaders (engine.load/get_series) for cached bars and the
repo gate battery (checks_hardened_gates.check) with HERE redirected to the output dir.

Fill conventions (non-negotiable):
  - signals computed on CLOSED bars only
  - entries fill at NEXT bar open
  - exits fill at the open of the bar `hold` bars after the entry bar (open-to-open)
  - net = gross - class cost floor (CRYPTO/MEMECOIN 40 bps RT)
"""
import os, sys, csv, json, math, datetime
import pandas as pd
import numpy as np

OUTDIR = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/oos_fanout_20261205"
REPO = "C:/Users/zerou/fte_repo"
ENGINE_DIR = os.path.join(REPO, "tools", "hermes_oos_hunt")
sys.path.insert(0, ENGINE_DIR)

import engine  # repo engine loaders
import checks_hardened_gates as GATES  # repo gate battery

# crypto/memecoin class cost floor (bps RT)
COST = 40


def load_cached(cls, symbol):
    """Load a cached bar series via the engine's own loader."""
    df = engine.load(cls, symbol)
    if df is None:
        raise FileNotFoundError(f"no cached series {cls}/{symbol}")
    return df


YF_CACHE = os.path.join(OUTDIR, "cache_fix")


def load_daily(sym, cls=None):
    """Load daily OHLCV for a symbol, preferring extended yfinance history in
    cache_fix (for genuine pre-2019 IS coverage), else repo cache."""
    yf_path = os.path.join(YF_CACHE, f"yf_{sym.replace('USDT', '-USD')}.csv")
    if os.path.exists(yf_path):
        df = pd.read_csv(yf_path)
        df["Date"] = pd.to_datetime(df["Date"])
        df = df.set_index("Date").sort_index()
        for c in ["Open", "High", "Low", "Close"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df = df.dropna(subset=["Open", "High", "Low", "Close"])
        today = pd.Timestamp.now().normalize()
        if len(df) and df.index[-1].normalize() == today:
            df = df.iloc[:-1]  # drop today's still-forming bar
        return df
    return load_cached(cls or "CRYPTO", sym)


def load_csv_extra(path):
    df = pd.read_csv(path)
    return df


def build_legs(df, sig, hold, side, cost, rule, sym):
    """Turn a boolean signal series (indexed by bar, True => act on this bar's close)
    into open-to-open trades.

    df: DataFrame indexed by DatetimeIndex (sorted) with Open/Close.
    sig: boolean Series aligned to df.index.
    hold: int bars held (exit at open of entry_bar+hold).
    side: 'LONG' or 'SHORT'.
    Returns list of trade dicts (evidence jsonl shape).
    """
    trades = []
    idx = df.index
    opens = df["Open"].values
    closes = df["Close"].values
    sigv = sig.values
    n = len(df)
    i = 0
    while i < n - 1:
        if not bool(sigv[i]):
            i += 1
            continue
        entry_i = i + 1
        exit_i = entry_i + hold
        if exit_i >= n:
            break
        entry_dt = idx[entry_i]
        exit_dt = idx[exit_i]
        entry_px = float(opens[entry_i])
        exit_px = float(opens[exit_i])
        gross = (exit_px / entry_px - 1.0) * 100.0 * (1 if side == "LONG" else -1)
        net = gross - cost / 100.0
        trades.append({
            "symbol": sym, "side": side,
            "entry_utc": entry_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "exit_utc": exit_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "entry_px": entry_px, "exit_px": exit_px,
            "gross_pct": round(gross, 4), "net_pct": round(net, 4),
            "hold_days": int(max(1, (exit_dt - entry_dt).days)),
            "cost_bps_rt": cost, "rule": rule,
        })
        i = exit_i  # non-overlapping legs (for hold>1)
    return trades


def write_evidence(rid, trades):
    path = os.path.join(OUTDIR, f"evidence_{rid}.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        for t in trades:
            f.write(json.dumps(t) + "\n")
    return path


def run_gates(rid, cls=COST):
    """Run the repo battery with evidence read from OUTDIR. Returns the check dict."""
    GATES.HERE = OUTDIR
    res = GATES.check(rid, cls, COST)
    return res


def summarize(trades):
    """Return headline stats (mirror engine.summarize)."""
    if not trades:
        return None
    nets = np.array([t["net_pct"] for t in trades])
    gross = np.array([t["gross_pct"] for t in trades])
    n = len(nets)
    mean = nets.mean()
    std = nets.std(ddof=1) if n > 1 else 0.0
    t = mean / (std / math.sqrt(n)) if std > 0 else 0.0
    wins = gross[gross > 0].sum(); losses = -gross[gross < 0].sum()
    pf = wins / losses if losses > 0 else float("inf")
    wr = (gross > 0).mean() * 100
    isr = [t for t in trades if t["entry_utc"] < "2019-01-01"]
    oos = [t for t in trades if t["entry_utc"] >= "2019-01-01"]
    return dict(n=n, mean_net=round(mean, 4), t=round(t, 3), pf=round(pf, 3),
                wr=round(wr, 1), is_n=len(isr), oos_n=len(oos))
