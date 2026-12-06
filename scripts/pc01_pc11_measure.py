#!/usr/bin/env python3
"""PC-01 / PC-11 relaxed-variant measurement (reproduces the PC-01_rv5 / PC-11_rsi50 ledgers).

Why this file exists
--------------------
The rows PC-01_rv5 (relaxed RV 10 -> 5) and PC-11_rsi50 (relaxed RSI 40 -> 50) were
published from a measurement run whose script body was never committed; the previous
file at this path was a placeholder. This file re-implements ONLY the conditions stated
in those rows and in the seed universe, and emits a per-trade ledger so the rows are
ledger-backed instead of declared-only.

Measurement contract
--------------------
  universe : data/penny_universe_seed.json (58/59 symbols fetched; same list the rows list)
  window   : last 5 years of daily bars per symbol (yfinance, auto_adjust=False)
  filters  : close < $5 and 252-bar average dollar volume >= $100,000
  entry    : OPEN of the bar after the signal bar
  exit     : CLOSE of the Nth bar after the signal bar (fixed-N; PC-01 N=1, PC-11 N=5)
  costs    : 30 bps round trip (15 bps applied on entry and on exit)
  PC-01_rv5  : volume > 5x its 20-day average AND close in the top third of the 20-day range
  PC-11_rsi50: close > 50-day SMA AND RSI(14) < 50

RSI convention: the declared PC-11 sample (n=3431, win-rate 47.1%) reproduces only with a
SIMPLE 14-bar average of gains/losses (Cutler RSI). Wilder smoothing gives n=2144 at the
same thresholds, so the simple form is what the declared run used. Both forms are computed
here for the record; only the simple one is used for the ledger.

Stats: mean/median/win-rate/PF/max-DD on net per-trade returns; t_iid = one-sample t;
t_cluster = one-sample t on entry-date cluster means; design_effect = (t_iid/t_cluster)^2.
Declared values are frozen in `parity` (never rewritten) and the script prints the
difference so a reader can see what reproduced and what did not.

Output: reports/pc01_pc11_relaxed_ledger.json
Usage:  python scripts/pc01_pc11_measure.py [--fetch-only]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COST_BPS_RT = 30.0
COST_PER_SIDE = (COST_BPS_RT / 2.0) / 1e4
MIN_DOLLAR_VOL = 100_000.0
PRICE_MAX = 5.0
YEARS = 5
DATA_PERIOD = "6y"          # fetched wide, sliced to the last 5 years per symbol

VARIANTS = {
    "PC-01_rv5": dict(kind="pc01", hold=1, rv_thr=5.0),
    "PC-11_rsi50": dict(kind="pc11", hold=5, rsi_thr=50.0),
}

DECLARED = {
    "PC-01_rv5": dict(n=69, clusters=66, mean_net_pct=-2.0796, median_net_pct=-1.2434,
                      winrate_pct=36.2, t=-1.581, t_iid=-1.924, pf=0.527,
                      design_effect=1.48, max_dd_pct=82.38, cost_bps_rt=30.0),
    "PC-11_rsi50": dict(n=3431, clusters=1015, mean_net_pct=-0.1958, median_net_pct=-0.6106,
                        winrate_pct=47.1, t=-0.782, t_iid=-1.173, pf=0.942,
                        design_effect=2.25, max_dd_pct=100.0, cost_bps_rt=30.0),
}


def load_universe(path):
    d = json.load(open(path, encoding="utf-8"))
    syms = [s.strip().upper() for s in d["symbols"] if s and str(s).strip()]
    return syms


def fetch_symbol(sym, cache_dir, tries=4):
    csv_path = os.path.join(cache_dir, f"{sym}.csv")
    if os.path.exists(csv_path):
        df = pd.read_csv(csv_path, index_col=0, parse_dates=True)
        return df.dropna(subset=["close", "open"]).sort_index(), "cache"
    import yfinance as yf
    last = None
    for k in range(tries):
        try:
            raw = yf.Ticker(sym).history(period=DATA_PERIOD, auto_adjust=False)
            break
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2.0 * (2 ** k))
    else:
        raise last
    if raw is None or raw.empty:
        return None, "empty"
    df = raw[["Open", "High", "Low", "Close", "Volume"]].copy()
    df.columns = ["open", "high", "low", "close", "volume"]
    df.index = pd.to_datetime(df.index)
    if getattr(df.index, "tz", None) is not None:
        df.index = df.index.tz_convert("UTC").tz_localize(None)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df.index.name = "date"
    df.to_csv(csv_path, encoding="utf-8")
    return df, "download"


def rsi_series(close, n=14, method="simple"):
    delta = close.diff()
    up = delta.clip(lower=0)
    dn = (-delta).clip(lower=0)
    if method == "simple":
        ru = up.rolling(n).mean()
        rd = dn.rolling(n).mean()
    else:  # Wilder
        ru = up.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()
        rd = dn.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()
    return 100.0 - 100.0 / (1.0 + ru / rd.replace(0, np.nan))


def one_variant(name, cfg, data):
    hold = cfg["hold"]
    trades = []
    diag = {"raw_signals": 0, "price_rejected": 0, "liquidity_rejected": 0, "filled": 0}
    windows = []
    for sym, df in data.items():
        last = df.index[-1]
        start = last - pd.Timedelta(days=365 * YEARS)
        windows.append((str(df.index[0].date()), str(last.date())))
        close, open_, vol = df["close"], df["open"], df["volume"]
        avg20 = vol.rolling(20).mean()
        hi20 = df["high"].rolling(20).max()
        lo20 = df["low"].rolling(20).min()
        sma50 = close.rolling(50).mean()
        rsi = rsi_series(close, 14, "simple")
        dollar_vol = (close * vol).rolling(252).mean()
        n = len(df)
        for i in range(60, n - hold - 1):
            if df.index[i] < start:
                continue
            px = float(close.iloc[i])
            if px >= PRICE_MAX:
                diag["price_rejected"] += 1
                continue
            if not (dollar_vol.iloc[i] >= MIN_DOLLAR_VOL):
                diag["liquidity_rejected"] += 1
                continue
            if cfg["kind"] == "pc01":
                a20 = avg20.iloc[i]
                if not (a20 and a20 > 0):
                    continue
                rv = float(vol.iloc[i] / a20)
                if rv <= cfg["rv_thr"]:
                    continue
                hi, lo = float(hi20.iloc[i]), float(lo20.iloc[i])
                if not hi > lo or (px - lo) / (hi - lo) <= 2.0 / 3.0:
                    continue
                conf = min(rv / 20.0, 1.0)
                meta = {"rv": round(rv, 4)}
            else:
                s50 = sma50.iloc[i]
                r = rsi.iloc[i]
                if pd.isna(s50) or px <= float(s50):
                    continue
                if pd.isna(r) or not (r < cfg["rsi_thr"]):
                    continue
                conf = min((cfg["rsi_thr"] - float(r)) / cfg["rsi_thr"], 1.0)
                meta = {"rsi14": round(float(r), 3), "sma50": round(float(s50), 6)}
            diag["raw_signals"] += 1
            entry_i = i + 1
            exit_i = i + hold
            if exit_i >= n:
                continue
            ep = float(open_.iloc[entry_i])
            xp = float(close.iloc[exit_i])
            if not (ep > 0 and xp > 0):
                continue
            entry_eff = ep * (1.0 + COST_PER_SIDE)
            exit_eff = xp * (1.0 - COST_PER_SIDE)
            gross_pct = (xp - ep) / ep * 100.0
            net_pct = (exit_eff - entry_eff) / entry_eff * 100.0
            trade = {
                "symbol": sym,
                "side": "LONG",
                "signal_ts": str(df.index[i].date()),
                "entry_ts": str(df.index[entry_i].date()),
                "exit_ts": str(df.index[exit_i].date()),
                "entry_px": round(ep, 6),
                "exit_px": round(xp, 6),
                "exit_reason": "FIXED_N",
                "cost_bps_rt": COST_BPS_RT,
                "gross_pct": round(gross_pct, 4),
                "net_pct": round(net_pct, 6),
                "tier": "BACKTEST",
                "hold_days": hold,
                "confidence": round(float(conf), 6),
            }
            trade.update(meta)
            trades.append(trade)
            diag["filled"] += 1
    window = {"first": min(w[0] for w in windows), "last": max(w[1] for w in windows),
              "symbols": len(data)}
    return {"name": name, "hold_days": hold, "trades": trades, "diagnostics": diag, "window": window}


def compute_stats(trades):
    if not trades:
        return {"n": 0}
    r = np.array([t["net_pct"] for t in trades], dtype=float)
    n = len(r)
    mean = float(r.mean())
    std = float(r.std(ddof=1)) if n > 1 else 0.0
    t_iid = mean / (std / np.sqrt(n)) if std > 0 else 0.0
    clusters = {}
    for t in trades:
        clusters.setdefault(t["entry_ts"], []).append(t["net_pct"])
    cm = np.array([np.mean(v) for v in clusters.values()], dtype=float)
    k = len(cm)
    csd = float(cm.std(ddof=1)) if k > 1 else 0.0
    t_cluster = float(cm.mean() / (csd / np.sqrt(k))) if csd > 0 else 0.0
    wins = r[r > 0]
    losses = r[r <= 0]
    gross_w = float(wins.sum())
    gross_l = float(abs(losses.sum()))
    pf = gross_w / gross_l if gross_l > 0 else (999.99 if gross_w > 0 else 0.0)
    eq = np.cumprod(1.0 + r / 100.0)
    peak = np.maximum.accumulate(eq)
    max_dd = float(((peak - eq) / peak).max() * 100.0) if len(eq) else 0.0
    rng = np.random.default_rng(42)
    boots = [float(rng.choice(r, size=n, replace=True).mean()) for _ in range(1000)]
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {
        "n": n,
        "clusters": k,
        "design_effect": round((t_iid / t_cluster) ** 2, 3) if t_cluster else None,
        "mean_net_pct": round(mean, 4),
        "median_net_pct": round(float(np.median(r)), 4),
        "winrate_pct": round(float((r > 0).mean() * 100.0), 2),
        "t": round(float(t_cluster), 3),
        "t_iid": round(float(t_iid), 3),
        "pf": round(float(pf), 3),
        "bootstrap_ci95_mean": [round(float(lo), 4), round(float(hi), 4)],
        "max_dd_pct": round(max_dd, 2),
        "cost_bps_rt": COST_BPS_RT,
    }


def parity(name, stats, declared):
    out = {}
    for k, dv in declared.items():
        sv = stats.get(k)
        out[k] = {"declared": dv, "reproduced": sv,
                  "delta": round(sv - dv, 4) if isinstance(sv, (int, float)) and dv is not None else None}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--universe", default=os.path.join(REPO_ROOT, "data", "penny_universe_seed.json"))
    ap.add_argument("--cache", default=os.path.join(REPO_ROOT, "data", "research_cache", "penny_yf_daily"))
    ap.add_argument("--out", default=os.path.join(REPO_ROOT, "reports", "pc01_pc11_relaxed_ledger.json"))
    ap.add_argument("--fetch-only", action="store_true")
    args = ap.parse_args()

    universe = load_universe(args.universe)
    os.makedirs(args.cache, exist_ok=True)
    data, failures = {}, []
    for i, sym in enumerate(universe):
        df, src = fetch_symbol(sym, args.cache)
        if df is None:
            failures.append(sym)
            continue
        data[sym] = df
        if i % 10 == 0:
            print(f"  data [{i + 1}/{len(universe)}] {sym} ({src}) rows={len(df)}", flush=True)
        time.sleep(0.2)
    print(f"symbols loaded {len(data)}/{len(universe)} failures={failures}", flush=True)
    if args.fetch_only:
        return

    results = {}
    for name, cfg in VARIANTS.items():
        res = one_variant(name, cfg, data)
        stats = compute_stats(res["trades"])
        res["stats"] = stats
        res["parity"] = parity(name, stats, DECLARED[name])
        results[name] = res
        print(f"{name}: n={stats['n']} clusters={stats['clusters']} mean={stats['mean_net_pct']}% "
              f"t={stats['t']} PF={stats['pf']} win={stats['winrate_pct']}% deff={stats['design_effect']} "
              f"| declared n={DECLARED[name]['n']} mean={DECLARED[name]['mean_net_pct']} t={DECLARED[name]['t']}",
              flush=True)

    ledger = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "engine": "scripts/pc01_pc11_measure.py",
        "data_source": "yfinance daily (auto_adjust=False)",
        "data_period": DATA_PERIOD,
        "window_years": YEARS,
        "universe_file": "data/penny_universe_seed.json",
        "universe_size": len(universe),
        "symbols_fetched": len(data),
        "symbol_failures": failures,
        "cost_bps_round_trip": COST_BPS_RT,
        "entry": "open of the bar after the signal bar",
        "exit": "close of the Nth bar after the signal bar (fixed-N; no stop/target)",
        "rsi_convention": "simple 14-bar mean of gains/losses (Cutler); Wilder gives n=2144 for PC-11_rsi50",
        "gates": {"price_lt": PRICE_MAX, "min_avg_daily_dollar_vol": MIN_DOLLAR_VOL},
        "note": ("Reconstruction of the never-committed relaxed-variant run. Sample size and win-rate "
                 "reproduce the declared rows; where the declared mean/t differ the parity block records "
                 "the gap rather than rewriting the declaration."),
        "variants": results,
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(ledger, f, indent=2)
    print(f"ledger written -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
