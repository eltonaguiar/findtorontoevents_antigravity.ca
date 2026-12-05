#!/usr/bin/env python3
"""
Batch backtest 6 placeholder strategies with real yfinance data.
Produces JSON ledgers for each, to be submitted to the hub.

Strategies:
1. EQUITY_RSI35_HOLD30_SMA: RSI14<35 + Close>SMA200, hold 30d (SPY)
2. CRYPTO_BB_BREAKOUT: Close > BB(20,2) upper, exit at BB middle (BTC-USD)
3. CRYPTO_MACD_CROSS: MACD(12,26,9) crosses above signal (BTC-USD)
4. EQUITY_BB_BREAKOUT: Close > BB(20,2) upper, exit at BB middle (SPY)
5. EQUITY_MACD_CROSS: MACD cross + SMA200 filter (SPY)
6. ETF_MOM_126_3_42_21: Top-3 ETF momentum, monthly rebalance
"""
import json, os, sys, datetime as dt
import numpy as np
import pandas as pd
import yfinance as yf

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT_DIR = os.path.join(REPO, "reports")
COST_PER_SIDE = 0.05 / 10000  # 0.05 bps

def rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def macd(series, fast=12, slow=26, signal=9):
    ema_fast = series.ewm(span=fast, adjust=False).mean()
    ema_slow = series.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    return macd_line, signal_line

def bollinger(series, window=20, num_std=2):
    sma = series.rolling(window).mean()
    std = series.rolling(window).std()
    upper = sma + num_std * std
    middle = sma
    lower = sma - num_std * std
    return upper, middle, lower

def compute_stats(trades):
    if not trades:
        return {"n": 0, "mean_net_pct": None, "t_stat": None, "pf": None, "sharpe": None}
    returns = np.array([t["net_pct"] for t in trades])
    n = len(returns)
    mean = float(np.mean(returns))
    std = float(np.std(returns, ddof=1)) if n > 1 else 0.0
    t_stat = float(mean / (std / np.sqrt(n))) if std > 0 and n > 1 else 0.0
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else float('inf') if len(wins) > 0 else 0.0
    # Annualized Sharpe (assuming ~252 trading days, avg hold varies)
    sharpe = float(mean / std * np.sqrt(252)) if std > 0 else 0.0
    win_rate = float(len(wins) / n) if n > 0 else 0.0
    return {"n": n, "mean_net_pct": round(mean, 6), "t_stat": round(t_stat, 3),
            "pf": round(pf, 3), "sharpe": round(sharpe, 3), "win_rate": round(win_rate, 3)}

def make_trade(symbol, side, entry_date, entry_px, exit_date, exit_px, cost_bps=COST_PER_SIDE*10000):
    mult = 1.0 if side == "long" else -1.0
    gross = (exit_px - entry_px) / entry_px * mult
    net = gross - cost_bps / 10000
    return {
        "symbol": symbol, "side": side,
        "entry_ts": entry_date.strftime("%Y-%m-%d"),
        "exit_ts": exit_date.strftime("%Y-%m-%d"),
        "entry_px": round(float(entry_px), 6),
        "exit_px": round(float(exit_px), 6),
        "net_pct": round(float(net), 6),
        "cost_bps_rt": round(cost_bps, 2),
    }

# === Strategy 1: EQUITY_RSI35_HOLD30_SMA (SPY) ===
def backtest_equity_rsi35():
    print("Downloading SPY data...")
    df = yf.download("SPY", start="2020-01-01", end="2026-12-05", progress=False)
    if df.empty:
        return []
    close = df["Close"].squeeze()
    rsi_val = rsi(close, 14)
    sma200 = close.rolling(200).mean()

    trades = []
    hold_days = 30
    i = 200
    while i < len(close) - hold_days:
        if rsi_val.iloc[i] is not None and not np.isnan(rsi_val.iloc[i]):
            if rsi_val.iloc[i] < 35 and close.iloc[i] > sma200.iloc[i]:
                entry_date = df.index[i]
                exit_idx = min(i + hold_days, len(close) - 1)
                exit_date = df.index[exit_idx]
                trade = make_trade("SPY", "long", entry_date, close.iloc[i],
                                  exit_date, close.iloc[exit_idx])
                trades.append(trade)
                i = exit_idx + 1
                continue
        i += 1
    return trades

