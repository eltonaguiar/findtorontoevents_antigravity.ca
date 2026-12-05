#!/usr/bin/env python3
"""Backtest new BOND strategies: rate anticipation, credit momentum, dual momentum."""
import yfinance as yf
import pandas as pd
import json, numpy as np
from scipy import stats
from datetime import datetime

COST = 0.0005 * 2  # 5bps per side

def compute_stats(returns, n_trades, cost_per_trade=0.0):
    if len(returns) == 0:
        return {"n": 0}
    mean_ret = float(returns.mean() * 100)
    std_ret = float(returns.std() * 100)
    t_stat = float(stats.ttest_1samp(returns, 0).statistic) if std_ret > 0 else 0
    p_val = float(stats.ttest_1samp(returns, 0).pvalue) if std_ret > 0 else 1
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else float('inf')
    # Sharpe (annualized, daily bars)
    sharpe = float(mean_ret / std_ret * np.sqrt(252)) if std_ret > 0 else 0
    # Max drawdown
    cum = (1 + returns).cumprod()
    rolling_max = cum.expanding().max()
    dd = (cum - rolling_max) / rolling_max
    max_dd = float(dd.min() * 100)
    return {
        "n": int(n_trades),
        "mean_pct": round(mean_ret, 4),
        "t": round(t_stat, 3),
        "p": round(p_val, 4),
        "PF": round(pf, 3),
        "Sharpe": round(sharpe, 3),
        "maxDD_pct": round(max_dd, 2),
    }

def download_clean(ticker, start="2010-01-01"):
    data = yf.download(ticker, start=start, progress=False)
    close = data["Close"].squeeze().dropna()
    return close

results = {}

# Strategy 1: BOND_RATE_ANTICIPATION
# Long TLT when 10y yield (proxy: ^TNX) is below its 200d MA (falling rate env)
# Short TLT when above 200d MA (rising rate env)
print("=" * 60)
print("Strategy 1: BOND_RATE_ANTICIPATION")
print("=" * 60)
tlt = download_clean("TLT")
tnx = download_clean("^TNX")  # 10-year treasury yield
tnx_ma200 = tnx.rolling(200).mean()
# Align
common_idx = tlt.index.intersection(tnx.index)
tlt = tlt.loc[common_idx]
tnx = tnx.loc[common_idx]
tnx_ma200 = tnx_ma200.loc[common_idx]

signal = pd.Series(0, index=common_idx)
signal[tnx < tnx_ma200] = 1  # long TLT when yields falling
signal[tnx > tnx_ma200] = -1  # short TLT when yields rising
signal = signal.shift(1)  # lag 1 day

tlt_ret = tlt.pct_change()
strat_ret = signal * tlt_ret
# Apply costs on signal changes
turnover = signal.diff().abs().fillna(0)
strat_ret = strat_ret - turnover * COST

# Compute per-trade returns (each signal change = new trade)
trades = []
current_pos = 0
entry_date = None
for i in range(1, len(signal)):
    pos = signal.iloc[i]
    if pos != current_pos:
        if current_pos != 0 and entry_date is not None:
            # Close trade
            trade_ret = float((tlt.iloc[i] / tlt.iloc[entry_date] - 1) * current_pos)
            trade_ret -= COST
            trades.append({"entry_date": str(tlt.index[entry_date].date()), 
                          "exit_date": str(tlt.index[i].date()),
                          "side": "LONG" if current_pos > 0 else "SHORT",
                          "net_pct": round(trade_ret * 100, 4)})
        current_pos = pos
        entry_date = i

# Close last trade
if current_pos != 0 and entry_date is not None:
    trade_ret = float((tlt.iloc[-1] / tlt.iloc[entry_date] - 1) * current_pos)
    trade_ret -= COST
    trades.append({"entry_date": str(tlt.index[entry_date].date()),
                  "exit_date": str(tlt.index[-1].date()),
                  "side": "LONG" if current_pos > 0 else "SHORT",
                  "net_pct": round(trade_ret * 100, 4)})

import pandas as pd
trade_returns = pd.Series([t["net_pct"] / 100 for t in trades])
stats1 = compute_stats(trade_returns, len(trades))
print(f"n={stats1['n']}, mean={stats1['mean_pct']}%, t={stats1['t']}, PF={stats1['PF']}, Sharpe={stats1['Sharpe']}, maxDD={stats1['maxDD_pct']}%")

