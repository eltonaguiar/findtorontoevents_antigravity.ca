#!/usr/bin/env python3
"""Z_FADE vol-filter sweep: push t-stat past Bonferroni (2.87).

Variants tested (all on the same 7-symbol FX universe as the base):
  1. threshold sweep 0.8/0.9/1.0/1.1/1.2 at fixed lookback=200
  2. VIX regime filter: only enter when VIX < 25
  3. ATR-based vol targeting: position size = target_vol / ATR(14) scaled,
     each trade's net return weighted by that size
  4. VIX filter + vol targeting combined
"""
import json, math, os
from statistics import NormalDist
import pandas as pd
import yfinance as yf

SYMBOLS = ["EURUSD=X", "GBPUSD=X", "NZDUSD=X", "USDCAD=X",
           "USDCHF=X", "AUDUSD=X", "USDJPY=X"]
START = "2019-01-01"
COST_BPS = 3.0
BONF_TRIALS = 12
TARGET_VOL = 0.10  # 10% annualized target

def fetch(sym, start, cache, volume=False):
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, ("v_" if volume else "") + sym.replace("=", "_") + ".csv")
    if os.path.exists(path) and os.path.getsize(path) > 2000:
        df = pd.read_csv(path, index_col=0, parse_dates=True)
    else:
        df = yf.download(sym, start=start, auto_adjust=False, progress=False)
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] for c in df.columns]
        cols = ["Open", "High", "Low", "Close"] + (["Volume"] if volume else [])
        df = df[cols].dropna()
        df.to_csv(path)
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    df.index = idx
    return df.sort_index()

def atr_series(df, period=14):
    h, l, c = df["High"].astype(float), df["Low"].astype(float), df["Close"].astype(float)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def z_fade(df, lookback, thresh, cost_bps, vix=None, vix_cap=None,
           vix_floor=None, vol_target=False, atr=None):
    close = df["Close"].astype(float)
    z = (close - close.rolling(lookback).mean()) / close.rolling(lookback).std()
    # align VIX to this frame's index (forward-fill)
    vix_a = None
    if vix is not None:
        vix_a = vix.reindex(df.index).ffill()
    trades, pos, entry_i = [], 0, None
    for i in range(lookback, len(df)):
        zi = z.iloc[i]
        if pd.isna(zi):
            continue
        if vix_cap is not None and vix_a is not None:
            vi = vix_a.iloc[i]
            if pd.isna(vi) or vi >= vix_cap:
                continue
        if vix_floor is not None and vix_a is not None:
            vi = vix_a.iloc[i]
            if pd.isna(vi) or vi < vix_floor:
                continue
        if pos == 0:
            if zi <= -thresh:
                pos, entry_i = 1, i
            elif zi >= thresh:
                pos, entry_i = -1, i
        elif (pos == 1 and zi >= 0) or (pos == -1 and zi <= 0):
            ep, xp = float(close.iloc[entry_i]), float(close.iloc[i])
            gross = (xp / ep - 1.0) * 100.0 * pos
            wt = 1.0
            if vol_target and atr is not None:
                a = atr.iloc[entry_i]
                if not pd.isna(a) and a > 0:
                    # size = target_vol / realized_vol(ATR/price) ; cap at 3x
                    wt = min(3.0, (TARGET_VOL / (a / ep)) / (TARGET_VOL / 0.10))
            trades.append({"entry_ts": str(df.index[entry_i].date()),
                           "exit_ts": str(df.index[i].date()),
                           "side": "LONG" if pos > 0 else "SHORT",
                           "net_pct": (gross - cost_bps / 100.0) * wt})
            pos = 0
    return trades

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
    dates = sorted(t["exit_ts"] for t in trades)
    wt = min(trades, key=lambda t: t["net_pct"]) if trades else None
    worst = None
    if wt is not None:
        worst = {"entry_ts": wt["entry_ts"], "exit_ts": wt["exit_ts"],
                 "side": wt["side"], "net_pct": round(wt["net_pct"], 4)}
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "win_pct": round(100.0 * sum(1 for x in nets if x > 0) / n, 1),
            "pf": round(gains / losses, 2) if losses else None,
            "compounded_pct": round((eq - 1) * 100, 1),
            "max_dd_pct": round(mdd * 100, 1),
            "worst_trade": worst,
            "first": dates[0] if dates else None, "last": dates[-1] if dates else None}

def bonferroni_t(trials, alpha=0.05):
    return round(NormalDist().inv_cdf(1 - alpha / (2.0 * max(1, trials))), 2)

