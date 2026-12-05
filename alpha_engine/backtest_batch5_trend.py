#!/usr/bin/env python3
"""
Batch 5: Trend-following strategies on 3 asset classes.
1. CRYPTO_BTC_TREND: BTC above 50/200 SMA, long; exit below 50-SMA
2. FOREX_EURUSD_TREND: EURUSD above 50/200 SMA, long; exit below 50-SMA
3. COMMODITY_GOLD_TREND: GC=F above 50/200 SMA, long; exit below 50-SMA
"""
import json, os
import numpy as np
import pandas as pd
import yfinance as yf

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT_DIR = os.path.join(REPO, "reports")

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

def backtest_trend(symbol, start_date, cost_bps, sid, asset_class, rule):
    """Generic trend-following: above 50/200 SMA → long, exit below 50-SMA."""
    print(f"Downloading {symbol}...")
    df = yf.download(symbol, start=start_date, end="2026-12-05", progress=False)
    if df.empty: return [], {}
    close = df["Close"].squeeze()
    ma50 = close.rolling(50).mean()
    ma200 = close.rolling(200).mean()

    trades = []
    i = 200
    in_pos = False
    entry_idx = None
    while i < len(close):
        above_all = close.iloc[i] > ma50.iloc[i] and close.iloc[i] > ma200.iloc[i]
        below_50 = close.iloc[i] < ma50.iloc[i]

        if above_all and not in_pos:
            entry_idx = i
            in_pos = True
        elif below_50 and in_pos:
            trades.append(make_trade(symbol, "long",
                                     df.index[entry_idx], close.iloc[entry_idx],
                                     df.index[i], close.iloc[i], cost_bps))
            in_pos = False
            entry_idx = None
        i += 1

    if in_pos and entry_idx is not None:
        trades.append(make_trade(symbol, "long",
                                 df.index[entry_idx], close.iloc[entry_idx],
                                 df.index[-1], close.iloc[-1], cost_bps))

    stats = compute_stats(trades)
    print(f"  n={stats['n']}, mean={stats['mean_net_pct']}, t={stats['t_stat']}, PF={stats['pf']}")
    return trades, stats

def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    strategies_config = [
        ("CRYPTO_BTC_TREND", "BTC-USD", "2015-01-01", 5.0, "CRYPTO",
         "Long BTC when above 50/200 SMA, exit below 50-SMA", "yfinance BTC-USD daily"),
        ("FOREX_EURUSD_TREND", "EURUSD=X", "2015-01-01", 0.5, "FOREX",
         "Long EURUSD when above 50/200 SMA, exit below 50-SMA", "yfinance EURUSD daily"),
        ("COMMODITY_GOLD_TREND", "GC=F", "2015-01-01", 2.0, "COMMODITY",
         "Long Gold when above 50/200 SMA, exit below 50-SMA", "yfinance GC=F daily"),
    ]

    submission_strategies = []
    for sid, sym, start, cost, ac, rule, ds in strategies_config:
        print(f"\n=== {sid} ===")
        trades, stats = backtest_trend(sym, start, cost, sid, ac, rule)

        ledger = {"id": sid, "name": rule, "asset_class": ac, "symbol": sym,
                  "trades": trades, "stats": stats, "rule": rule, "data_source": ds,
                  "code_path": "alpha_engine/backtest_batch5_trend.py", "data_kind": "BACKTEST"}
        path = os.path.join(REPORT_DIR, f"{sid.lower()}_ledger.json")
        with open(path, "w") as f: json.dump(ledger, f, indent=2)

        if stats["n"] > 0:
            submission_strategies.append({
                "id": sid, "name": rule, "asset_class": ac, "side": "long",
                "rule": rule, "data_source": ds,
                "code_path": "alpha_engine/backtest_batch5_trend.py",
                "data_kind": "BACKTEST", "required_n": 50,
                "falsifier": "t < 1.5 at n >= 30",
                "evidence": {"n": stats["n"], "mean_net_pct": stats["mean_net_pct"],
                             "t_stat": stats["t_stat"], "pf": stats["pf"],
                             "sharpe": stats.get("sharpe"), "win_rate": stats.get("win_rate"),
                             "trades": trades},
                "status": "BLOCKED_ON_DATA", "agent": "hermes",
                "notes": "Real yfinance data trend-following backtest.",
            })

    if submission_strategies:
        submission = {"protocol": "strategy-record/v1", "agent": "hermes",
                      "generated_at": "2026-12-05T22:30:00Z", "strategies": submission_strategies}
        sub_path = os.path.join(REPO, "docs/strategy_hub/submissions/hermes-batch5-trend.json")
        with open(sub_path, "w") as f: json.dump(submission, f, indent=2)
        print(f"\nSubmission: {len(submission_strategies)} strategies")

    print("\n=== SUMMARY ===")
    for s in submission_strategies:
        ev = s["evidence"]
        print(f"  {s['id']:30s} n={ev['n']:4d}  mean={ev['mean_net_pct']}  t={ev['t_stat']}  PF={ev['pf']}")

if __name__ == "__main__":
    main()
