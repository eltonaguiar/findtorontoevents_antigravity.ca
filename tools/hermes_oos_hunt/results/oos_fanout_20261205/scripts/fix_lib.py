#!/usr/bin/env python3
"""Shared library for the equity/ETF/penny OOS-hunt FIX pass (paper-only).
Conventions mirror the repo engine (engine.py) and checks_hardened_gates.py:
  - signals on closed bars; entry at NEXT bar open; exit at next open/close per rule
  - net = gross - cost_bps_rt/10000 per round trip (class floor)
  - IS < 2019-01-01, OOS >= 2019-01-01
  - gate battery: net_edge >= 1.5x floor; tail > 0 after dropping top-5%;
    IS n >= 30; WR>=50 OR |skew|<2 (non-crypto); OOS n >= 30.
"""
import os, math, json
import numpy as np
import pandas as pd

OUT = r"C:/Users/zerou/AppData/Local/hermes/cache/scratch/oos_fanout_20261205"
CACHE_FIX = os.path.join(OUT, "cache_fix")
REPO_CACHE = r"C:/Users/zerou/fte_repo/data/cache/ooshunt"
REPO_HUB = r"C:/Users/zerou/fte_repo/data/cache/hub_scan"
OOS_START = "2019-01-01"

FLOOR = {"EQUITY": 30, "ETF": 30, "PENNY": 30, "BOND": 30, "CRYPTO": 40, "MEMECOIN": 40}

_loaded = {}

def load(cls, symbol):
    key = (cls, symbol)
    if key in _loaded:
        return _loaded[key]
    df = None
    for base in (CACHE_FIX, REPO_CACHE):
        p = os.path.join(base, cls, symbol.replace("=", "_") + ".csv")
        if os.path.exists(p):
            df = pd.read_csv(p)
            break
    if df is None:
        # panel-filename-ok: verbatim snapshot of a Windows-local analysis run
        # (every path above is C:/Users/zerou/...); it is preserved evidence, not
        # an importable tool, so resolving through panel_paths is not possible here.
        p = os.path.join(REPO_HUB, symbol.replace("=", "_") + "_1d.csv")
        if os.path.exists(p):
            df = pd.read_csv(p)
    if df is None:
        _loaded[key] = None
        return None
    datecol = "Date" if "Date" in df.columns else df.columns[0]
    df[datecol] = pd.to_datetime(df[datecol])
    df = df.set_index(datecol).sort_index()
    df = df[~df.index.duplicated(keep="last")]
    for c in ["Open", "High", "Low", "Close"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if "Close" not in df.columns:
        _loaded[key] = None
        return None
    have = [c for c in ["Open", "High", "Low", "Close"] if c in df.columns]
    df = df.dropna(subset=have)
    _loaded[key] = df
    return df

def get_series(cls, symbol):
    return load(cls, symbol)

def sma(s, n):
    return s.rolling(n).mean()

def rsi(close, n=14):
    delta = close.diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    ru = up.ewm(alpha=1/n, adjust=False).mean()
    rd = down.ewm(alpha=1/n, adjust=False).mean()
    rs = ru / rd.replace(0, np.nan)
    return 100 - 100 / (1 + rs)

def atr(df, n=14):
    h, l, c = df["High"], df["Low"], df["Close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()

def mk_trade(symbol, side, entry_dt, exit_dt, entry_px, exit_px, cost_bps, rule, exit_reason="TIME"):
    gross = (exit_px / entry_px - 1.0) * 100.0 * (1 if side == "LONG" else -1)
    net = gross - cost_bps / 100.0
    hold = max(1, (exit_dt - entry_dt).days)
    return {
        "symbol": symbol, "side": side,
        "entry_utc": entry_dt.strftime("%Y-%m-%dT00:00:00"),
        "exit_utc": exit_dt.strftime("%Y-%m-%dT00:00:00"),
        "entry_px": float(entry_px), "exit_px": float(exit_px),
        "gross_pct": round(gross, 4), "net_pct": round(net, 4),
        "hold_days": hold, "cost_bps_rt": int(cost_bps), "rule": rule,
        "exit_reason": exit_reason,
    }

def summarize(trades):
    if not trades:
        return None
    nets = np.array([t["net_pct"] for t in trades])
    gross = np.array([t["gross_pct"] for t in trades])
    n = len(nets)
    mean = float(nets.mean())
    std = float(nets.std(ddof=1)) if n > 1 else 0.0
    t = mean / (std / math.sqrt(n)) if std > 0 else 0.0
    wins = float(gross[gross > 0].sum()); losses = float(-gross[gross < 0].sum())
    pf = wins / losses if losses > 0 else float("inf")
    wr = float((gross > 0).mean()) * 100
    m3 = float(((nets - mean) ** 3).mean()); m2 = float(((nets - mean) ** 2).mean())
    skew = m3 / (m2 ** 1.5) if m2 > 0 else 0.0
    k = max(1, int(round(n * 0.05)))
    trimmed = np.sort(nets)[:n - k]
    tail = float(trimmed.mean()) if len(trimmed) else 0.0
    is_t = [t for t in trades if t["entry_utc"][:10] < OOS_START]
    oos_t = [t for t in trades if t["entry_utc"][:10] >= OOS_START]
    def sub(ts):
        if not ts:
            return dict(n=0, mean=None, t=None, pf=None, wr=None)
        nn = np.array([t["net_pct"] for t in ts])
        gg = np.array([t["gross_pct"] for t in ts])
        m = float(nn.mean()); s = float(nn.std(ddof=1)) if len(nn) > 1 else 0.0
        tt = m / (s / math.sqrt(len(nn))) if s > 0 else 0.0
        w = float(gg[gg > 0].sum()); l = float(-gg[gg < 0].sum())
        return dict(n=len(nn), mean=m, t=tt, pf=(w / l if l > 0 else float("inf")),
                    wr=float((gg > 0).mean()) * 100)
    return dict(n=n, mean_net=mean, t=t, pf=pf, wr=wr, skew=skew, tail_mean=tail,
                is_=sub(is_t), oos=sub(oos_t), symbols=sorted(set(t["symbol"] for t in trades)))

def gate_battery(trades, cls):
    """Full accept_candidate battery; returns verdict dict."""
    s = summarize(trades)
    if s is None:
        return dict(verdict="NO_TRADES", stats=None, gates={})
    cost = FLOOR.get(cls, 30)
    thr = 1.5 * cost / 100.0
    gates = {
        "net_edge": s["mean_net"] >= thr,
        "tail_pos": s["tail_mean"] > 0,
        "is_coverage": s["is_"]["n"] >= 30,
        "wr_or_skew": (s["wr"] >= 50 or abs(s["skew"]) < 2),
        "oos_n": s["oos"]["n"] >= 30,
    }
    verdict = "PASS" if all(gates.values()) else "FAIL"
    return dict(verdict=verdict, stats=s, gates=gates, cost=cost, threshold=thr)

def write_evidence(rid, trades, out=None):
    out = out or OUT
    path = os.path.join(out, f"evidence_{rid}.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        for t in trades:
            f.write(json.dumps(t) + "\n")
    return path

def load_evidence(rid, out=None):
    out = out or OUT
    p = os.path.join(out, f"evidence_{rid}.jsonl")
    rows = [json.loads(l) for l in open(p, encoding="utf-8")]
    rows.sort(key=lambda r: (r["entry_utc"], r.get("symbol", "")))
    return rows
