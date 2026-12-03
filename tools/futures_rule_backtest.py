#!/usr/bin/env python3
"""Trade-level backtest of the daily-measurable futures rules on local continuous series.

Why this exists: 10 FUTURES rows sat at BLOCKED_ON_DATA with the vague reason
"option-chain/intraday (missing)". Two of those rules only need daily OHLC, which we
already have locally (data/cache/futures_roll/*_CONT_1d.csv, 2016-11-29..2026-11-29).
This emits real per-trade rows so they become LEDGER evidence instead of claims.

tier is BACKTEST and says so on every row: this is a bar replay, not forward paper.

  python3 tools/futures_rule_backtest.py      # writes research/theory_lab/futures_ledger.json
PAPER ONLY.
"""
from __future__ import annotations

import datetime as dt
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data", "cache", "futures_roll")
OUT = os.path.join(ROOT, "research", "theory_lab", "futures_ledger.json")
SYMS = ["CL", "ES", "GC", "NQ"]
COST_BPS = 6


def load(sym):
    p = os.path.join(CACHE, f"{sym}_CONT_1d.csv")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p, parse_dates=["Date"]).set_index("Date").sort_index()
    df = df[~df.index.duplicated(keep="last")]
    return df[["Open", "High", "Low", "Close", "Volume"]].astype(float).dropna()


def atr(df, n=14):
    h, l, c = df["High"], df["Low"], df["Close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def trade(sym, side, i, entry_px, j, exit_px, reason, df):
    gross = (exit_px / entry_px - 1) * 100 * (1 if side == "LONG" else -1)
    net = gross - COST_BPS / 100.0
    return {
        "symbol": sym, "side": side,
        "signal_ts": str(df.index[i - 1].date()) if i > 0 else str(df.index[i].date()),
        "entry_ts": str(df.index[i].date()), "entry_px": round(float(entry_px), 6),
        "exit_ts": str(df.index[j].date()), "exit_px": round(float(exit_px), 6),
        "exit_reason": reason, "cost_bps_rt": COST_BPS,
        "gross_pct": round(gross, 4), "net_pct": round(net, 4), "tier": "BACKTEST",
    }


def gap_fill(df, sym, min_gap=0.005, max_bars=5):
    """Fade a >=0.5% opening gap; exit on fill of the previous close, stop, or time."""
    a, prev = atr(df), df["Close"].shift(1)
    out, i = [], 1
    while i < len(df) - 1:
        o, pc = df["Open"].iloc[i], prev.iloc[i]
        if not np.isfinite(pc) or pc <= 0:
            i += 1
            continue
        gap = o / pc - 1
        if abs(gap) < min_gap:
            i += 1
            continue
        side = "LONG" if gap < 0 else "SHORT"
        stop = o - 1.5 * a.iloc[i] if side == "LONG" else o + 1.5 * a.iloc[i]
        exit_px = reason = None
        j = i
        for k in range(i, min(i + max_bars + 1, len(df))):
            hi, lo, cl = df["High"].iloc[k], df["Low"].iloc[k], df["Close"].iloc[k]
            if side == "LONG":
                if lo <= stop:
                    exit_px, reason, j = stop, "STOP", k
                    break
                if cl >= pc:
                    exit_px, reason, j = cl, "TARGET", k
                    break
            else:
                if hi >= stop:
                    exit_px, reason, j = stop, "STOP", k
                    break
                if cl <= pc:
                    exit_px, reason, j = cl, "TARGET", k
                    break
        if exit_px is None:
            j = min(i + max_bars, len(df) - 1)
            exit_px, reason = df["Close"].iloc[j], "TIME"
        out.append(trade(sym, side, i, o, j, exit_px, reason, df))
        i = j + 1
    return out


def trend_vol_filter(df, sym, hold=10):
    """Long when close > SMA20 and ATR% is at or below its 60-day median."""
    c = df["Close"]
    sma = c.rolling(20).mean()
    a = atr(df)
    atrp = a / c
    med = atrp.rolling(60).median()
    sig = (c > sma) & (atrp <= med)
    out, i = [], 21
    while i < len(df) - 1:
        if not bool(sig.iloc[i]):
            i += 1
            continue
        j0 = i + 1
        entry = df["Open"].iloc[j0]
        stop, tgt = entry - 2 * a.iloc[i], entry + 4 * a.iloc[i]
        exit_px = reason = None
        j = j0
        for k in range(j0, min(j0 + hold, len(df))):
            hi, lo = df["High"].iloc[k], df["Low"].iloc[k]
            if lo <= stop:
                exit_px, reason, j = stop, "STOP", k
                break
            if hi >= tgt:
                exit_px, reason, j = tgt, "TARGET", k
                break
        if exit_px is None:
            j = min(j0 + hold - 1, len(df) - 1)
            exit_px, reason = df["Close"].iloc[j], "TIME"
        out.append(trade(sym, "LONG", j0, entry, j, exit_px, reason, df))
        i = j + 1
    return out


def stats(trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    mean = sum(nets) / n
    var = sum((x - mean) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
    t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
    wins = sum(x for x in nets if x > 0)
    loss = abs(sum(x for x in nets if x <= 0))
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "pf": round(wins / loss, 2) if loss else None,
            "wr": round(100 * sum(1 for x in nets if x > 0) / n, 1)}


def main():
    frames = {s: load(s) for s in SYMS}
    frames = {s: d for s, d in frames.items() if d is not None and len(d) > 250}
    if not frames:
        raise SystemExit("no continuous series found in " + CACHE)
    start = min(d.index[0] for d in frames.values())
    end = max(d.index[-1] for d in frames.values())
    universe = [s + "=F" for s in frames]
    rules = {}
    for name, fn in (("gap_fill", gap_fill), ("trend_vol_filter", trend_vol_filter)):
        trades = []
        for s, d in frames.items():
            trades += fn(d, s + "=F")
        trades.sort(key=lambda r: r["entry_ts"])
        rules[name] = {"universe": universe,
                       "window": f"{start.date()}..{end.date()}",
                       "stats": stats(trades), "trades": trades}
    doc = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "tier": "BACKTEST", "cost_bps_rt": COST_BPS,
           "engine": "tools/futures_rule_backtest.py",
           "note": "Bar replay on continuous futures series; not forward paper.",
           "rules": rules}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as fh:
        json.dump(doc, fh, indent=1)
    for k, v in rules.items():
        print(f"{k:20s} n={v['stats']['n']:4d} mean={v['stats']['mean_net_pct']:+.4f} "
              f"t={v['stats']['t']} pf={v['stats']['pf']} wr={v['stats']['wr']}%")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
