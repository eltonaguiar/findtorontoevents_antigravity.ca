#!/usr/bin/env python3
"""Unblock BLOCKED_ON_DATA strategies that are implementable with free yfinance data."""
import yfinance as yf
import pandas as pd
import json, numpy as np
from scipy import stats
from datetime import datetime, timezone

COST = 0.0005 * 2  # 5bps per side default

def compute_stats(returns):
    returns = returns.dropna()
    if len(returns) == 0:
        return {"n": 0}
    n = len(returns)
    mean_ret = float(returns.mean() * 100)
    std_ret = float(returns.std() * 100)
    t_stat = float(stats.ttest_1samp(returns, 0).statistic) if std_ret > 0 else 0
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else float('inf')
    sharpe = float(mean_ret / std_ret * np.sqrt(252)) if std_ret > 0 else 0
    cum = (1 + returns).cumprod()
    rolling_max = cum.expanding().max()
    dd = (cum - rolling_max) / rolling_max
    max_dd = float(dd.min() * 100)
    return {"n": n, "mean_pct": round(mean_ret, 4), "t": round(t_stat, 3),
            "PF": round(pf, 3), "Sharpe": round(sharpe, 3), "maxDD_pct": round(max_dd, 2)}

def download_clean(ticker, start="2015-01-01"):
    data = yf.download(ticker, start=start, progress=False)
    return data["Close"].squeeze().dropna()

results = {}

# ============ FX-01: CARRY_LONG_HIGH_YIELD ============
# Long top-2 yield-differential pairs vs USD funding, monthly rebalance
# Approximate yield differential using policy-rate proxies per currency
# (static, updated annually-ish: EUR 0, GBP 0.25, AUD 4.1, NZD 5.5,
#  JPY -0.1, CAD 4.5, CHF -0.75, USD funding 5.5)
print("=== FX-01 CARRY_LONG_HIGH_YIELD ===")
pairs = {
    "EURUSD=X": ("EUR", "USD", 0.0, 5.5),
    "GBPUSD=X": ("GBP", "USD", 0.25, 5.5),
    "AUDUSD=X": ("AUD", "USD", 4.1, 5.5),
    "NZDUSD=X": ("NZD", "USD", 5.5, 5.5),
    "USDJPY=X": ("USD", "JPY", 5.5, -0.1),
    "USDCAD=X": ("USD", "CAD", 5.5, 4.5),
    "USDCHF=X": ("USD", "CHF", 5.5, -0.75),
}
# Long pair = earn base yield, pay quote yield
# carry = base_rate - quote_rate for XXXYYY quote (long XXX short YYY)
carries = {}
for sym, (base, quote, br, qr) in pairs.items():
    # For USDXXX pairs, long XXX short USD? No: convention XXXYYY means base XXX
    carries[sym] = br - qr

# Monthly rebalance: hold top 2 carry pairs
ocs = {}
for sym in pairs.keys():
    ocs[sym] = download_clean(sym)

# Align
common_idx = None
for sym, s in ocs.items():
    common_idx = s.index if common_idx is None else common_idx.intersection(s.index)

aligned = {sym: s.loc[common_idx] for sym, s in ocs.items()}

# Monthly returns
monthly_ret = pd.DataFrame({sym: s.pct_change(21) for sym, s in aligned.items()})

trades = []
# Iterate monthly
current_hold = []
last_rebal = None
entry_prices = {}
for i in range(21, len(common_idx)):
    date = common_idx[i]
    if last_rebal is None or (date - last_rebal).days >= 21:
        # Rebalance: pick top-2 carry pairs
        ranked = sorted(carries.items(), key=lambda x: -x[1])
        new_hold = [sym for sym, c in ranked[:2]]
        # Close old positions
        for sym in current_hold:
            if sym in entry_prices:
                close_price = float(aligned[sym].iloc[i])
                entry = entry_prices[sym]
                ret = (close_price / entry - 1) - COST
                trades.append({"entry_date": str(entry_prices[sym + "_date"].date()), "exit_date": str(date.date()),
                              "side": f"LONG_{sym}", "net_pct": round(ret * 100, 4)})
        # Open new
        current_hold = new_hold
        entry_prices = {}
        for sym in new_hold:
            entry_prices[sym] = float(aligned[sym].iloc[i])
            entry_prices[sym + "_date"] = date
        last_rebal = date

