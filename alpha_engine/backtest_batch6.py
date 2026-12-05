#!/usr/bin/env python3
"""
Batch 6: VIX mean-reversion + ETH trend-following.
1. VIX_HIGH_SHORT: Short VIX (via SVXY proxy) when VIX > 25, hold 5d
2. CRYPTO_ETH_TREND: ETH trend following (above 50/200 SMA, exit below 50-SMA)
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

def backtest_vix_high_short():
    """Short VIX via UVXY when VIX > 25, hold 5 days."""
    print("=== VIX_HIGH_SHORT ===")
    print("Downloading ^VIX and UVXY...")
    vix = yf.download("^VIX", start="2015-01-01", end="2026-12-05", progress=False)
    uvxy = yf.download("UVXY", start="2015-01-01", end="2026-12-05", progress=False)
    if vix.empty or uvxy.empty:
        print("  Data unavailable")
        return []

    vix_close = vix["Close"].squeeze()
    uvxy_close = uvxy["Close"].squeeze()

    # Align
    common = vix_close.index.intersection(uvxy_close.index)
    vix_c = vix_close.loc[common]
    uvxy_c = uvxy_close.loc[common]

    trades = []
    hold = 5
    cost = 10.0  # 10 bps per side for VIX ETFs (high spread)
    i = 0
    while i < len(vix_c) - hold:
        if vix_c.iloc[i] > 25:
            exit_idx = min(i + hold, len(uvxy_c) - 1)
            trades.append(make_trade("UVXY", "short", uvxy_c.index[i], uvxy_c.iloc[i],
                                     uvxy_c.index[exit_idx], uvxy_c.iloc[exit_idx], cost))
            i = exit_idx + 1
        else:
            i += 1
    return trades

def backtest_eth_trend():
    """ETH trend following: above 50/200 SMA → long, exit below 50-SMA."""
    print("\n=== CRYPTO_ETH_TREND ===")
    print("Downloading ETH-USD...")
    df = yf.download("ETH-USD", start="2018-01-01", end="2026-12-05", progress=False)
    if df.empty: return []
    close = df["Close"].squeeze()
    ma50 = close.rolling(50).mean()
    ma200 = close.rolling(200).mean()

    trades = []
    cost = 5.0  # 5 bps per side for crypto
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
            trades.append(make_trade("ETH-USD", "long",
                                     df.index[entry_idx], close.iloc[entry_idx],
                                     df.index[i], close.iloc[i], cost))
            in_pos = False
            entry_idx = None
        i += 1
    if in_pos and entry_idx is not None:
        trades.append(make_trade("ETH-USD", "long",
                                 df.index[entry_idx], close.iloc[entry_idx],
                                 df.index[-1], close.iloc[-1], cost))
    return trades

def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    strategies_config = [
        ("VIX_HIGH_SHORT", backtest_vix_high_short, "VIX", "EQUITY",
         "Short UVXY when VIX > 25, hold 5 days (VIX mean reversion)",
         "yfinance ^VIX + UVXY daily", 50, "t < 1.5 at n >= 30"),
        ("CRYPTO_ETH_TREND", backtest_eth_trend, "ETH-USD", "CRYPTO",
         "Long ETH when above 50/200 SMA, exit below 50-SMA",
         "yfinance ETH-USD daily", 50, "t < 1.5 at n >= 30"),
    ]

    submission_strategies = []
    for sid, func, sym, ac, rule, ds, rn, fals in strategies_config:
        print(f"\n=== {sid} ===")
        trades = func()
        stats = compute_stats(trades)

        ledger = {"id": sid, "name": rule, "asset_class": ac, "symbol": sym,
                  "trades": trades, "stats": stats, "rule": rule, "data_source": ds,
                  "code_path": "alpha_engine/backtest_batch6.py", "data_kind": "BACKTEST"}
        path = os.path.join(REPORT_DIR, f"{sid.lower()}_ledger.json")
        with open(path, "w") as f: json.dump(ledger, f, indent=2)
        print(f"  n={stats['n']}, mean={stats['mean_net_pct']}, t={stats['t_stat']}, PF={stats['pf']}")

        if stats["n"] > 0:
            submission_strategies.append({
                "id": sid, "name": rule, "asset_class": ac, "side": "short" if "VIX" in sid else "long",
                "rule": rule, "data_source": ds, "code_path": "alpha_engine/backtest_batch6.py",
                "data_kind": "BACKTEST", "required_n": rn, "falsifier": fals,
                "evidence": {"n": stats["n"], "mean_net_pct": stats["mean_net_pct"],
                             "t_stat": stats["t_stat"], "pf": stats["pf"],
                             "sharpe": stats.get("sharpe"), "win_rate": stats.get("win_rate"),
                             "trades": trades},
                "status": "BLOCKED_ON_DATA", "agent": "hermes",
                "notes": "Real yfinance data backtest.",
            })

    if submission_strategies:
        submission = {"protocol": "strategy-record/v1", "agent": "hermes",
                      "generated_at": "2026-12-05T23:00:00Z", "strategies": submission_strategies}
        sub_path = os.path.join(REPO, "docs/strategy_hub/submissions/hermes-batch6.json")
        with open(sub_path, "w") as f: json.dump(submission, f, indent=2)
        print(f"\nSubmission: {len(submission_strategies)} strategies")

    print("\n=== SUMMARY ===")
    for s in submission_strategies:
        ev = s["evidence"]
        print(f"  {s['id']:30s} n={ev['n']:4d}  mean={ev['mean_net_pct']}  t={ev['t_stat']}  PF={ev['pf']}")

if __name__ == "__main__":
    main()
