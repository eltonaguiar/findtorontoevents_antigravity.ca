#!/usr/bin/env python3
import yfinance as yf
import json
import traceback
from datetime import datetime, timedelta

def main():
    try:
        print("Downloading TLT and IEF data...")
        tlt = yf.download("TLT", start="2020-01-01", end="2026-12-31", progress=False)
        ief = yf.download("IEF", start="2020-01-01", end="2026-12-31", progress=False)
        
        tlt = tlt.iloc[:, 0].astype(float) if tlt.ndim > 1 else tlt["Close"].astype(float)
        ief = ief.iloc[:, 0].astype(float) if ief.ndim > 1 else ief["Close"].astype(float)
        
        print(f"TLT shape: {tlt.shape}, IEF shape: {ief.shape}")
        
        # 20-day returns
        tlt_20d = tlt.pct_change(20)
        ief_20d = ief.pct_change(20)
        
        # Signal: TLT 20d return > IEF 20d return by 1%
        signal = (tlt_20d - ief_20d) > 0.01
        # Reverse signal: IEF 20d return > TLT 20d return by 1%
        reverse_signal = (ief_20d - tlt_20d) > 0.01
        
        print(f"Long TLT short IEF signal days: {signal.sum()}")
        print(f"Long IEF short TLT signal days: {reverse_signal.sum()}")
        
        # Backtest
        tlt_returns = tlt.pct_change().fillna(0)
        ief_returns = ief.pct_change().fillna(0)
        
        cash = 1.0
        trades = []
        cost_per_side = 0.05 / 10000
        round_trip_cost = 2 * cost_per_side
        
        # Long TLT short IEF entries
        entry_dates = signal[signal == True].index
        
        # Transitions only
        entry_transitions = []
        prev = 0
        for d in entry_dates:
            cur = 1
            if prev == 0:
                entry_transitions.append(d)
            prev = cur
        
        print(f"Long TLT/IEF entry transitions: {len(entry_transitions)}")
        
        for entry_date in entry_transitions[:10]:
            try:
                entry_tlt = float(tlt.loc[entry_date])
                entry_ief = float(ief.loc[entry_date])
                
                exit_date = entry_date + timedelta(days=10)
                exit_dates_list = [d for d in tlt.index if d >= exit_date]
                if exit_dates_list:
                    exit_date = exit_dates_list[0]
                    exit_tlt = float(tlt.loc[exit_date])
                    exit_ief = float(ief.loc[exit_date])
                else:
                    exit_date = tlt.index[-1]
                    exit_tlt = float(tlt.loc[exit_date])
                    exit_ief = float(ief.loc[exit_date])
                
                tlt_ret = (exit_tlt / entry_tlt) - 1.0
                ief_ret = (exit_ief / entry_ief) - 1.0
                
                # Equal dollar neutral: 0.5 * tlt_ret - 0.5 * ief_ret
                gross_ret = 0.5 * (tlt_ret - ief_ret)
                
                net_ret = gross_ret - round_trip_cost
                
                cash *= (1 + net_ret)
                
                trades.append({
                    "entry_date": entry_date.strftime("%Y-%m-%d"),
                    "exit_date": exit_date.strftime("%Y-%m-%d"),
                    "entry_tlt_price": entry_tlt,
                    "exit_tlt_price": exit_tlt,
                    "entry_ief_price": entry_ief,
                    "exit_ief_price": exit_ief,
                    "tlt_return": tlt_ret,
                    "ief_return": ief_ret,
                    "gross_return": gross_ret,
                    "net_return": net_ret,
                    "cost": round_trip_cost,
                    "strategy": "treasury_duration_momentum",
                    "position": "long_tlt_short_ief"
                })
            except Exception as e:
                print(f"Error: {e}")
                continue
        
        # Reverse entries (long IEF short TLT)
        reverse_entries = reverse_signal[reverse_signal == True].index
        reverse_transitions = []
        prev = 0
        for d in reverse_entries:
            cur = 1
            if prev == 0:
                reverse_transitions.append(d)
            prev = cur
        
        print(f"Long IEF/short TLT entry transitions: {len(reverse_transitions)}")
        
        for entry_date in reverse_transitions[:10]:
            try:
                entry_tlt = float(tlt.loc[entry_date])
                entry_ief = float(ief.loc[entry_date])
                
                exit_date = entry_date + timedelta(days=10)
                exit_dates_list = [d for d in tlt.index if d >= exit_date]
                if exit_dates_list:
                    exit_date = exit_dates_list[0]
                    exit_tlt = float(tlt.loc[exit_date])
                    exit_ief = float(ief.loc[exit_date])
                else:
                    exit_date = tlt.index[-1]
                    exit_tlt = float(tlt.loc[exit_date])
                    exit_ief = float(ief.loc[exit_date])
                
                tlt_ret = (exit_tlt / entry_tlt) - 1.0
                ief_ret = (exit_ief / entry_ief) - 1.0
                
                # Long IEF short TLT: 0.5 * ief_ret - 0.5 * tlt_ret
                gross_ret = 0.5 * (ief_ret - tlt_ret)
                
                net_ret = gross_ret - round_trip_cost
                
                cash *= (1 + net_ret)
                
                trades.append({
                    "entry_date": entry_date.strftime("%Y-%m-%d"),
                    "exit_date": exit_date.strftime("%Y-%m-%d"),
                    "entry_tlt_price": entry_tlt,
                    "exit_tlt_price": exit_tlt,
                    "entry_ief_price": entry_ief,
                    "exit_ief_price": exit_ief,
                    "tlt_return": tlt_ret,
                    "ief_return": ief_ret,
                    "gross_return": gross_ret,
                    "net_return": net_ret,
                    "cost": round_trip_cost,
                    "strategy": "treasury_duration_momentum",
                    "position": "long_ief_short_tlt"
                })
            except Exception as e:
                print(f"Error: {e}")
                continue
        
        result = {
            "strategy": "treasury_duration_momentum",
            "asset_class": "BOND",
            "benchmark": "TLT/IEF",
            "start_date": "2020-01-01",
            "end_date": "2026-12-31",
            "initial_capital": 1.0,
            "final_capital": round(cash, 6),
            "total_return": round(cash - 1.0, 6),
            "num_trades": len(trades),
            "trades": trades,
            "cost_per_side_bps": 0.05,
            "conventions": {
                "signal": "TLT 20d return - IEF 20d return > 1% -> long TLT short IEF for 10 days; reverse when IEF 20d return - TLT 20d return > 1%",
                "hold_period": "10 days",
                "cost": "0.05 bps per side"
            }
        }
        
        with open("reports/treasury_duration_momentum_ledger.json", "w") as f:
            json.dump(result, f, indent=2)
        
        print(f"Backtest complete: {len(trades)} trades, final capital: {cash:.6f}")
        print(f"Total return: {(cash - 1.0) * 100:.2f}%")
        print(f"Ledger written to reports/treasury_duration_momentum_ledger.json")
        
    except Exception as e:
        print(f"Fatal error: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    main()