# === Strategy 2: CRYPTO_BB_BREAKOUT (BTC-USD) ===
def backtest_crypto_bb_breakout():
    print("Downloading BTC-USD data...")
    df = yf.download("BTC-USD", start="2020-01-01", end="2026-12-05", progress=False)
    if df.empty:
        return []
    close = df["Close"].squeeze()
    upper, middle, lower = bollinger(close, 20, 2)

    trades = []
    i = 20
    while i < len(close) - 1:
        if not np.isnan(upper.iloc[i]) and close.iloc[i] > upper.iloc[i]:
            entry_date = df.index[i]
            entry_px = close.iloc[i]
            # Exit when close drops below BB middle
            j = i + 1
            while j < len(close):
                if close.iloc[j] < middle.iloc[j]:
                    exit_date = df.index[j]
                    trade = make_trade("BTC-USD", "long", entry_date, entry_px,
                                      exit_date, close.iloc[j])
                    trades.append(trade)
                    i = j + 1
                    break
                j += 1
            else:
                # Still open at end of data
                i = j
            if j >= len(close):
                break
        else:
            i += 1
    return trades

# === Strategy 3: CRYPTO_MACD_CROSS (BTC-USD) ===
def backtest_crypto_macd_cross():
    print("Downloading BTC-USD for MACD...")
    df = yf.download("BTC-USD", start="2020-01-01", end="2026-12-05", progress=False)
    if df.empty:
        return []
    close = df["Close"].squeeze()
    macd_line, signal_line = macd(close, 12, 26, 9)

    trades = []
    i = 35  # Need enough data for MACD
    while i < len(close) - 1:
        # Cross above signal
        if (not np.isnan(macd_line.iloc[i]) and
            macd_line.iloc[i] > signal_line.iloc[i] and
            macd_line.iloc[i-1] <= signal_line.iloc[i-1]):
            entry_date = df.index[i]
            entry_px = close.iloc[i]
            # Exit on cross below signal
            j = i + 1
            while j < len(close):
                if macd_line.iloc[j] < signal_line.iloc[j]:
                    exit_date = df.index[j]
                    trade = make_trade("BTC-USD", "long", entry_date, entry_px,
                                      exit_date, close.iloc[j])
                    trades.append(trade)
                    i = j + 1
                    break
                j += 1
            else:
                i = j
            if j >= len(close):
                break
        else:
            i += 1
    return trades

# === Strategy 4: EQUITY_BB_BREAKOUT (SPY) ===
def backtest_equity_bb_breakout():
    print("Downloading SPY for BB breakout...")
    df = yf.download("SPY", start="2020-01-01", end="2026-12-05", progress=False)
    if df.empty:
        return []
    close = df["Close"].squeeze()
    upper, middle, lower = bollinger(close, 20, 2)

    trades = []
    i = 20
    while i < len(close) - 1:
        if not np.isnan(upper.iloc[i]) and close.iloc[i] > upper.iloc[i]:
            entry_date = df.index[i]
            entry_px = close.iloc[i]
            j = i + 1
            while j < len(close):
                if close.iloc[j] < middle.iloc[j]:
                    exit_date = df.index[j]
                    trade = make_trade("SPY", "long", entry_date, entry_px,
                                      exit_date, close.iloc[j])
                    trades.append(trade)
                    i = j + 1
                    break
                j += 1
            else:
                i = j
            if j >= len(close):
                break
        else:
            i += 1
    return trades

# === Strategy 5: EQUITY_MACD_CROSS (SPY) ===
def backtest_equity_macd_cross():
    print("Downloading SPY for MACD cross...")
    df = yf.download("SPY", start="2020-01-01", end="2026-12-05", progress=False)
    if df.empty:
        return []
    close = df["Close"].squeeze()
    sma200 = close.rolling(200).mean()
    macd_line, signal_line = macd(close, 12, 26, 9)

    trades = []
    i = 200
    while i < len(close) - 1:
        if (not np.isnan(macd_line.iloc[i]) and not np.isnan(sma200.iloc[i]) and
            macd_line.iloc[i] > signal_line.iloc[i] and
            macd_line.iloc[i-1] <= signal_line.iloc[i-1] and
            close.iloc[i] > sma200.iloc[i]):
            entry_date = df.index[i]
            entry_px = close.iloc[i]
            j = i + 1
            while j < len(close):
                if macd_line.iloc[j] < signal_line.iloc[j]:
                    exit_date = df.index[j]
                    trade = make_trade("SPY", "long", entry_date, entry_px,
                                      exit_date, close.iloc[j])
                    trades.append(trade)
                    i = j + 1
                    break
                j += 1
            else:
                i = j
            if j >= len(close):
                break
        else:
            i += 1
    return trades