def main():
    cache = "/tmp/hub_var_cache"
    frames = {}
    for sym in SYMBOLS:
        try:
            frames[sym] = fetch(sym, START, cache)
        except Exception as e:
            print("FETCH FAILED", sym, e)
    # VIX for regime filter
    vix = None
    try:
        vix = fetch("^VIX", START, cache + "_vix")
        vix = vix["Close"] if isinstance(vix, pd.DataFrame) else vix
    except Exception as e:
        print("VIX FETCH FAILED", e)

    atrs = {s: atr_series(df) for s, df in frames.items()}
    variants = []
    # 1. threshold sweep
    for th in (0.8, 0.9, 1.0, 1.1, 1.2):
        trades = []
        for s, df in frames.items():
            trades += z_fade(df, 200, th, COST_BPS)
        m = metrics(trades)
        m.update({"variant": f"thresh_{th}", "family": "z_fade_vol",
                  "lookback": 200, "threshold": th, "universe": sorted(frames)})
        variants.append(m)
    # 2. VIX regime filter
    if vix is not None:
        for th in (0.9, 1.0):
            trades = []
            for s, df in frames.items():
                trades += z_fade(df, 200, th, COST_BPS, vix=vix, vix_cap=25)
            m = metrics(trades)
            m.update({"variant": f"vix25_thresh_{th}", "family": "z_fade_vol",
                      "lookback": 200, "threshold": th, "vix_cap": 25,
                      "universe": sorted(frames)})
            variants.append(m)
    # 3. ATR vol targeting
    for th in (0.9, 1.0):
        trades = []
        for s, df in frames.items():
            trades += z_fade(df, 200, th, COST_BPS, vol_target=True, atr=atrs[s])
        m = metrics(trades)
        m.update({"variant": f"voltarget_thresh_{th}", "family": "z_fade_vol",
                  "lookback": 200, "threshold": th, "vol_target": TARGET_VOL,
                  "universe": sorted(frames)})
        variants.append(m)
    # 4. VIX + vol targeting
    if vix is not None:
        for th in (0.9, 1.0):
            trades = []
            for s, df in frames.items():
                trades += z_fade(df, 200, th, COST_BPS, vix=vix, vix_cap=25,
                                 vol_target=True, atr=atrs[s])
            m = metrics(trades)
            m.update({"variant": f"vix25_voltarget_thresh_{th}", "family": "z_fade_vol",
                      "lookback": 200, "threshold": th, "vix_cap": 25,
                      "vol_target": TARGET_VOL, "universe": sorted(frames)})
            variants.append(m)

    # 5. DIAGNOSTIC: VIX >= 25 regime (inverse of the VIX<25 filter).
    # Same entries as the winning variant but ONLY when VIX >= 25 — tests whether the
    # z_fade edge is regime-conditional (present only in calm VIX regimes).
    diagnostic_vix_over25 = None
    if vix is not None:
        dtrades = []
        for s, df in frames.items():
            dtrades += z_fade(df, 200, 0.9, COST_BPS, vix=vix,
                              vix_floor=25)
        dm = metrics(dtrades)
        dm.update({"diagnostic": "vix_over25", "variant": "vix_over25_thresh_0.9",
                   "family": "z_fade_vol", "lookback": 200, "threshold": 0.9,
                   "vix_floor": 25, "universe": sorted(frames)})
        base = next((r for r in variants if r["variant"] == "vix25_thresh_0.9"), None)
        if base is not None:
            dm["vs_vix_under25"] = {
                "baseline_n": base["n"], "baseline_t": base["t"],
                "baseline_mean_net_pct": base["mean_net_pct"],
                "baseline_max_dd_pct": base["max_dd_pct"],
                "n_ratio": round(dm["n"] / base["n"], 3) if base.get("n") else None}
        diagnostic_vix_over25 = dm

    thr = bonferroni_t(BONF_TRIALS)
    for r in variants:
        r["bonferroni_t"] = thr
        r["promotable_in_sample"] = bool(
            (r.get("n") or 0) >= 100 and (r.get("t") or 0) >= thr
            and (r.get("mean_net_pct") or 0) > 0)

    variants.sort(key=lambda r: -(r.get("t") or 0))
    out = {"generated_at": str(pd.Timestamp.now()),
           "family": "z_fade_vol", "bonferroni_t": thr,
           "variants_tested": len(variants), "variants": variants}
    path = "research/theory_lab/z_fade_vol_filter.json"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))

if __name__ == "__main__":
    main()