# Close last
for sym in current_hold:
    if sym in entry_prices:
        ret = (float(aligned[sym].iloc[-1]) / entry_prices[sym] - 1) - COST
        trades.append({"entry_date": str(entry_prices[sym + "_date"].date()), "exit_date": str(common_idx[-1].date()),
                      "side": f"LONG_{sym}", "net_pct": round(ret * 100, 4)})

if trades:
    rets = pd.Series([t["net_pct"] / 100 for t in trades])
    st = compute_stats(rets)
    oos_t = [t for t in trades if t["entry_date"] >= "2024-01-01"]
    oos_r = pd.Series([t["net_pct"] / 100 for t in oos_t]) if oos_t else pd.Series(dtype=float)
    oos_st = compute_stats(oos_r) if len(oos_t) > 0 else {"n": 0}
    print(f"  n={st['n']}, mean={st['mean_pct']}%, t={st['t']}, PF={st['PF']}, Sharpe={st['Sharpe']}")
    print(f"  OOS: n={oos_st['n']}, t={oos_st.get('t', 0)}")
    status = "CANDIDATE" if st["t"] > 1.5 and st["n"] >= 20 else ("ELIMINATED" if st["t"] < 0 else "ACCUMULATING")
    results["FX_CARRY_LONG_HIGH_YIELD"] = {"stats": st, "trades": trades, "status": status}
else:
    print("  No trades generated")

# ============ FX-08: TRIANGULAR_RELATIVE_VALUE ============
# When EURGBP deviates >0.5% from EURUSD/GBPUSD implied, trade convergence
print("\n=== FX-08 TRIANGULAR_RELATIVE_VALUE ===")
eurusd = download_clean("EURUSD=X")
gbpusd = download_clean("GBPUSD=X")
eurgbp = download_clean("EURGBP=X")

common2 = eurusd.index.intersection(gbpusd.index).intersection(eurgbp.index)
e1, g1, e2 = eurusd.loc[common2], gbpusd.loc[common2], eurgbp.loc[common2]

implied = e1 / g1  # implied EURGBP
dev = (e2 - implied) / implied * 100  # deviation %

trades2 = []
for i in range(2, len(common2)):
    x = float(dev.iloc[i])
    if x > 0.5:  # EURGBP rich vs implied -> short EURGBP (sell EUR buy GBP)
        entry = float(e2.iloc[i])
        exit_price = float(e2.iloc[i + 1])
        ret = (exit_price / entry - 1) * -1 - COST
        trades2.append({"entry_date": str(common2[i].date()), "exit_date": str(common2[i+1].date()),
                       "side": "SHORT_EURGBP", "net_pct": round(ret * 100, 4)})
    elif x < -0.5:  # EURGBP cheap vs implied -> long EURGBP
        entry = float(e2.iloc[i])
        exit_price = float(e2.iloc[i + 1])
        ret = (exit_price / entry - 1) - COST
        trades2.append({"entry_date": str(common2[i].date()), "exit_date": str(common2[i+1].date()),
                       "side": "LONG_EURGBP", "net_pct": round(ret * 100, 4)})
    if i > len(common2) - 3:
        break

if trades2:
    rets2 = pd.Series([t["net_pct"] / 100 for t in trades2])
    st2 = compute_stats(rets2)
    oos_t2 = [t for t in trades2 if t["entry_date"] >= "2024-01-01"]
    oos_r2 = pd.Series([t["net_pct"] / 100 for t in oos_t2]) if oos_t2 else pd.Series(dtype=float)
    oos_st2 = compute_stats(oos_r2) if len(oos_t2) > 0 else {"n": 0}
    print(f"  n={st2['n']}, mean={st2['mean_pct']}%, t={st2['t']}, PF={st2['PF']}, Sharpe={st2['Sharpe']}")
    print(f"  OOS: n={oos_st2['n']}, t={oos_st2.get('t', 0)}")
    status2 = "CANDIDATE" if st2["t"] > 1.5 and st2["n"] >= 20 else ("ELIMINATED" if st2["t"] < 0 else "ACCUMULATING")
    results["FX_TRIANGULAR_RELATIVE_VALUE"] = {"stats": st2, "trades": trades2, "status": status2}
else:
    print("  No trades generated")