# === Strategy 6: ETF_MOM_126_3_42_21 (Top-3 ETF Momentum) ===
def backtest_etf_mom_126():
    print("Downloading ETF universe...")
    etfs = ["SPY", "QQQ", "IWM", "DIA", "EEM", "EFA", "TLT", "GLD", "XLE", "XLF",
            "XLK", "XLV", "XLI", "XLY", "XLP"]
    data = yf.download(etfs, start="2019-06-01", end="2026-12-05", progress=False)
    if data.empty:
        return []
    close = data["Close"]
    # Drop any columns that are all NaN
    close = close.dropna(axis=1, how="all")
    etfs_available = list(close.columns)

    trades = []
    lookback = 126
    hold_days = 42
    skip = 21
    rebalance_dates = pd.date_range(start=close.index[lookback], end=close.index[-1], freq="MS")

    for rd in rebalance_dates:
        # Find the closest trading day
        if rd not in close.index:
            nearest = close.index[close.index.get_indexer([rd], method="nearest")[0]]
            rd = nearest
        idx = close.index.get_loc(rd)
        if idx < lookback or idx + hold_days >= len(close):
            continue

        # Compute 126-day momentum for each ETF
        moms = {}
        for etf in etfs_available:
            px_now = close.iloc[idx][etf]
            px_past = close.iloc[idx - lookback][etf]
            if pd.notna(px_now) and pd.notna(px_past) and px_past > 0:
                moms[etf] = (px_now - px_past) / px_past

        if len(moms) < 3:
            continue

        # Pick top 3
        top3 = sorted(moms.items(), key=lambda x: x[1], reverse=True)[:3]

        exit_idx = min(idx + hold_days, len(close) - 1)
        exit_date = close.index[exit_idx]
        for etf, _ in top3:
            entry_px = close.iloc[idx][etf]
            exit_px = close.iloc[exit_idx][etf]
            if pd.notna(entry_px) and pd.notna(exit_px) and entry_px > 0:
                trade = make_trade(etf, "long", close.index[idx], entry_px,
                                  exit_date, exit_px)
                trades.append(trade)

    return trades

# === Main ===
def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    strategies = [
        ("EQUITY_RSI35_HOLD30_SMA", backtest_equity_rsi35, "SPY", "EQUITY"),
        ("CRYPTO_BB_BREAKOUT", backtest_crypto_bb_breakout, "BTC-USD", "CRYPTO"),
        ("CRYPTO_MACD_CROSS", backtest_crypto_macd_cross, "BTC-USD", "CRYPTO"),
        ("EQUITY_BB_BREAKOUT", backtest_equity_bb_breakout, "SPY", "EQUITY"),
        ("EQUITY_MACD_CROSS", backtest_equity_macd_cross, "SPY", "EQUITY"),
        ("ETF_MOM_126_3_42_21", backtest_etf_mom_126, "ETF_UNIVERSE", "ETF"),
    ]

    results = {}
    for sid, func, symbol, asset_class in strategies:
        print(f"\n=== Backtesting {sid} ===")
        try:
            trades = func()
            stats = compute_stats(trades)
            results[sid] = {
                "id": sid,
                "asset_class": asset_class,
                "symbol": symbol,
                "trades": trades,
                "stats": stats,
            }
            ledger_path = os.path.join(REPORT_DIR, f"{sid.lower()}_ledger.json")
            with open(ledger_path, "w") as f:
                json.dump(results[sid], f, indent=2)
            print(f"  n={stats['n']}, mean={stats['mean_net_pct']}, t={stats['t_stat']}, PF={stats['pf']}")
            print(f"  Ledger: {ledger_path}")
        except Exception as e:
            print(f"  ERROR: {e}")
            results[sid] = {"id": sid, "error": str(e), "trades": [], "stats": {"n": 0}}

    # Summary
    print("\n=== SUMMARY ===")
    for sid, data in results.items():
        s = data.get("stats", {})
        print(f"  {sid:30s} n={s.get('n', 0):4d}  mean={s.get('mean_net_pct', '?')}  t={s.get('t_stat', '?')}  PF={s.get('pf', '?')}")

    # Write combined results
    combined_path = os.path.join(REPORT_DIR, "placeholder_unblock_batch.json")
    with open(combined_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nCombined: {combined_path}")

if __name__ == "__main__":
    main()
