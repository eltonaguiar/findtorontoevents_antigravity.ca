#!/usr/bin/env python3
"""Diagnostic: z_fade only in VIX>=25 (stress) regime vs VIX<25 (base filter).
Quantifies whether the VIX<25 edge is regime-conditional. Reuses sweep machinery."""
import json, math, os
import pandas as pd
import yfinance as yf

SYMBOLS = ["EURUSD=X", "GBPUSD=X", "NZDUSD=X", "USDCAD=X",
           "USDCHF=X", "AUDUSD=X", "USDJPY=X"]
START = "2019-01-01"
COST_BPS = 3.0

def fetch(sym, start, cache):
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, sym.replace("=", "_") + ".csv")
    if os.path.exists(path) and os.path.getsize(path) > 2000:
        df = pd.read_csv(path, index_col=0, parse_dates=True)
    else:
        df = yf.download(sym, start=start, auto_adjust=False, progress=False)
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] for c in df.columns]
        df = df[["Open", "High", "Low", "Close"]].dropna()
        df.to_csv(path)
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    df.index = idx
    return df.sort_index()

def metrics(trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    if n == 0:
        return {"n": 0}
    mean = sum(nets) / n
    sd = (sum((x - mean) ** 2 for x in nets) / (n - 1)) ** 0.5 if n > 1 else 0.0
    t = mean / (sd / math.sqrt(n)) if sd else None
    gains = sum(x for x in nets if x > 0)
    losses = abs(sum(x for x in nets if x <= 0))
    eq, peak, mdd = 1.0, 1.0, 0.0
    for x in nets:
        eq *= 1 + x / 100.0
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    worst = min(nets) if nets else 0
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "pf": round(gains / losses, 2) if losses else None,
            "win_pct": round(100.0 * sum(1 for x in nets if x > 0) / n, 1),
            "compounded_pct": round((eq - 1) * 100, 1),
            "max_dd_pct": round(mdd * 100, 1),
            "worst_trade_pct": round(worst, 3)}

def z_fade(df, vix_a, vix_mode, lookback=200, thresh=0.9):
    close = df["Close"].astype(float)
    z = (close - close.rolling(lookback).mean()) / close.rolling(lookback).std()
    trades, pos, entry_i = [], 0, None
    for i in range(lookback, len(df)):
        zi = z.iloc[i]
        if pd.isna(zi):
            continue
        vi = vix_a.iloc[i] if vix_a is not None else None
        if vi is not None and not pd.isna(vi):
            if vix_mode == "below25" and vi >= 25:
                continue
            if vix_mode == "over25" and vi < 25:
                continue
        if pos == 0:
            if zi <= -thresh:
                pos, entry_i = 1, i
            elif zi >= thresh:
                pos, entry_i = -1, i
        elif (pos == 1 and zi >= 0) or (pos == -1 and zi <= 0):
            ep, xp = float(close.iloc[entry_i]), float(close.iloc[i])
            gross = (xp / ep - 1.0) * 100.0 * pos
            trades.append({"net_pct": gross - COST_BPS / 100.0})
            pos = 0
    return trades

def main():
    cache = "/tmp/hub_var_cache"
    frames = {}
    for sym in SYMBOLS:
        try:
            frames[sym] = fetch(sym, START, cache)
        except Exception as e:
            print("FETCH FAILED", sym, e)
    try:
        vix = fetch("^VIX", START, cache + "_vix")
        vix = vix["Close"] if isinstance(vix, pd.DataFrame) else vix
    except Exception as e:
        print("VIX FAILED", e)
        vix = None

    results = {}
    for mode in ("below25", "over25", "all"):
        trades = []
        for s, df in frames.items():
            vix_a = vix.reindex(df.index).ffill() if vix is not None else None
            trades += z_fade(df, vix_a, mode if mode != "all" else "all")
        m = metrics(trades)
        m["mode"] = mode
        results[mode] = m
        print(json.dumps(m))

    path = "research/theory_lab/z_fade_vix_diagnostic.json"
    with open(path, "w") as f:
        json.dump(results, f, indent=2)
    print("saved", path)

if __name__ == "__main__":
    main()