# ============ PC-09: JANUARY_MICROCAP ============
# Long bottom market-cap decile last week of December, exit end of January
print("\n=== PC-09 JANUARY_MICROCAP ===")
# Use IWC (iShares Microcap ETF) as the microcap universe proxy
iwc = download_clean("IWC")
# Trade: enter last trading week of Dec, exit last trading day of Jan
trades3 = []
year = iwc.index.year
years = sorted(set(year))
for y in years[:-1]:  # skip incomplete last year
    # Last trading day of December
    dec_days = iwc.index[(year == y) & (iwc.index.month == 12)]
    if len(dec_days) == 0:
        continue
    entry_date = dec_days[-5]  # last week of Dec
    # Last trading day of January next year
    jan_days = iwc.index[(year == y + 1) & (iwc.index.month == 1)]
    if len(jan_days) == 0:
        continue
    exit_date = jan_days[-1]
    if entry_date >= exit_date:
        continue
    entry_px = float(iwc.loc[entry_date])
    exit_px = float(iwc.loc[exit_date])
    ret = (exit_px / entry_px - 1) - COST
    trades3.append({"entry_date": str(entry_date.date()), "exit_date": str(exit_date.date()),
                   "side": "LONG_IWC", "net_pct": round(ret * 100, 4)})

if trades3:
    rets3 = pd.Series([t["net_pct"] / 100 for t in trades3])
    st3 = compute_stats(rets3)
    print(f"  n={st3['n']}, mean={st3['mean_pct']}%, t={st3['t']}, PF={st3['PF']}, Sharpe={st3['Sharpe']}")
    status3 = "CANDIDATE" if st3["t"] > 1.5 and st3["n"] >= 10 else ("ELIMINATED" if st3["t"] < 0 else "ACCUMULATING")
    results["PC_JANUARY_MICROCAP"] = {"stats": st3, "trades": trades3, "status": status3}
else:
    print("  No trades generated")

# ============ CR-03: BTC_DOMINANCE_ROTATION (proxy) ============
print("\n=== CR-03 BTC_DOMINANCE_ROTATION (proxy) ===")
btc = download_clean("BTC-USD")
eth = download_clean("ETH-USD")
# Proxy dominance: BTC/ETH price ratio trend + BTC 7d return
btc_7d = btc.pct_change(7)
btc_ratio = btc / eth
ratio_3d = btc_ratio.pct_change(3)

# Signal: BTC.D down 3d (ratio down) AND BTC 7d return >0 -> long ETH (major non-BTC)
signal = ((ratio_3d < 0) & (btc_7d > 0)).astype(int).shift(1)
eth_ret = eth.pct_change()
strat = signal * eth_ret - signal.diff().abs().fillna(0) * 0.002

trades4 = []
cur = 0
entry_i = None
aligned4 = pd.DataFrame({"eth": eth, "signal": signal}).dropna()
eth_a = aligned4["eth"]
sig_a = aligned4["signal"].astype(int)
for i in range(1, len(sig_a)):
    pos = int(sig_a.iloc[i])
    if pos != cur:
        if cur == 1 and entry_i is not None:
            ret = float(eth_a.iloc[i] / eth_a.iloc[entry_i] - 1) - 0.002
            trades4.append({"entry_date": str(eth_a.index[entry_i].date()), "exit_date": str(eth_a.index[i].date()),
                           "side": "LONG_ETH", "net_pct": round(ret * 100, 4)})
        cur = pos
        entry_i = i if pos == 1 else None

if trades4:
    rets4 = pd.Series([t["net_pct"] / 100 for t in trades4])
    st4 = compute_stats(rets4)
    oos_t4 = [t for t in trades4 if t["entry_date"] >= "2024-01-01"]
    oos_r4 = pd.Series([t["net_pct"] / 100 for t in oos_t4]) if oos_t4 else pd.Series(dtype=float)
    oos_st4 = compute_stats(oos_r4) if len(oos_t4) > 0 else {"n": 0}
    print(f"  n={st4['n']}, mean={st4['mean_pct']}%, t={st4['t']}, PF={st4['PF']}, Sharpe={st4['Sharpe']}")
    print(f"  OOS: n={oos_st4['n']}, t={oos_st4.get('t', 0)}")
    status4 = "CANDIDATE" if st4["t"] > 1.5 and st4["n"] >= 20 else ("ELIMINATED" if st4["t"] < 0 else "ACCUMULATING")
    results["CR_BTC_DOMINANCE_ROTATION"] = {"stats": st4, "trades": trades4, "status": status4, "note": "proxy: BTC/ETH ratio for dominance"}
else:
    print("  No trades generated")

with open("reports/unblock_free_batch_ledger.json", "w") as f:
    json.dump(results, f, indent=2)

print(f"\nSaved {len(results)} strategies to reports/unblock_free_batch_ledger.json")
for k, v in results.items():
    print(f"  {k}: {v['status']} (n={v['stats']['n']}, t={v['stats']['t']})")
