#!/usr/bin/env python3
"""hourly_bracket_trial.py — bracket trading on 5-minute bars.

Implements three bracket strategies for COP-EMA, COP-RSI, COP-PATTERN:
- EMA9/EMA21 crossover
- RSI14 mean reversion (RSI<30 long, RSI>70 short)
- Breakout/engulfing patterns

Used by copilot-gpt-6-luna-ml strategies (12 strategies across CRYPTO/EQUITY/FOREX).
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "cache" / "hourly_brackets"
DATA_DIR.mkdir(parents=True, exist_ok=True)

SYMBOLS = {
    "EQUITY": ["SPY", "QQQ", "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "JPM", "XOM", "PG", "MA"],
    "CRYPTO": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "ADAUSDT", "XRPUSDT"],
    "FOREX": ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X"],
}

COST_BPS = {"EQUITY": 10, "CRYPTO": 20, "FOREX": 4}

def fetch_yfinance_intraday(symbol: str, days: int = 30) -> Optional[pd.DataFrame]:
    """Fetch 5-minute bars from yfinance."""
    try:
        import yfinance as yf
        tkr = yf.Ticker(symbol)
        hist = tkr.history(period=f"{days}d", interval="5m")
        if hist.empty:
            return None
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        return hist[["Open", "High", "Low", "Close", "Volume"]]
    except Exception as e:
        print(f"[bracket] {symbol}: {e}")
        return None

def fetch_binance_5m(symbol: str, limit: int = 5000) -> Optional[pd.DataFrame]:
    """Fetch 5-minute bars from Binance."""
    try:
        sym = symbol.upper().replace("-", "").replace("/", "")
        if not sym.endswith("USDT") and not sym.endswith("USD"):
            sym = sym + "USDT"
        url = f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval=5m&limit={limit}"
        req = urllib.request.Request(url, headers={"User-Agent": "StratVarBot/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
        df = pd.DataFrame(data, columns=["ts", "open", "high", "low", "close", "volume", 
                                          "close_ts", "quote_vol", "trades", "taker_buy_base",
                                          "taker_buy_quote", "ignore"])
        df["ts"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
        df.set_index("ts", inplace=True)
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        return df[["open", "high", "low", "close", "volume"]].rename(
            columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"}
        )
    except Exception as e:
        print(f"[bracket] Binance {symbol}: {e}")
        return None

def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()

def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = -delta.where(delta < 0, 0).rolling(period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def is_bullish_engulfing(df: pd.DataFrame, idx: int) -> bool:
    if idx < 1:
        return False
    prev = df.iloc[idx - 1]
    curr = df.iloc[idx]
    return (prev["Close"] < prev["Open"]) and (curr["Close"] > curr["Open"]) and \
           (curr["Open"] < prev["Close"]) and (curr["Close"] > prev["Open"])

def is_bearish_engulfing(df: pd.DataFrame, idx: int) -> bool:
    if idx < 1:
        return False
    prev = df.iloc[idx - 1]
    curr = df.iloc[idx]
    return (prev["Close"] > prev["Open"]) and (curr["Close"] < curr["Open"]) and \
           (curr["Open"] > prev["Close"]) and (curr["Close"] < prev["Open"])

def run_bracket_backtest(df: pd.DataFrame, strategy_type: str, asset_class: str, 
                         tp_pct: float = 1.0, sl_pct: float = 0.5, max_hold_bars: int = 48) -> List[Dict]:
    """Run bracket backtest on 5-minute data."""
    trades = []
    in_position = False
    entry_price = 0.0
    entry_idx = 0
    direction = 0  # 1=long, -1=short
    
    cost = COST_BPS.get(asset_class, 10) / 10000.0
    
    for i in range(50, len(df)):
        row = df.iloc[i]
        
        if not in_position:
            signal = None
            if strategy_type == "EMA":
                # EMA9 crosses EMA21
                if row["EMA9"] > row["EMA21"] and df["EMA9"].iloc[i-1] <= df["EMA21"].iloc[i-1]:
                    signal = "LONG"
                elif row["EMA9"] < row["EMA21"] and df["EMA9"].iloc[i-1] >= df["EMA21"].iloc[i-1]:
                    signal = "SHORT"
            elif strategy_type == "RSI":
                if row["RSI14"] < 30:
                    signal = "LONG"
                elif row["RSI14"] > 70:
                    signal = "SHORT"
            elif strategy_type == "PATTERN":
                if is_bullish_engulfing(df, i):
                    signal = "LONG"
                elif is_bearish_engulfing(df, i):
                    signal = "SHORT"
            
            if signal:
                in_position = True
                entry_price = row["Open"]
                entry_idx = i
                direction = 1 if signal == "LONG" else -1
        else:
            hold_bars = i - entry_idx
            current_price = row["Close"]
            
            # Time exit
            if hold_bars >= max_hold_bars:
                exit_price = current_price
                if direction == 1:
                    ret = (exit_price / entry_price - 1) - cost
                else:
                    ret = (entry_price / exit_price - 1) - cost
                trades.append({
                    "entry_idx": entry_idx, "exit_idx": i, "entry_px": entry_price,
                    "exit_px": exit_price, "hold": hold_bars, "reason": "TIME",
                    "direction": direction, "net_pct": ret * 100
                })
                in_position = False
                direction = 0
                continue
            
            # TP/SL exit
            if direction == 1:
                ret = (current_price / entry_price - 1)
            else:
                ret = (entry_price / current_price - 1)
            
            if ret >= tp_pct / 100:
                exit_price = entry_price * (1 + tp_pct / 100) if direction == 1 else entry_price * (1 - tp_pct / 100)
                net_ret = tp_pct - cost * 100
                trades.append({
                    "entry_idx": entry_idx, "exit_idx": i, "entry_px": entry_price,
                    "exit_px": exit_price, "hold": hold_bars, "reason": "TP",
                    "direction": direction, "net_pct": net_ret
                })
                in_position = False
                direction = 0
                continue
            
            if ret <= -sl_pct / 100:
                exit_price = entry_price * (1 - sl_pct / 100) if direction == 1 else entry_price * (1 + sl_pct / 100)
                net_ret = -sl_pct - cost * 100
                trades.append({
                    "entry_idx": entry_idx, "exit_idx": i, "entry_px": entry_price,
                    "exit_px": exit_price, "hold": hold_bars, "reason": "SL",
                    "direction": direction, "net_pct": net_ret
                })
                in_position = False
                direction = 0
                continue
    
    return trades

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--asset-class", choices=["EQUITY", "CRYPTO", "FOREX"], default="EQUITY")
    parser.add_argument("--strategy", choices=["EMA", "RSI", "PATTERN"], default="EMA")
    parser.add_argument("--symbols", nargs="+", default=None)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--tp", type=float, default=1.0)
    parser.add_argument("--sl", type=float, default=0.5)
    parser.add_argument("--max-hold", type=int, default=48)
    parser.add_argument("--output", type=str, default=None)
    args = parser.parse_args()
    
    symbols = args.symbols or SYMBOLS[args.asset_class]
    
    all_trades = []
    for sym in symbols:
        if args.asset_class == "CRYPTO":
            df = fetch_binance_5m(sym, limit=10000)
        else:
            df = fetch_yfinance_intraday(sym, args.days)
        
        if df is None or len(df) < 100:
            print(f"  [{sym}] No data")
            continue
        
        # Add indicators
        df["EMA9"] = ema(df["Close"], 9)
        df["EMA21"] = ema(df["Close"], 21)
        df["RSI14"] = rsi(df["Close"], 14)
        
        trades = run_bracket_backtest(df, args.strategy, args.asset_class, args.tp, args.sl, args.max_hold)
        
        for t in trades:
            t["symbol"] = sym
            t["strategy"] = args.strategy
            t["asset_class"] = args.asset_class
        
        all_trades.extend(trades)
        print(f"  [{sym}] {len(trades)} trades")
    
    if all_trades:
        n = len(all_trades)
        rets = [t["net_pct"] for t in all_trades]
        mean = np.mean(rets)
        var = np.var(rets, ddof=1) if n > 1 else 0
        t_stat = mean / np.sqrt(var / n) if var > 0 else 0
        wins = sum(1 for r in rets if r > 0)
        pf = sum(r for r in rets if r > 0) / abs(sum(r for r in rets if r <= 0)) if any(r <= 0 for r in rets) else np.inf
        
        print(f"\n=== RESULTS ===")
        print(f"Strategy: {args.strategy} on {args.asset_class}")
        print(f"Symbols: {symbols}")
        print(f"n = {n}")
        print(f"mean = {mean:.4f}%")
        print(f"t = {t_stat:.2f}")
        print(f"PF = {pf:.2f}")
        print(f"WR = {wins/n:.1%}")
        
        if args.output:
            out = {
                "strategy": args.strategy,
                "asset_class": args.asset_class,
                "symbols": symbols,
                "n": n,
                "mean_net_pct": mean,
                "t": t_stat,
                "pf": pf,
                "win_rate": wins/n,
                "trades": all_trades
            }
            with open(args.output, "w") as f:
                json.dump(out, f, indent=2, default=str)
            print(f"Saved to {args.output}")

if __name__ == "__main__":
    main()