#!/usr/bin/env python3
"""
Batch 3 of additional strategies using free yfinance data:
1. TLT_OVERSOLD_BOUNCE: RSI<30 + above SMA200, 5d hold
2. SPY_GAP_FADE: gap >1% at open, fade to close
3. GOLD_SILVER_RATIO_MR: z-score mean reversion on GC=F/SI=F ratio
"""
import json, os, sys
import numpy as np
import pandas as pd
import yfinance as yf

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT_DIR = os.path.join(REPO, "reports")
COST_PER_SIDE = 0.05 / 10000

def rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def compute_stats(trades):
    if not trades:
        return {"n": 0, "mean_net_pct": None, "t_stat": None, "pf": None, "sharpe": None, "win_rate": None}
    returns = np.array([t["net_pct"] for t in trades])
    n = len(returns)
    mean = float(np.mean(returns))
    std = float(np.std(returns, ddof=1)) if n > 1 else 0.0
    t_stat = float(mean / (std / np.sqrt(n))) if std > 0 and n > 1 else 0.0
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else float('inf') if len(wins) > 0 else 0.0
    sharpe = float(mean / std * np.sqrt(252)) if std > 0 else 0.0
    win_rate = float(len(wins) / n) if n > 0 else 0.0
    return {"n": n, "mean_net_pct": round(mean, 6), "t_stat": round(t_stat, 3),
            "pf": round(pf, 3), "sharpe": round(sharpe, 3), "win_rate": round(win_rate, 3)}

def make_trade(symbol, side, entry_date, entry_px, exit_date, exit_px, cost_bps=0.05):
    mult = 1.0 if side == "long" else -1.0
    gross = (exit_px - entry_px) / entry_px * mult
    net = gross - cost_bps / 10000
    return {
        "symbol": symbol, "side": side,
        "entry_ts": pd.Timestamp(entry_date).strftime("%Y-%m-%d"),
        "exit_ts": pd.Timestamp(exit_date).strftime("%Y-%m-%d"),
        "entry_px": round(float(entry_px), 6),
        "exit_px": round(float(exit_px), 6),
        "net_pct": round(float(net), 6),
        "cost_bps_rt": round(cost_bps, 2),
    }

def backtest_tlt_oversold():
    """TLT RSI<30 + above SMA200, long for 5 days."""
    print("Downloading TLT...")
    df = yf.download("TLT", start="2015-01-01", end="2026-12-05", progress=False)
    if df.empty: return []
    close = df["Close"].squeeze()
    rsi_val = rsi(close, 14)
    sma200 = close.rolling(200).mean()

    trades = []
    hold = 5
    i = 200
    while i < len(close) - hold:
        if pd.notna(rsi_val.iloc[i]) and rsi_val.iloc[i] < 30 and close.iloc[i] > sma200.iloc[i]:
            exit_idx = min(i + hold, len(close) - 1)
            trades.append(make_trade("TLT", "long", df.index[i], close.iloc[i],
                                     df.index[exit_idx], close.iloc[exit_idx]))
            i = exit_idx + 1
        else:
            i += 1
    return trades

def backtest_spy_gap_fade():
    """SPY gap >1% at open, fade (short) to close."""
    print("Downloading SPY...")
    df = yf.download("SPY", start="2020-01-01", end="2026-12-05", interval="1d", progress=False)
    if df.empty: return []
    # Need Open and Close
    if "Open" not in df.columns: return []
    close = df["Close"].squeeze()
    opn = df["Open"].squeeze()
    prev_close = close.shift(1)
    gap_pct = (opn - prev_close) / prev_close

    trades = []
    for i in range(1, len(df)):
        if pd.notna(gap_pct.iloc[i]):
            if gap_pct.iloc[i] > 0.01:  # gap up >1%, short
                trades.append(make_trade("SPY", "short", df.index[i], opn.iloc[i],
                                         df.index[i], close.iloc[i]))
            elif gap_pct.iloc[i] < -0.01:  # gap down >1%, long
                trades.append(make_trade("SPY", "long", df.index[i], opn.iloc[i],
                                         df.index[i], close.iloc[i]))
    return trades