# OOS split
is_trades = [t for t in trades if t["entry_date"] < "2024-01-01"]
oos_trades = [t for t in trades if t["entry_date"] >= "2024-01-01"]
is_ret = pd.Series([t["net_pct"] / 100 for t in is_trades])
oos_ret = pd.Series([t["net_pct"] / 100 for t in oos_trades])
if len(is_trades) > 0:
    is_stats = compute_stats(is_ret, len(is_trades))
    print(f"  IS: n={is_stats['n']}, mean={is_stats['mean_pct']}%, t={is_stats['t']}, PF={is_stats['PF']}")
if len(oos_trades) > 0:
    oos_stats = compute_stats(oos_ret, len(oos_trades))
    print(f"  OOS: n={oos_stats['n']}, mean={oos_stats['mean_pct']}%, t={oos_stats['t']}, PF={oos_stats['PF']}")
else:
    print("  OOS: n=0 INCONCLUSIVE")

results["BOND_RATE_ANTICIPATION"] = {"stats": stats1, "trades": trades}

# Strategy 2: BOND_CREDIT_MOMENTUM
# Long HYG when HYG 63d return > TLT 63d return (risk-on credit)
# Long TLT when TLT 63d return > HYG 63d return (risk-off flight to quality)
print("\n" + "=" * 60)
print("Strategy 2: BOND_CREDIT_MOMENTUM")
print("=" * 60)
hyg = download_clean("HYG")
common = hyg.index.intersection(tlt.index)
hyg = hyg.loc[common]
tlt = tlt.loc[common]

hyg_mom = hyg.pct_change(63)
tlt_mom = tlt.pct_change(63)
signal2 = pd.Series(0, index=common)
signal2[hyg_mom > tlt_mom] = 1  # long HYG
signal2[tlt_mom > hyg_mom] = 2  # long TLT
signal2 = signal2.shift(1)

trades2 = []
current_pos = 0
entry_date = None
entry_price = None
for i in range(1, len(signal2)):
    pos = signal2.iloc[i]
    if pos != current_pos:
        if current_pos != 0 and entry_date is not None:
            if current_pos == 1:
                price_series = hyg
            else:
                price_series = tlt
            trade_ret = float(price_series.iloc[i] / price_series.iloc[entry_date] - 1) - COST
            trades2.append({"entry_date": str(common[entry_date].date()),
                           "exit_date": str(common[i].date()),
                           "side": f"LONG_{'HYG' if current_pos==1 else 'TLT'}",
                           "net_pct": round(trade_ret * 100, 4)})
        current_pos = pos
        entry_date = i

# Close last trade
if current_pos != 0 and entry_date is not None:
    price_series = hyg if current_pos == 1 else tlt
    trade_ret = float(price_series.iloc[-1] / price_series.iloc[entry_date] - 1) - COST
    trades2.append({"entry_date": str(common[entry_date].date()),
                   "exit_date": str(common[-1].date()),
                   "side": f"LONG_{'HYG' if current_pos==1 else 'TLT'}",
                   "net_pct": round(trade_ret * 100, 4)})

trade_returns2 = pd.Series([t["net_pct"] / 100 for t in trades2])
stats2 = compute_stats(trade_returns2, len(trades2))
print(f"n={stats2['n']}, mean={stats2['mean_pct']}%, t={stats2['t']}, PF={stats2['PF']}, Sharpe={stats2['Sharpe']}, maxDD={stats2['maxDD_pct']}%")

is_trades2 = [t for t in trades2 if t["entry_date"] < "2024-01-01"]
oos_trades2 = [t for t in trades2 if t["entry_date"] >= "2024-01-01"]
is_ret2 = pd.Series([t["net_pct"] / 100 for t in is_trades2])
oos_ret2 = pd.Series([t["net_pct"] / 100 for t in oos_trades2])
if len(is_trades2) > 0:
    is_stats2 = compute_stats(is_ret2, len(is_trades2))
    print(f"  IS: n={is_stats2['n']}, mean={is_stats2['mean_pct']}%, t={is_stats2['t']}, PF={is_stats2['PF']}")
