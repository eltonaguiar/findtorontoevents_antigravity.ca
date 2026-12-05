#!/usr/bin/env python3
"""
Additional strategy backtests using free data:
1. VRP_VIX_SHORT: Volatility risk premium - short VIX when VRP > 5
2. TED_SPREAD_REVERSION: TED spread z-score mean reversion
3. MA_CROSS_RIBBON_QQQ: Multi-MA ribbon on QQQ
"""
import json, os, sys, datetime as dt
import numpy as np
import pandas as pd
import yfinance as yf

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT_DIR = os.path.join(REPO, "reports")
COST_PER_SIDE = 0.05 / 10000  # 0.05 bps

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

# === Strategy 1: VRP_VIX_SHORT ===
def backtest_vrp_vix_short():
    """Short VIX when VRP (VIX - 20d realized vol) > 5, hold 10 days."""
    print("Downloading SPY and ^VIX data...")
    spy = yf.download("SPY", start="2020-01-01", end="2026-12-05", progress=False)
    vix = yf.download("^VIX", start="2020-01-01", end="2026-12-05", progress=False)
    if spy.empty or vix.empty:
        return []

    spy_close = spy["Close"].squeeze()
    vix_close = vix["Close"].squeeze()

    # Compute 20-day realized volatility from SPY returns
    spy_ret = spy_close.pct_change()
    realized_vol = spy_ret.rolling(20).std() * np.sqrt(252) * 100  # annualized, in %

    # Align VIX and realized vol
    aligned = pd.concat([vix_close, realized_vol], axis=1, keys=["vix", "rvol"]).dropna()
    vrp = aligned["vix"] - aligned["rvol"]

    trades = []
    hold_days = 10
    i = 0
    while i < len(aligned) - hold_days:
        if vrp.iloc[i] > 5:  # VRP > 5, short VIX
            entry_date = aligned.index[i]
            exit_idx = min(i + hold_days, len(aligned) - 1)
            exit_date = aligned.index[exit_idx]
            entry_px = aligned["vix"].iloc[i]
            exit_px = aligned["vix"].iloc[exit_idx]
            trade = make_trade("^VIX", "short", entry_date, entry_px, exit_date, exit_px)
            trades.append(trade)
            i = exit_idx + 1
        else:
            i += 1
    return trades

# === Strategy 2: TED_SPREAD_REVERSION ===
def backtest_ted_spread_reversion():
    """When TED spread z-score > 1.5, expect mean reversion (long risk / short safety)."""
    print("Downloading TED spread from FRED...")
    try:
        ted_url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=TEDRATE"
        ted = pd.read_csv(ted_url, index_col=0, parse_dates=True)
        ted.columns = ["ted_rate"]
        ted = ted[ted["ted_rate"] != "."]
        ted["ted_rate"] = ted["ted_rate"].astype(float)
    except Exception as e:
        print(f"Failed to download TED: {e}")
        return []

    print("Downloading SPY for trade execution...")
    spy = yf.download("SPY", start="2010-01-01", end="2026-12-05", progress=False)
    if spy.empty:
        return []
    spy_close = spy["Close"].squeeze()

    # Compute z-score of TED spread over 60-day lookback
    ted_lookback = ted["ted_rate"].rolling(60)
    ted_mean = ted_lookback.mean()
    ted_std = ted_lookback.std()
    ted_z = (ted["ted_rate"] - ted_mean) / ted_std.replace(0, np.nan)

    # Align with SPY
    aligned = pd.concat([ted_z, spy_close], axis=1, keys=["ted_z", "spy"]).dropna(subset=["spy"])

    trades = []
    hold_days = 30
    i = 60
    while i < len(aligned) - hold_days:
        z = aligned["ted_z"].iloc[i]
        if pd.notna(z) and z > 1.5:
            # TED spread elevated → long SPY (expect risk-on reversion)
            entry_date = aligned.index[i]
            exit_idx = min(i + hold_days, len(aligned) - 1)
            exit_date = aligned.index[exit_idx]
            entry_px = aligned["spy"].iloc[i]
            exit_px = aligned["spy"].iloc[exit_idx]
            trade = make_trade("SPY", "long", entry_date, entry_px, exit_date, exit_px)
            trades.append(trade)
            i = exit_idx + 1
        else:
            i += 1
    return trades

