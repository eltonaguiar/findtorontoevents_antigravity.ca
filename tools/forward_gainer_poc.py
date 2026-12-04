#!/usr/bin/env python3
"""forward_gainer_poc.py — forward relative gainer strategy.

Selects the highest trailing 1-hour return among 3 symbols, then uses
a later completed minute close as reference entry. For EQUITY/CRYPTO/FOREX.

Used by copilot-gpt-6-luna-ml strategies (COP-GAINER-EQUITY, COP-GAINER-CRYPTO, COP-GAINER-FOREX).
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "cache" / "forward_gainer"
DATA_DIR.mkdir(parents=True, exist_ok=True)

SYMBOLS = {
    "EQUITY": ["SPY", "QQQ", "NVDA"],
    "CRYPTO": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
    "FOREX": ["EURUSD=X", "GBPUSD=X", "USDJPY=X"],
}

COST_BPS = {"EQUITY": 10, "CRYPTO": 20, "FOREX": 4}

def fetch_yfinance_intraday(symbol: str, days: int = 7) -> Optional[pd.DataFrame]:
    try:
        import yfinance as yf
        tkr = yf.Ticker(symbol)
        hist = tkr.history(period=f"{days}d", interval="1m")
        if hist.empty:
            return None
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        return hist[["Open", "High", "Low", "Close", "Volume"]]
    except Exception as e:
        print(f"[forward_gainer] {symbol}: {e}")
        return None

def fetch_binance_1m(symbol: str, limit: int = 10000) -> Optional[pd.DataFrame]:
    try:
        sym = symbol.upper().replace("-", "").replace("/", "")
        if not sym.endswith("USDT") and not sym.endswith("USD"):
            sym = sym + "USDT"
        url = f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval=1m&limit={limit}"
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
        print(f"[forward_gainer] Binance {symbol}: {e}")
        return None

def run_forward_gainer_backtest(data_dict: Dict[str, pd.DataFrame], asset_class: str,
                                lookback_hours: int = 1, cost_bps: float = 10) -> List[Dict]:
    """Run forward gainer backtest: pick top gainer over lookback, enter at next bar."""
    trades = []
    
    # Resample to 1-hour bars for lookback calculation
    hourly = {}
    for sym, df in data_dict.items():
        h = df.resample("1h").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
        h = h.dropna()
        hourly[sym] = h
    
    cost = cost_bps / 10000.0
    
    # Need all symbols to have same index for comparison
    common_idx = None
    for sym, h in hourly.items():
        if common_idx is None:
            common_idx = h.index
        else:
            common_idx = common_idx.intersection(h.index)
    
    common_idx = common_idx.sort_values()
    if len(common_idx) < lookback_hours + 10:
        return []
    
    for i in range(lookback_hours, len(common_idx) - 1):
        timestamp = common_idx[i]
        
        # Calculate lookback returns
        rets = {}
        for sym, h in hourly.items():
            if i < len(h):
                entry_idx = h.index.get_loc(timestamp)
                if entry_idx >= lookback_hours:
                    past_price = h["Close"].iloc[entry_idx - lookback_hours]
                    curr_price = h["Close"].iloc[entry_idx]
                    rets[sym] = (curr_price / past_price - 1) * 100
        
        if not rets:
            continue
        
        # Select highest return (even if negative)
        best_sym = max(rets, key=rets.get)
        best_ret = rets[best_sym]
        
        # Enter at next bar open
        next_timestamp = common_idx[i + 1]
        entry_price = data_dict[best_sym].loc[next_timestamp, "Open"]
        
        # Exit at next hourly close (1 hour hold)
        if i + 1 + 60 < len(common_idx):  # approximately 60 1-min bars = 1 hour
            exit_timestamp = common_idx[i + 1 + 60]
            exit_price = data_dict[best_sym].loc[exit_timestamp, "Close"]
        else:
            continue
        
        ret = (exit_price / entry_price - 1) - cost
        trades.append({
            "symbol": best_sym,
            "entry_ts": next_timestamp.isoformat(),
            "exit_ts": exit_timestamp.isoformat(),
            "entry_px": float(entry_price),
            "exit_px": float(exit_price),
            "hold_bars": 60,
            "net_pct": ret * 100,
            "lookback_ret_pct": best_ret,
            "reason": "TIME"
        })
    
    return trades

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--asset-class", choices=["EQUITY", "CRYPTO", "FOREX"], default="EQUITY")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--lookback", type=int, default=1)
    parser.add_argument("--output", type=str, default=None)
    args = parser.parse_args()
    
    symbols = SYMBOLS[args.asset_class]
    cost_bps = COST_BPS[args.asset_class]
    
    data_dict = {}
    for sym in symbols:
        if args.asset_class == "CRYPTO":
            from tools.hourly_bracket_trial import fetch_binance_1m
            df = fetch_binance_1m(sym, limit=100000)
        else:
            from tools.hourly_bracket_trial import fetch_yfinance_intraday
            df = fetch_yfinance_intraday(sym, args.days)
        
        if df is not None and len(df) > 100:
            data_dict[sym] = df
            print(f"  [{sym}] {len(df)} 1-min bars")
        else:
            print(f"  [{sym}] No data")
    
    if len(data_dict) < 2:
        print("Need at least 2 symbols with data")
        return
    
    trades = run_forward_gainer_backtest(data_dict, args.asset_class, args.lookback, cost_bps)
    
    if trades:
        n = len(trades)
        rets = [t["net_pct"] for t in trades]
        mean = np.mean(rets)
        var = np.var(rets, ddof=1) if n > 1 else 0
        t_stat = mean / np.sqrt(var / n) if var > 0 else 0
        wins = sum(1 for r in rets if r > 0)
        pf = sum(r for r in rets if r > 0) / abs(sum(r for r in rets if r <= 0)) if any(r <= 0 for r in rets) else np.inf
        
        print(f"\n=== FORWARD GAINER RESULTS ===")
        print(f"Asset class: {args.asset_class}")
        print(f"Symbols: {symbols}")
        print(f"Lookback: {args.lookback}h")
        print(f"n = {n}")
        print(f"mean = {mean:.4f}%")
        print(f"t = {t_stat:.2f}")
        print(f"PF = {pf:.2f}")
        print(f"WR = {wins/n:.1%}")
        
        if args.output:
            out = {
                "asset_class": args.asset_class,
                "symbols": symbols,
                "lookback_hours": args.lookback,
                "n": n,
                "mean_net_pct": mean,
                "t": t_stat,
                "pf": pf,
                "win_rate": wins/n,
                "trades": trades
            }
            with open(args.output, "w") as f:
                json.dump(out, f, indent=2, default=str)
            print(f"Saved to {args.output}")

if __name__ == "__main__":
    main()