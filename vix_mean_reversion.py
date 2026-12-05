#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VIX Mean-Reversion Backtest
Strategy: when VIX > 30 (z-score > 2 over 60-day lookback), go long SPY for 5 days
"""

import yfinance as yf
import json
import numpy as np
from datetime import datetime, timedelta

def main():
    try:
        print("Downloading ^VIX and SPY data...")
        vix = yf.download("^VIX", start="2020-01-01", end="2026-12-31", progress=False)
        spy = yf.download("SPY", start="2020-01-01", end="2026-12-31", progress=False)
        
        # Extract Close prices - handle multi-column case
        if vix.ndim == 2 and vix.shape[1] > 1:
            vix_close = vix.iloc[:, 0]
        else:
            vix_close = vix["Close"]
        if spy.ndim == 2 and spy.shape[1] > 1:
            spy_close = spy.iloc[:, 0]
        else:
            spy_close = spy["Close"]
        
        vix = vix_close.astype(float)
        spy = spy_close.astype(float)
        
        print(f"VIX data: {vix.shape}, SPY data: {spy.shape}")
        
        # Calculate 60-day z-score of VIX
        vix_60d = vix.rolling(60).mean()
        vix_60d_std = vix.rolling(60).std()
        vix_zscore = (vix - vix_60d) / vix_60d_std
        
        # Generate signals: when VIX z-score > 2 AND VIX > 30
        signal = (vix_zscore > 2) & (vix > 30)
        
        print(f"Signal days (z>2 & VIX>30): {signal.sum()}")
        
        # Backtest: only enter on signal transitions (0->1)
        # Convert signal to integer (1 when signal is true, 0 otherwise)
        signal_int = signal.astype(int)
        
        # Find where signal changes from 0 to 1
        changes = signal_int.diff()
        entry_dates = signal_int[changes == 1].index.tolist()
        
        print(f"Entry dates (0->1 transitions): {len(entry_dates)}")
        
        # Backtest
        cash = 1.0
        trades = []
        cost_per_side = 0.05 / 10000  # 0.05 bps = 0.000005
        round_trip_cost = 2 * cost_per_side
        
        for entry_date in entry_dates:
            try:
                # Enter long SPY on signal transition day
                entry_price = float(spy.loc[entry_date])
                
                # Hold for 5 calendar days
                exit_date = entry_date + timedelta(days=5)
                # Find the closest market date >= exit_date
                exit_dates_list = [d for d in spy.index if d >= exit_date]
                if exit_dates_list:
                    exit_date = exit_dates_list[0]
                    exit_price = float(spy.loc[exit_date])
                else:
                    exit_date = spy.index[-1]
                    exit_price = float(spy.loc[exit_date])
                
                # Gross return
                gross_ret = (exit_price / entry_price) - 1.0
                
                # Cost
                net_ret = gross_ret - round_trip_cost
                
                cash *= (1 + net_ret)
                
                trades.append({
                    "entry_date": entry_date.strftime("%Y-%m-%d"),
                    "exit_date": exit_date.strftime("%Y-%m-%d"),
                    "entry_price": entry_price,
                    "exit_price": exit_price,
                    "gross_return": gross_ret,
                    "net_return": net_ret,
                    "cost": round_trip_cost,
                    "strategy": "vix_mean_reversion"
                })
            except Exception as e:
                print(f"Error on entry {entry_date}: {e}")
                import traceback
                traceback.print_exc()
                continue
        
        result = {
            "strategy": "vix_mean_reversion",
            "asset_class": "EQUITY",
            "benchmark": "SPY",
            "start_date": "2020-01-01",
            "end_date": "2026-12-31",
            "initial_capital": 1.0,
            "final_capital": round(cash, 6),
            "total_return": round(cash - 1.0, 6),
            "num_trades": len(trades),
            "trades": trades,
            "cost_per_side_bps": 0.05,
            "conventions": {
                "signal": "VIX z-score > 2 AND VIX > 30 over 60-day lookback",
                "hold_period": "5 days long SPY",
                "cost": "0.05 bps per side"
            }
        }
        
        with open("reports/vix_mean_reversion_ledger.json", "w") as f:
            json.dump(result, f, indent=2)
        
        print(f"Backtest complete: {len(trades)} trades, final capital: {cash:.6f}")
        print(f"Total return: {(cash - 1.0) * 100:.2f}%")
        print(f"Ledger written to reports/vix_mean_reversion_ledger.json")
        
    except Exception as e:
        print(f"Fatal error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()

