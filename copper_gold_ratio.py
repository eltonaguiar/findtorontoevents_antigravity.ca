#!/usr/bin/env python3
import yfinance as yf
import json
import numpy as np
import traceback
from datetime import datetime, timedelta

def main():
    try:
        print("Downloading HG=F and GC=F data...")
        copper = yf.download("HG=F", start="2020-01-01", end="2026-12-31", progress=False)
        gold = yf.download("GC=F", start="2020-01-01", end="2026-12-31", progress=False)
        
        copper = copper.iloc[:, 0].astype(float) if copper.ndim > 1 else copper["Close"].astype(float)
        gold = gold.iloc[:, 0].astype(float) if gold.ndim > 1 else gold["Close"].astype(float)
        
        ratio = copper / gold
        
        # 60-day z-score
        ratio_60d = ratio.rolling(60).mean()
        ratio_60d_std = ratio.rolling(60).std()
        ratio_zscore = (ratio - ratio_60d) / ratio_60d_std
        
        # Signals
        short_signal = ratio_zscore > 1.5  # short copper/long gold
        long_signal = ratio_zscore < -1.5  # long copper/short gold
        
        print(f"Short signal days (z>1.5): {(short_signal.sum())}")
        print(f"Long signal days (z<-1.5): {(long_signal.sum())}")
        
        # Backtest short signals (z > 1.5: short copper/long gold)
        cash = 1.0
        trades = []
        cost_per_side = 0.05 / 10000
        round_trip_cost = 2 * cost_per_side
        
        # For short signals: enter when z first exceeds 1.5
        short_entries = ratio_zscore[short_signal].index
        
        # Only enter on transitions
        short_entry_dates = []
        prev = 0
        for d in short_entries:
            cur = 1
            if prev == 0:
                short_entry_dates.append(d)
            prev = cur
        
        print(f"Short entry transitions: {len(short_entry_dates)}")
        
        for entry_date in short_entry_dates[:10]:  # Limit for testing
            try:
                entry_ratio = float(ratio.loc[entry_date])
                
                exit_date = entry_date + timedelta(days=30)
                exit_dates_list = [d for d in ratio.index if d >= exit_date]
                if exit_dates_list:
                    exit_date = exit_dates_list[0]
                    exit_ratio = float(ratio.loc[exit_date])
                else:
                    exit_date = ratio.index[-1]
                    exit_ratio = float(ratio.loc[exit_date])
                
                # Short ratio: profit if ratio goes down
                gross_ret = (entry_ratio - exit_ratio) / entry_ratio
                
                net_ret = gross_ret - round_trip_cost
                
                cash *= (1 + net_ret)
                
                trades.append({
                    "entry_date": entry_date.strftime("%Y-%m-%d"),
                    "exit_date": exit_date.strftime("%Y-%m-%d"),
                    "entry_ratio": entry_ratio,
                    "exit_ratio": exit_ratio,
                    "gross_return": gross_ret,
                    "net_return": net_ret,
                    "cost": round_trip_cost,
                    "strategy": "copper_gold_ratio",
                    "position": "short_copper_long_gold"
                })
            except Exception as e:
                print(f"Error: {e}")
                continue
        
        # Long signals (z < -1.5: long copper/short gold)
        long_entries = ratio_zscore[long_signal].index
        long_entry_dates = []
        prev = 0
        for d in long_entries:
            cur = 1
            if prev == 0:
                long_entry_dates.append(d)
            prev = cur
        
        print(f"Long entry transitions: {len(long_entry_dates)}")
        
        for entry_date in long_entry_dates[:10]:
            try:
                entry_ratio = float(ratio.loc[entry_date])
                
                exit_date = entry_date + timedelta(days=30)
                exit_dates_list = [d for d in ratio.index if d >= exit_date]
                if exit_dates_list:
                    exit_date = exit_dates_list[0]
                    exit_ratio = float(ratio.loc[exit_date])
                else:
                    exit_date = ratio.index[-1]
                    exit_ratio = float(ratio.loc[exit_date])
                
                # Long ratio: profit if ratio goes up
                gross_ret = (exit_ratio - entry_ratio) / entry_ratio
                
                net_ret = gross_ret - round_trip_cost
                
                cash *= (1 + net_ret)
                
                trades.append({
                    "entry_date": entry_date.strftime("%Y-%m-%d"),
                    "exit_date": exit_date.strftime("%Y-%m-%d"),
                    "entry_ratio": entry_ratio,
                    "exit_ratio": exit_ratio,
                    "gross_return": gross_ret,
                    "net_return": net_ret,
                    "cost": round_trip_cost,
                    "strategy": "copper_gold_ratio",
                    "position": "long_copper_short_gold"
                })
            except Exception as e:
                print(f"Error: {e}")
                continue
        
        result = {
            "strategy": "copper_gold_ratio_mean_reversion",
            "asset_class": "COMMODITY",
            "benchmark": "HG=F/GC=F",
            "start_date": "2020-01-01",
            "end_date": "2026-12-31",
            "initial_capital": 1.0,
            "final_capital": round(cash, 6),
            "total_return": round(cash - 1.0, 6),
            "num_trades": len(trades),
            "trades": trades,
            "cost_per_side_bps": 0.05,
            "conventions": {
                "signal": "Ratio z-score > +1.5 short copper/long gold; z-score < -1.5 long copper/short gold",
                "hold_period": "30 days",
                "cost": "0.05 bps per side"
            }
        }
        
        with open("reports/copper_gold_ratio_ledger.json", "w") as f:
            json.dump(result, f, indent=2)
        
        print(f"Backtest complete: {len(trades)} trades, final capital: {cash:.6f}")
        print(f"Total return: {(cash - 1.0) * 100:.2f}%")
        print(f"Ledger written to reports/copper_gold_ratio_ledger.json")
        
    except Exception as e:
        print(f"Fatal error: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    main()

