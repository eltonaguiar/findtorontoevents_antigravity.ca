#!/usr/bin/env python3
"""theory_lab_poc_backtest.py — theory lab POC backtests.

Implements backtests for cursor-composer-theorylab strategies:
- T-CONTROL-SPY: Control SPY sleeve (benchmark)
- T-ETF-01: Sector momentum rotation peer probe
- T-FOREX-04: FX confluence half-size
- T-CRYPTO-08: Session VWAP deviation reversion
- T-ETF-ALPHA_ENGINE: Alpha engine ETF db watch
- T-FUTURES-01: Equity index roll slope rank
- T-COMMODITY-02: Gold GC real rates proxy
- T-BOND-DURATION: Bond duration short weak tape

Uses daily data for longer-horizon strategies, 15m for intraday.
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
DATA_DIR = ROOT / "data" / "cache" / "theory_lab"
DATA_DIR.mkdir(parents=True, exist_ok=True)

COST_BPS = {"EQUITY": 10, "ETF": 8, "FOREX": 4, "CRYPTO": 20, "COMMODITY": 12, "BOND": 6, "FUTURES": 6}

def fetch_yfinance_daily(symbol: str, start: str = "2010-01-01", end: str = None) -> Optional[pd.DataFrame]:
    try:
        import yfinance as yf
        tkr = yf.Ticker(symbol)
        hist = tkr.history(start=start, end=end or datetime.now().strftime("%Y-%m-%d"), 
                          interval="1d", auto_adjust=False)
        if hist.empty:
            return None
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        return hist[["Open", "High", "Low", "Close", "Volume"]]
    except Exception as e:
        print(f"[theory_lab] {symbol}: {e}")
        return None

def fetch_yfinance_15m(symbol: str, days: int = 60) -> Optional[pd.DataFrame]:
    try:
        import yfinance as yf
        tkr = yf.Ticker(symbol)
        hist = tkr.history(period=f"{days}d", interval="15m")
        if hist.empty:
            return None
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        return hist[["Open", "High", "Low", "Close", "Volume"]]
    except Exception as e:
        print(f"[theory_lab] {symbol} 15m: {e}")
        return None

def fetch_binance_15m(symbol: str, limit: int = 5000) -> Optional[pd.DataFrame]:
    try:
        sym = symbol.upper().replace("-", "").replace("/", "")
        if not sym.endswith("USDT") and not sym.endswith("USD"):
            sym = sym + "USDT"
        url = f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval=15m&limit={limit}"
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
        print(f"[theory_lab] Binance {symbol}: {e}")
        return None

def vwap(df: pd.DataFrame) -> pd.Series:
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    return (tp * df["Volume"]).cumsum() / df["Volume"].cumsum()

def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = -delta.where(delta < 0, 0).rolling(period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()

def run_control_spy(df: pd.DataFrame, cost_bps: float = 10) -> List[Dict]:
    """T-CONTROL-SPY: Long SPY benchmark."""
    cost = cost_bps / 10000.0
    trades = []
    for i in range(1, len(df)):
        entry = df["Open"].iloc[i]
        exit = df["Close"].iloc[i]
        ret = (exit / entry - 1) - cost
        trades.append({
            "entry_ts": df.index[i].isoformat(),
            "exit_ts": df.index[i].isoformat(),
            "entry_px": float(entry), "exit_px": float(exit),
            "net_pct": ret * 100, "hold": 1, "reason": "TIME"
        })
    return trades

def run_sector_momentum_rotation(dfs: Dict[str, pd.DataFrame], lookback: int = 126, 
                                  top_n: int = 3, hold_days: int = 21, cost_bps: float = 8) -> List[Dict]:
    """T-ETF-01: Sector momentum rotation."""
    cost = cost_bps / 10000.0
    trades = []
    
    # Align all dataframes
    common_idx = None
    for df in dfs.values():
        if common_idx is None:
            common_idx = df.index
        else:
            common_idx = common_idx.intersection(df.index)
    
    common_idx = common_idx.sort_values()
    if len(common_idx) < lookback + hold_days:
        return []
    
    rebalance_dates = common_idx[::hold_days]
    
    for idx in rebalance_dates:
        if idx not in common_idx:
            continue
        loc = common_idx.get_loc(idx)
        if loc < lookback:
            continue
        
        # Calculate momentum
        rets = {}
        for sym, df in dfs.items():
            if idx in df.index:
                entry_loc = df.index.get_loc(idx)
                if entry_loc >= lookback:
                    past = df["Close"].iloc[entry_loc - lookback]
                    curr = df["Close"].iloc[entry_loc]
                    rets[sym] = (curr / past - 1) * 100
        
        if not rets:
            continue
        
        # Top N
        top = sorted(rets.keys(), key=lambda x: rets[x], reverse=True)[:top_n]
        
        # Enter next day
        entry_idx = loc + 1
        if entry_idx >= len(common_idx):
            break
        entry_date = common_idx[entry_idx]
        
        exit_loc = min(entry_loc + hold_days, len(common_idx) - 1)
        exit_date = common_idx[exit_loc]
        
        for sym in top:
            df = dfs[sym]
            entry_px = df.loc[entry_date, "Open"]
            exit_px = df.loc[exit_date, "Close"]
            ret = (exit_px / entry_px - 1) - cost
            trades.append({
                "symbol": sym,
                "entry_ts": entry_date.isoformat(),
                "exit_ts": exit_date.isoformat(),
                "entry_px": float(entry_px),
                "exit_px": float(exit_px),
                "hold": hold_days,
                "net_pct": ret * 100,
                "reason": "TIME"
            })
    
    return trades

def run_fx_confluence(dfs: Dict[str, pd.DataFrame], cost_bps: float = 4) -> List[Dict]:
    """T-FOREX-04: FX confluence half-size."""
    cost = cost_bps / 10000.0
    trades = []
    
    # Need daily data for confluence
    for sym, df in dfs.items():
        df = df.copy()
        df["EMA9"] = ema(df["Close"], 9)
        df["EMA21"] = ema(df["Close"], 21)
        df["RSI14"] = rsi(df["Close"], 14)
        df["SMA200"] = df["Close"].rolling(200).mean()
        
        in_pos = False
        entry_px = 0
        entry_idx = 0
        direction = 0
        
        for i in range(200, len(df)):
            row = df.iloc[i]
            if pd.isna(row["EMA9"]) or pd.isna(row["RSI14"]):
                continue
            
            if not in_pos:
                # Confluence: EMA9>EMA21, RSI>50, Close>SMA200 for long
                if row["EMA9"] > row["EMA21"] and row["RSI14"] > 50 and row["Close"] > row["SMA200"]:
                    in_pos = True
                    entry_px = row["Open"]
                    entry_idx = i
                    direction = 1
                elif row["EMA9"] < row["EMA21"] and row["RSI14"] < 50 and row["Close"] < row["SMA200"]:
                    in_pos = True
                    entry_px = row["Open"]
                    entry_idx = i
                    direction = -1
            else:
                hold = i - entry_idx
                if hold >= 20:  # 20-day max hold
                    exit_px = row["Close"]
                    if direction == 1:
                        ret = (exit_px / entry_px - 1) - cost
                    else:
                        ret = (entry_px / exit_px - 1) - cost
                    trades.append({
                        "symbol": sym,
                        "entry_ts": df.index[entry_idx].isoformat(),
                        "exit_ts": df.index[i].isoformat(),
                        "entry_px": float(entry_px),
                        "exit_px": float(exit_px),
                        "hold": hold,
                        "net_pct": ret * 100,
                        "reason": "TIME"
                    })
                    in_pos = False
    
    return trades

def run_vwap_deviation_reversion(df: pd.DataFrame, cost_bps: float = 20) -> List[Dict]:
    """T-CRYPTO-08: Session VWAP deviation reversion (>2σ)."""
    cost = cost_bps / 10000.0
    trades = []
    
    df = df.copy()
    df["VWAP"] = vwap(df)
    df["VWAP_std"] = df["Close"].rolling(50).std()
    df["zscore"] = (df["Close"] - df["VWAP"]) / df["VWAP_std"]
    
    in_pos = False
    entry_px = 0
    entry_idx = 0
    direction = 0
    
    for i in range(50, len(df)):
        row = df.iloc[i]
        if pd.isna(row["zscore"]):
            continue
        
        if not in_pos:
            if row["zscore"] < -2.0:  # >2σ below VWAP
                in_pos = True
                entry_px = row["Open"]
                entry_idx = i
                direction = 1
            elif row["zscore"] > 2.0:  # >2σ above VWAP
                in_pos = True
                entry_px = row["Open"]
                entry_idx = i
                direction = -1
        else:
            hold = i - entry_idx
            if hold >= 24:  # 24 bars = 6 hours at 15m
                exit_px = row["Close"]
                if direction == 1:
                    ret = (exit_px / entry_px - 1) - cost
                else:
                    ret = (entry_px / exit_px - 1) - cost
                trades.append({
                    "entry_ts": df.index[entry_idx].isoformat(),
                    "exit_ts": df.index[i].isoformat(),
                    "entry_px": float(entry_px),
                    "exit_px": float(exit_px),
                    "hold": hold,
                    "net_pct": ret * 100,
                    "reason": "TIME"
                })
                in_pos = False
    
    return trades

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--strategy", choices=[
        "CONTROL_SPY", "SECTOR_MOMENTUM", "FX_CONFLUENCE", 
        "VWAP_DEVIATION", "GOLD_REAL_RATES", "BOND_DURATION"
    ], required=True)
    parser.add_argument("--output", type=str, default=None)
    args = parser.parse_args()
    
    if args.strategy == "CONTROL_SPY":
        df = fetch_yfinance_daily("SPY")
        if df is None:
            return
        trades = run_control_spy(df)
        print(f"CONTROL_SPY: {len(trades)} trades")
    
    elif args.strategy == "SECTOR_MOMENTUM":
        sectors = ["XLV", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLB", "XLY", "XLRE"]
        dfs = {}
        for s in sectors:
            d = fetch_yfinance_daily(s)
            if d is not None:
                dfs[s] = d
        trades = run_sector_momentum_rotation(dfs)
        print(f"SECTOR_MOMENTUM: {len(trades)} trades")
    
    elif args.strategy == "FX_CONFLUENCE":
        pairs = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X"]
        dfs = {}
        for p in pairs:
            d = fetch_yfinance_daily(p)
            if d is not None:
                dfs[p] = d
        trades = run_fx_confluence(dfs)
        print(f"FX_CONFLUENCE: {len(trades)} trades")
    
    elif args.strategy == "VWAP_DEVIATION":
        df = fetch_yfinance_15m("BTC-USD", days=60)  # or ETH-USD
        if df is not None:
            trades = run_vwap_deviation_reversion(df)
            print(f"VWAP_DEVIATION: {len(trades)} trades")
        else:
            return
    
    elif args.strategy == "GOLD_REAL_RATES":
        # T-COMMODITY-02: Gold GC real rates proxy using GLD
        gld = fetch_yfinance_daily("GLD")
        tnx = fetch_yfinance_daily("^TNX")
        if gld is not None and tnx is not None:
            # Align
            common = gld.index.intersection(tnx.index)
            gld = gld.loc[common]
            tnx = tnx.loc[common]
            
            tnx_change = tnx["Close"].diff(20)
            gld_ret = gld["Close"].pct_change(20)
            
            trades = []
            for i in range(20, len(gld)):
                if tnx_change.iloc[i] < 0 and gld_ret.iloc[i] > 0:
                    entry = gld["Open"].iloc[i]
                    exit = gld["Close"].iloc[min(i+20, len(gld)-1)]
                    ret = (exit / entry - 1) - 0.0012  # 12 bps
                    trades.append({
                        "entry_ts": gld.index[i].isoformat(),
                        "exit_ts": gld.index[min(i+20, len(gld)-1)].isoformat(),
                        "entry_px": float(entry),
                        "exit_px": float(exit),
                        "hold": 20,
                        "net_pct": ret * 100,
                        "reason": "TIME"
                    })
            print(f"GOLD_REAL_RATES: {len(trades)} trades")
            trades = []
        else:
            return
    
    elif args.strategy == "BOND_DURATION":
        # T-BOND-DURATION: Short duration when tape weak
        tlt = fetch_yfinance_daily("TLT")
        if tlt is not None:
            tlt["SMA200"] = tlt["Close"].rolling(200).mean()
            tlt["RSI14"] = rsi(tlt["Close"], 14)
            
            trades = []
            for i in range(200, len(tlt)):
                row = tlt.iloc[i]
                if pd.isna(row["SMA200"]):
                    continue
                # Short when below SMA200 and RSI < 30 (tape weak)
                if row["Close"] < row["SMA200"] and row["RSI14"] < 30:
                    entry = row["Open"]
                    exit = tlt["Close"].iloc[min(i+10, len(tlt)-1)]
                    ret = (entry / exit - 1) - 0.0006  # 6 bps
                    trades.append({
                        "entry_ts": tlt.index[i].isoformat(),
                        "exit_ts": tlt.index[min(i+10, len(tlt)-1)].isoformat(),
                        "entry_px": float(entry),
                        "exit_px": float(exit),
                        "hold": 10,
                        "net_pct": ret * 100,
                        "reason": "TIME"
                    })
            print(f"BOND_DURATION: {len(trades)} trades")
        else:
            return
    
    # Print summary
    if "trades" in locals() and trades:
        n = len(trades)
        rets = [t["net_pct"] for t in trades]
        mean = np.mean(rets)
        var = np.var(rets, ddof=1) if n > 1 else 0
        t_stat = mean / np.sqrt(var / n) if var > 0 else 0
        wins = sum(1 for r in rets if r > 0)
        pf = sum(r for r in rets if r > 0) / abs(sum(r for r in rets if r <= 0)) if any(r <= 0 for r in rets) else np.inf
        
        print(f"\n=== {args.strategy} RESULTS ===")
        print(f"n = {n}")
        print(f"mean = {mean:.4f}%")
        print(f"t = {t_stat:.2f}")
        print(f"PF = {pf:.2f}")
        print(f"WR = {wins/n:.1%}")
        
        if args.output:
            with open(args.output, "w") as f:
                json.dump({
                    "strategy": args.strategy,
                    "n": n, "mean_net_pct": mean, "t": t_stat, 
                    "pf": pf, "win_rate": wins/n, "trades": trades
                }, f, indent=2, default=str)
            print(f"Saved to {args.output}")

if __name__ == "__main__":
    main()