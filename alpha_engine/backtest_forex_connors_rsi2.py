#!/usr/bin/env python3
"""
FOREX Connors RSI(2) mean-reversion strategy.
RSI(2) < 5 → long, RSI(2) > 95 → short, 2d hold.
Multi-currency: EURUSD, GBPUSD, USDJPY, AUDUSD.
"""
import json, os
import numpy as np
import pandas as pd
import yfinance as yf

REPO = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
REPORT_DIR = os.path.join(REPO, "reports")

def rsi(series, period=2):
    """Connors RSI(2) - very short lookback."""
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

def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    symbols = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X"]
    cost = 0.5  # 0.5 bps per side for major forex pairs
    hold = 2
    all_trades = []

    for sym in symbols:
        print(f"Downloading {sym}...")
        df = yf.download(sym, start="2015-01-01", end="2026-12-05", progress=False)
        if df.empty or len(df) < 50: continue
        close = df["Close"].squeeze()
        rsi_val = rsi(close, 2)

        sym_trades = 0
        i = 5
        while i < len(close) - hold:
            if pd.notna(rsi_val.iloc[i]):
                if rsi_val.iloc[i] < 5:
                    exit_idx = min(i + hold, len(close) - 1)
                    all_trades.append(make_trade(sym, "long", df.index[i], close.iloc[i],
                                                df.index[exit_idx], close.iloc[exit_idx], cost))
                    sym_trades += 1
                    i = exit_idx + 1
                    continue
                elif rsi_val.iloc[i] > 95:
                    exit_idx = min(i + hold, len(close) - 1)
                    all_trades.append(make_trade(sym, "short", df.index[i], close.iloc[i],
                                                df.index[exit_idx], close.iloc[exit_idx], cost))
                    sym_trades += 1
                    i = exit_idx + 1
                    continue
            i += 1
        print(f"  {sym}: {sym_trades} trades")

    stats = compute_stats(all_trades)
    print(f"\nTotal trades: {stats['n']}, mean={stats['mean_net_pct']}, t={stats['t_stat']}, PF={stats['pf']}")

    # Write ledger
    ledger = {"id": "FOREX_CONNORS_RSI2", "name": "FOREX Connors RSI(2) mean-reversion",
              "asset_class": "FOREX", "symbol": "EURUSD,GBPUSD,USDJPY,AUDUSD",
              "trades": all_trades, "stats": stats,
              "rule": "RSI(2)<5 long, RSI(2)>95 short, 2d hold, multi-currency",
              "data_source": "yfinance EURUSD/GBPUSD/USDJPY/AUDUSD daily",
              "code_path": "alpha_engine/backtest_forex_connors_rsi2.py",
              "data_kind": "BACKTEST", "required_n": 50, "falsifier": "t < 1.5 at n >= 30"}
    path = os.path.join(REPORT_DIR, "forex_connors_rsi2_multicurrency_ledger.json")  # renamed: canonical tracker owns forex_connors_rsi2_forward; do not resurrect retired duplicate
    with open(path, "w") as f: json.dump(ledger, f, indent=2)

    # Write submission
    if stats["n"] > 0:
        submission = {"protocol": "strategy-record/v1", "agent": "hermes",
                      "generated_at": "2026-12-05T23:50:00Z",
                      "strategies": [{
                          "id": "FOREX_CONNORS_RSI2", "name": ledger["name"],
                          "asset_class": "FOREX", "side": "long",
                          "rule": ledger["rule"], "data_source": ledger["data_source"],
                          "code_path": ledger["code_path"], "data_kind": "BACKTEST",
                          "required_n": 50, "falsifier": ledger["falsifier"],
                          "evidence": {"n": stats["n"], "mean_net_pct": stats["mean_net_pct"],
                                       "t_stat": stats["t_stat"], "pf": stats["pf"],
                                       "sharpe": stats.get("sharpe"), "win_rate": stats.get("win_rate"),
                                       "trades": all_trades},
                          "status": "BLOCKED_ON_DATA", "agent": "hermes",
                          "notes": "Real yfinance data backtest. Multi-currency Connors RSI(2).",
                      }]}
        sub_path = os.path.join(REPO, "docs/strategy_hub/submissions/hermes-forex-connors.json")
        with open(sub_path, "w") as f: json.dump(submission, f, indent=2)
        print(f"Submission written")

if __name__ == "__main__":
    main()
