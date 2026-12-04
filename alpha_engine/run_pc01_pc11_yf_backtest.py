#!/usr/bin/env python3
"""
PC-01 / PC-11 penny backtest on REAL yfinance daily data (59-symbol seed universe).

Signals are generated ONLY by the unmodified strategy classes:
  alpha_engine/pc01_volume_explosion_sub5.py        (PC-01)
  alpha_engine/pc11_cheap_oversold_uptrend.py       (PC-11)

Simulation (walk-forward, no lookahead):
  - signal evaluated on data through day t (inclusive)
  - entry  : close of day t (signal day)
  - exit   : intraday stop (-5%) or TP (+10%) if touched during the hold,
              else close after HOLD days (PC-01: 1d, PC-11: 5d)
  - costs  : 30 bps round-trip (15 bps per side applied to entry and exit)
  - gates  : price < $5 (strategy), liquidity >= $100K avg daily dollar volume,
              confidence >= 0.30 (harness RiskManager.filter_signal)

Output: pinned ledger JSON with per-trade records + derived stats.
Data: first run downloads from yfinance (sequential + retry to avoid rate
limits) and caches CSVs; re-runs read the cache, fully offline.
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
sys.path.insert(0, REPO_ROOT)

import yfinance as yf  # noqa: E402

from alpha_engine.pc01_volume_explosion_sub5 import PC01VolumeExplosionSub5Strategy  # noqa: E402
from alpha_engine.pc11_cheap_oversold_uptrend import PC11CheapOversoldUptrendStrategy  # noqa: E402
from alpha_engine.penny_stock_strategy_harness import SignalDirection  # noqa: E402

COST_BPS_RT = 30.0
COST_PER_SIDE = (COST_BPS_RT / 2.0) / 1e4          # 0.0015
MIN_DOLLAR_VOL = 100_000.0                          # harness RiskManager.min_daily_volume
MIN_CONFIDENCE = 0.30                               # harness RiskManager.filter_signal
DATA_PERIOD = "10y"
HOLD_DAYS = {"pc01_vol_explosion_sub5": 1, "pc11_cheap_oversold_uptrend": 5}


def load_universe(path):
    d = json.load(open(path, encoding="utf-8"))
    syms = d["symbols"]
    syms = [s.strip().upper() for s in syms if s and str(s).strip()]
    return syms


def _retry(fn, tries=6, base_wait=2.0):
    last = None
    for k in range(tries):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            last = e
            wait = base_wait * (2 ** k) + 0.5 * np.random.uniform()
            time.sleep(min(wait, 30))
    raise last


def fetch_symbol(sym, cache_dir):
    csv_path = os.path.join(cache_dir, f"{sym}.csv")
    if os.path.exists(csv_path):
        df = pd.read_csv(csv_path, index_col=0, parse_dates=True)
        df.index = pd.to_datetime(df.index)
        df.index.name = "date"
        return df, "cache"
    raw = _retry(lambda: yf.Ticker(sym).history(period=DATA_PERIOD, auto_adjust=False))
    if raw is None or raw.empty:
        return None, "empty"
    df = raw[["Open", "High", "Low", "Close", "Volume"]].copy()
    df.columns = ["open", "high", "low", "close", "volume"]
    df = df.dropna(subset=["close"])
    df.index = pd.to_datetime(df.index)
    if getattr(df.index, "tz", None) is not None:
        df.index = df.index.tz_convert("UTC").tz_localize(None)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df.index.name = "date"
    df.to_csv(csv_path, encoding="utf-8")
    return df, "download"


def fetch_all(symbols, cache_dir):
    os.makedirs(cache_dir, exist_ok=True)
    out, failures, src_counts = {}, [], {"download": 0, "cache": 0}
    for i, sym in enumerate(symbols):
        df, src = fetch_symbol(sym, cache_dir)
        if df is None:
            failures.append(sym)
            continue
        out[sym] = df
        src_counts[src] = src_counts.get(src, 0) + 1
        if i % 5 == 0:
            print(f"  data [{i+1}/{len(symbols)}] {sym} ({src}) rows={len(df)}", flush=True)
        time.sleep(0.35)
    return out, failures, src_counts


def build_context(df):
    """avg daily dollar volume (liquidity gate proxy)."""
    dollar_vol = (df["close"] * df["volume"]).tail(252)
    return {"avg_daily_volume_dollars": float(dollar_vol.mean() if len(dollar_vol) else 0.0)}


def run_strategy(strategy_cls, name, tickers, cache_dir, max_signals=0):
    strategy = strategy_cls()
    hold = HOLD_DAYS[name]
    trades = []
    diag = {"raw_signals": 0, "liquidity_rejected": 0, "confidence_rejected": 0,
            "insufficient_forward": 0, "filled": 0}
    for ticker in tickers:
        df = tickers[ticker]
        if len(df) < hold + 5:
            continue
        ctx = build_context(df)
        n = len(df)
        for i in range(n - hold):          # leave hold bars of forward data
            window = df.iloc[: i + 1]
            sig = strategy.generate_signal(ticker, window, ctx)
            if sig is None:
                continue
            diag["raw_signals"] += 1
            # ---- gates (harness RiskManager.filter_signal) ----
            if ctx["avg_daily_volume_dollars"] < MIN_DOLLAR_VOL:
                diag["liquidity_rejected"] += 1
                continue
            if sig.confidence < MIN_CONFIDENCE:
                diag["confidence_rejected"] += 1
                continue
            # ---- simulate trade ----
            entry_price = float(sig.entry_price)
            stop = float(sig.stop_loss)
            tp = float(sig.take_profit)
            entry_date = df.index[i]
            exit_price = exit_date = exit_reason = None
            for j in range(1, hold + 1):
                bar = df.iloc[i + j]
                if bar["low"] <= stop:
                    exit_price = stop * (1 - COST_PER_SIDE)
                    exit_date, exit_reason = df.index[i + j], "stop"
                    break
                if bar["high"] >= tp:
                    exit_price = tp * (1 - COST_PER_SIDE)
                    exit_date, exit_reason = df.index[i + j], "tp"
                    break
                if j == hold:
                    exit_price = float(bar["close"]) * (1 - COST_PER_SIDE)
                    exit_date, exit_reason = df.index[i + j], "hold"
            if exit_price is None:
                diag["insufficient_forward"] += 1
                continue
            entry_eff = entry_price * (1 + COST_PER_SIDE)
            net_ret = (exit_price - entry_eff) / entry_eff
            trades.append({
                "ticker": ticker,
                "entry_date": str(entry_date.date()),
                "exit_date": str(exit_date.date()),
                "entry_price": round(entry_price, 6),
                "exit_price": round(exit_price, 6),
                "net_return_pct": round(net_ret * 100.0, 6),
                "exit_reason": exit_reason,
                "hold_days": hold,
                "confidence": round(float(sig.confidence), 6),
            })
            diag["filled"] += 1
            if max_signals and len(trades) >= max_signals:
                return trades, diag
    return trades, diag


def compute_stats(trades):
    if not trades:
        return {"trades": 0, "mean_pct": 0.0, "median_pct": 0.0,
                "t_stat": 0.0, "pf": 0.0, "sharpe": 0.0,
                "max_dd_pct": 0.0, "win_rate": 0.0}
    r = np.array([t["net_return_pct"] for t in trades], dtype=float)
    n = len(r)
    mean = float(r.mean())
    std = float(r.std(ddof=1)) if n > 1 else 0.0
    t_stat = float(mean / (std / np.sqrt(n))) if std > 0 else 0.0
    wins = r[r > 0]
    losses = r[r <= 0]
    gross_w = float(wins.sum())
    gross_l = float(abs(losses.sum()))
    pf = (gross_w / gross_l) if gross_l > 0 else (999.99 if gross_w > 0 else 0.0)
    sharpe = float(mean / std * np.sqrt(252)) if std > 0 else 0.0
    eq = np.cumprod(1.0 + r / 100.0)       # compounded equity (geometric)
    peak = np.maximum.accumulate(eq)
    dd = np.where(peak > 0, (peak - eq) / peak, 0.0)
    maxdd = float(dd.max()) if len(dd) else 0.0
    return {
        "trades": n,
        "mean_pct": round(mean, 6),
        "median_pct": round(float(np.median(r)), 6),
        "t_stat": round(t_stat, 6),
        "pf": round(pf, 6),
        "sharpe": round(sharpe, 6),
        "max_dd_pct": round(maxdd * 100.0, 6),
        "win_rate": round(float((r > 0).mean()), 6),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--universe", default=os.path.join(REPO_ROOT, "data", "penny_universe_seed.json"))
    ap.add_argument("--cache", default=os.path.join(REPO_ROOT, "data", "research_cache", "penny_yf_daily"))
    ap.add_argument("--out", default=os.path.join(REPO_ROOT, "reports", "pc01_pc11_yf_backtest_ledger.json"))
    ap.add_argument("--fetch-only", action="store_true")
    args = ap.parse_args()

    universe = load_universe(args.universe)
    print(f"universe n={len(universe)}", flush=True)

    print("fetching data ...", flush=True)
    t0 = time.time()
    tickers, failures, src_counts = fetch_all(universe, args.cache)
    print(f"fetched {len(tickers)}/{len(universe)} symbols in {time.time()-t0:.1f}s "
          f"src={src_counts} failures={failures}", flush=True)
    if args.fetch_only:
        return

    results = {}
    for key, cls in [("pc01", PC01VolumeExplosionSub5Strategy),
                     ("pc11", PC11CheapOversoldUptrendStrategy)]:
        name = cls().name
        print(f"running {key} ({name}) ...", flush=True)
        trades, diag = run_strategy(cls, name, tickers, args.cache)
        stats = compute_stats(trades)
        results[key] = {"strategy": name, "stats": stats, "trades": trades, "diagnostics": diag}
        print(f"  {key}: {stats['trades']} trades mean={stats['mean_pct']}% "
              f"t={stats['t_stat']} PF={stats['pf']} Sharpe={stats['sharpe']} "
              f"maxDD={stats['max_dd_pct']}% diag={diag}", flush=True)

    ledger = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_source": "yfinance daily (auto_adjust=False)",
        "data_period": DATA_PERIOD,
        "universe_size": len(universe),
        "universe_file": "data/penny_universe_seed.json",
        "symbols_fetched": len(tickers),
        "symbol_failures": failures,
        "cost_bps_round_trip": COST_BPS_RT,
        "gates": {
            "price_lt_5": True,
            "min_avg_daily_dollar_vol": MIN_DOLLAR_VOL,
            "min_confidence": MIN_CONFIDENCE,
            "hold_days": HOLD_DAYS,
            "exit_priority": "intraday stop(-5%) > TP(+10%) > hold-end close",
            "entry": "close of signal day",
            "entry_exit_cost_per_side_bps": COST_BPS_RT / 2,
        },
        "stats_formulas": {
            "mean_pct": "mean of net per-trade returns (%)",
            "t_stat": "mean / (std/sqrt(n)) vs 0",
            "pf": "sum(wins)/abs(sum(losses)); 999.99 when no losses",
            "sharpe": "mean/std * sqrt(252) on net per-trade returns",
            "max_dd_pct": "max peak-to-trough drawdown of compounded equity (geometric)",
        },
        "pc01": results["pc01"],
        "pc11": results["pc11"],
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(ledger, f, indent=2)
    print(f"ledger written -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