def backtest_gold_silver_ratio():
    """Gold/Silver ratio z-score mean reversion, 30d hold."""
    print("Downloading GC=F and SI=F...")
    gold = yf.download("GC=F", start="2015-01-01", end="2026-12-05", progress=False)
    silver = yf.download("SI=F", start="2015-01-01", end="2026-12-05", progress=False)
    if gold.empty or silver.empty: return []

    gc = gold["Close"].squeeze()
    si = silver["Close"].squeeze()
    ratio = gc / si

    lookback = 60
    ratio_mean = ratio.rolling(lookback).mean()
    ratio_std = ratio.rolling(lookback).std()
    z = (ratio - ratio_mean) / ratio_std.replace(0, np.nan)

    trades = []
    hold = 30
    i = lookback
    while i < len(ratio) - hold:
        if pd.notna(z.iloc[i]):
            if z.iloc[i] > 1.5:
                # Ratio too high → short gold, long silver
                exit_idx = min(i + hold, len(ratio) - 1)
                # Track as short gold
                trades.append(make_trade("GC=F", "short", gold.index[i], gc.iloc[i],
                                         gold.index[exit_idx], gc.iloc[exit_idx]))
                i = exit_idx + 1
                continue
            elif z.iloc[i] < -1.5:
                # Ratio too low → long gold, short silver
                exit_idx = min(i + hold, len(ratio) - 1)
                trades.append(make_trade("GC=F", "long", gold.index[i], gc.iloc[i],
                                         gold.index[exit_idx], gc.iloc[exit_idx]))
                i = exit_idx + 1
                continue
        i += 1
    return trades

def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    strategies = [
        ("TLT_OVERSOLD_BOUNCE", backtest_tlt_oversold, "TLT", "BOND",
         "Long TLT when RSI<30 and above SMA200, 5d hold",
         "yfinance TLT daily OHLCV", 100, "t < 1.5 at n >= 30"),
        ("SPY_GAP_FADE", backtest_spy_gap_fade, "SPY", "EQUITY",
         "Fade SPY gaps >1% at open, exit at close same day",
         "yfinance SPY daily OHLCV", 100, "t < 1.5 at n >= 50"),
        ("GOLD_SILVER_RATIO_MR", backtest_gold_silver_ratio, "GC=F", "COMMODITY",
         "Gold/Silver ratio z-score mean reversion, z>1.5 short gold, z<-1.5 long gold, 30d hold",
         "yfinance GC=F + SI=F daily OHLCV", 50, "t < 1.5 at n >= 30"),
    ]

    results = {}
    for sid, func, sym, ac, rule, ds, rn, fals in strategies:
        print(f"\n=== {sid} ===")
        try:
            trades = func()
            stats = compute_stats(trades)
            results[sid] = {"id": sid, "name": rule, "asset_class": ac, "symbol": sym,
                           "trades": trades, "stats": stats, "rule": rule, "data_source": ds,
                           "code_path": "alpha_engine/backtest_batch3.py",
                           "data_kind": "BACKTEST", "required_n": rn, "falsifier": fals}
            path = os.path.join(REPORT_DIR, f"{sid.lower()}_ledger.json")
            with open(path, "w") as f: json.dump(results[sid], f, indent=2)
            print(f"  n={stats['n']}, mean={stats['mean_net_pct']}, t={stats['t_stat']}, PF={stats['pf']}")
        except Exception as e:
            print(f"  ERROR: {e}")
            results[sid] = {"id": sid, "error": str(e), "trades": [], "stats": {"n": 0}}

    print("\n=== SUMMARY ===")
    for sid, data in results.items():
        s = data.get("stats", {})
        print(f"  {sid:30s} n={s.get('n', 0):4d}  mean={s.get('mean_net_pct', '?')}  t={s.get('t_stat', '?')}  PF={s.get('pf', '?')}")

    # Build submission
    submission_strategies = []
    for sid, data in results.items():
        if data.get("stats", {}).get("n", 0) > 0:
            s = data["stats"]
            submission_strategies.append({
                "id": sid, "name": data["name"], "asset_class": data["asset_class"],
                "side": "long", "rule": data["rule"], "data_source": data["data_source"],
                "code_path": data["code_path"], "data_kind": "BACKTEST",
                "required_n": data["required_n"], "falsifier": data["falsifier"],
                "evidence": {"n": s["n"], "mean_net_pct": s["mean_net_pct"],
                             "t_stat": s["t_stat"], "pf": s["pf"],
                             "sharpe": s.get("sharpe"), "win_rate": s.get("win_rate"),
                             "trades": data["trades"]},
                "status": "BLOCKED_ON_DATA", "agent": "hermes",
                "notes": "Real yfinance data backtest.",
            })
    if submission_strategies:
        submission = {"protocol": "strategy-record/v1", "agent": "hermes",
                      "generated_at": "2026-12-05T21:30:00Z", "strategies": submission_strategies}
        sub_path = os.path.join(REPO, "docs/strategy_hub/submissions/hermes-batch3.json")
        with open(sub_path, "w") as f: json.dump(submission, f, indent=2)
        print(f"\nSubmission: {len(submission_strategies)} strategies")

if __name__ == "__main__":
    main()