# === Strategy 3: MA_CROSS_RIBBON_QQQ ===
def backtest_ma_ribbon_qqq():
    """When QQQ price is above all MAs (20/50/100/200), go long. Exit when below 50-MA."""
    print("Downloading QQQ data...")
    qqq = yf.download("QQQ", start="2015-01-01", end="2026-12-05", progress=False)
    if qqq.empty:
        return []
    close = qqq["Close"].squeeze()

    ma20 = close.rolling(20).mean()
    ma50 = close.rolling(50).mean()
    ma100 = close.rolling(100).mean()
    ma200 = close.rolling(200).mean()

    trades = []
    i = 200
    in_position = False
    entry_idx = None
    while i < len(close):
        above_all = (close.iloc[i] > ma20.iloc[i] and close.iloc[i] > ma50.iloc[i] and
                     close.iloc[i] > ma100.iloc[i] and close.iloc[i] > ma200.iloc[i])
        below_50 = close.iloc[i] < ma50.iloc[i]

        if above_all and not in_position:
            entry_idx = i
            in_position = True
        elif below_50 and in_position:
            trade = make_trade("QQQ", "long",
                              qqq.index[entry_idx], close.iloc[entry_idx],
                              qqq.index[i], close.iloc[i])
            trades.append(trade)
            in_position = False
            entry_idx = None
        i += 1

    # Close any open position at end
    if in_position and entry_idx is not None:
        trade = make_trade("QQQ", "long",
                          qqq.index[entry_idx], close.iloc[entry_idx],
                          qqq.index[-1], close.iloc[-1])
        trades.append(trade)
    return trades

def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    strategies = [
        ("VRP_VIX_SHORT", backtest_vrp_vix_short, "^VIX", "EQUITY",
         "Short VIX when VRP (VIX - 20d realized vol) > 5, hold 10 days",
         "yfinance ^VIX + SPY daily OHLCV"),
        ("TED_SPREAD_REVERSION", backtest_ted_spread_reversion, "SPY", "BOND",
         "Long SPY when TED spread z-score > 1.5 (60-day lookback), 30d hold",
         "FRED TEDRATE + yfinance SPY daily"),
        ("MA_CROSS_RIBBON_QQQ", backtest_ma_ribbon_qqq, "QQQ", "EQUITY",
         "Long QQQ when price above 20/50/100/200 MA, exit below 50-MA",
         "yfinance QQQ daily OHLCV"),
    ]

    results = {}
    for sid, func, symbol, ac, rule, ds in strategies:
        print(f"\n=== Backtesting {sid} ===")
        try:
            trades = func()
            stats = compute_stats(trades)
            results[sid] = {
                "id": sid, "name": rule, "asset_class": ac, "symbol": symbol,
                "trades": trades, "stats": stats,
                "rule": rule, "data_source": ds,
                "code_path": "alpha_engine/backtest_additional_strategies.py",
                "data_kind": "BACKTEST",
            }
            ledger_path = os.path.join(REPORT_DIR, f"{sid.lower()}_ledger.json")
            with open(ledger_path, "w") as f:
                json.dump(results[sid], f, indent=2)
            print(f"  n={stats['n']}, mean={stats['mean_net_pct']}, t={stats['t_stat']}, PF={stats['pf']}")
            print(f"  Ledger: {ledger_path}")
        except Exception as e:
            print(f"  ERROR: {e}")
            import traceback
            traceback.print_exc()
            results[sid] = {"id": sid, "error": str(e), "trades": [], "stats": {"n": 0}}

    print("\n=== SUMMARY ===")
    for sid, data in results.items():
        s = data.get("stats", {})
        print(f"  {sid:30s} n={s.get('n', 0):4d}  mean={s.get('mean_net_pct', '?')}  t={s.get('t_stat', '?')}  PF={s.get('pf', '?')}")

    combined_path = os.path.join(REPORT_DIR, "additional_strategies_batch.json")
    with open(combined_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nCombined: {combined_path}")

if __name__ == "__main__":
    main()