if len(oos_trades2) > 0:
    oos_stats2 = compute_stats(oos_ret2, len(oos_trades2))
    print(f"  OOS: n={oos_stats2['n']}, mean={oos_stats2['mean_pct']}%, t={oos_stats2['t']}, PF={oos_stats2['PF']}")
else:
    print("  OOS: n=0 INCONCLUSIVE")

results["BOND_CREDIT_MOMENTUM"] = {"stats": stats2, "trades": trades2}

# Strategy 3: BOND_DUAL_MOM_ABS
# Long whichever of TLT/HYG/IEF has highest 126d absolute momentum, monthly rebalance
print("\n" + "=" * 60)
print("Strategy 3: BOND_DUAL_MOM_ABS")
print("=" * 60)
ief = download_clean("IEF")
common3 = tlt.index.intersection(hyg.index).intersection(ief.index)
tlt3 = tlt.loc[common3]
hyg3 = hyg.loc[common3]
ief3 = ief.loc[common3]

mom_tlt = tlt3.pct_change(126)
mom_hyg = hyg3.pct_change(126)
mom_ief = ief3.pct_change(126)

# Monthly rebalance: pick best momentum
trades3 = []
last_rebalance = None
current_ticker = None
entry_idx = None

for i in range(126, len(common3)):
    date = common3[i]
    # Rebalance monthly
    if last_rebalance is None or (date - last_rebalance).days >= 21:
        moms = {"TLT": float(mom_tlt.iloc[i]), "HYG": float(mom_hyg.iloc[i]), "IEF": float(mom_ief.iloc[i])}
        best = max(moms, key=moms.get)
        if best != current_ticker:
            if current_ticker is not None and entry_idx is not None:
                prices = {"TLT": tlt3, "HYG": hyg3, "IEF": ief3}
                trade_ret = float(prices[current_ticker].iloc[i] / prices[current_ticker].iloc[entry_idx] - 1) - COST
                trades3.append({"entry_date": str(common3[entry_idx].date()),
                               "exit_date": str(date.date()),
                               "side": f"LONG_{current_ticker}",
                               "net_pct": round(trade_ret * 100, 4)})
            current_ticker = best
            entry_idx = i
            last_rebalance = date

# Close last trade
if current_ticker is not None and entry_idx is not None:
    prices = {"TLT": tlt3, "HYG": hyg3, "IEF": ief3}
    trade_ret = float(prices[current_ticker].iloc[-1] / prices[current_ticker].iloc[entry_idx] - 1) - COST
    trades3.append({"entry_date": str(common3[entry_idx].date()),
                   "exit_date": str(common3[-1].date()),
                   "side": f"LONG_{current_ticker}",
                   "net_pct": round(trade_ret * 100, 4)})

trade_returns3 = pd.Series([t["net_pct"] / 100 for t in trades3])
stats3 = compute_stats(trade_returns3, len(trades3))
print(f"n={stats3['n']}, mean={stats3['mean_pct']}%, t={stats3['t']}, PF={stats3['PF']}, Sharpe={stats3['Sharpe']}, maxDD={stats3['maxDD_pct']}%")

is_trades3 = [t for t in trades3 if t["entry_date"] < "2024-01-01"]
oos_trades3 = [t for t in trades3 if t["entry_date"] >= "2024-01-01"]
is_ret3 = pd.Series([t["net_pct"] / 100 for t in is_trades3])
oos_ret3 = pd.Series([t["net_pct"] / 100 for t in oos_trades3])
if len(is_trades3) > 0:
    is_stats3 = compute_stats(is_ret3, len(is_trades3))
    print(f"  IS: n={is_stats3['n']}, mean={is_stats3['mean_pct']}%, t={is_stats3['t']}, PF={is_stats3['PF']}")
if len(oos_trades3) > 0:
    oos_stats3 = compute_stats(oos_ret3, len(oos_trades3))
    print(f"  OOS: n={oos_stats3['n']}, mean={oos_stats3['mean_pct']}%, t={oos_stats3['t']}, PF={oos_stats3['PF']}")
else:
    print("  OOS: n=0 INCONCLUSIVE")

results["BOND_DUAL_MOM_ABS"] = {"stats": stats3, "trades": trades3}

# Save
with open("reports/bond_new_strategies_ledger.json", "w") as f:
    json.dump(results, f, indent=2)
print(f"\nSaved to reports/bond_new_strategies_ledger.json")
