#!/usr/bin/env python3
"""
Batch 9: More BOND/FUTURES strategies with different approaches.
1. FU_ES_DONCHIAN (20-day Donchian breakout on ES=F — more trades than SMA crossover)
2. FU_NQ_TREND (NQ=F 50/200 SMA — Nasdaq futures trend)
3. BOND_TLT_RSI (TLT RSI<30 long, 5d hold — mean reversion)
4. BOND_IEF_MR (IEF RSI<30 long, RSI>70 short, 5d hold)
"""
import json, os
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime

REPO = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
COST_BPS = 5

def compute_stats(returns):
    n = len(returns)
    if n == 0: return {"n": 0, "mean_net_pct": None, "t_stat": None, "pf": None, "sharpe": None, "win_rate": None, "max_dd_pct": None}
    mean = float(np.mean(returns))
    std = float(np.std(returns, ddof=1)) if n > 1 else 0
    t = float(mean / (std / np.sqrt(n))) if std > 0 and n > 1 else 0
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else float('inf') if len(wins) > 0 else 0
    sharpe = float(mean / std * np.sqrt(252)) if std > 0 else 0
    win_rate = float(len(wins) / n)
    cum = np.cumprod(1 + returns / 100)
    running_max = np.maximum.accumulate(cum)
    dd = (cum - running_max) / running_max
    max_dd = float(np.min(dd)) if len(dd) > 0 else 0
    return {"n": n, "mean_net_pct": round(mean, 6), "t_stat": round(t, 3), "pf": round(pf, 3), "sharpe": round(sharpe, 3), "win_rate": round(win_rate, 3), "max_dd_pct": round(max_dd * 100, 3)}

def save_ledger(name, trades, stats, meta=None):
    path = os.path.join(REPO, f"reports/{name}_ledger.json")
    ledger = {"strategy": name, "generated_at": datetime.now().isoformat(), "stats": stats, "trades": trades, "paper_only": True}
    if meta: ledger["meta"] = meta
    with open(path, "w") as f:
        json.dump(ledger, f, indent=2, default=str)
    print(f"  Saved: {path} ({len(trades)} trades)")

def calc_rsi(close, period=14):
    delta = close.diff()
    gain = delta.where(delta > 0, 0)
    loss = -delta.where(delta < 0, 0)
    avg_gain = gain.rolling(period).mean()
    avg_loss = loss.rolling(period).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

# ============================================================
# 1. FU_ES_DONCHIAN — 20-day Donchian channel breakout
# ============================================================
print("=" * 60)
print("1. FU_ES_DONCHIAN (ES=F 20d Donchian breakout)")
print("=" * 60)
es = yf.download("ES=F", start="2003-01-01", end="2026-12-06", progress=False)
es_close = es['Close'].squeeze()
es_high = es['High'].squeeze()
es_low = es['Low'].squeeze()

upper = es_high.rolling(20).max().shift(1)
lower = es_low.rolling(20).min().shift(1)

trades = []
pos = None
for i in range(21, len(es_close)):
    date = es_close.index[i]
    price = float(es_close.iloc[i])

    if pos is None:
        if price > upper.iloc[i]:
            pos = {"entry_date": str(date.date()), "entry_price": price, "dir": "BUY"}
        elif price < lower.iloc[i]:
            pos = {"entry_date": str(date.date()), "entry_price": price, "dir": "SHORT"}
    else:
        days = (date - pd.Timestamp(pos["entry_date"])).days
        # Exit on opposite signal or 10d hold
        exit_sig = (pos["dir"] == "BUY" and price < lower.iloc[i]) or (pos["dir"] == "SHORT" and price > upper.iloc[i])
        if exit_sig or days >= 10:
            if pos["dir"] == "BUY":
                pnl = (price - pos["entry_price"]) / pos["entry_price"] * 100
            else:
                pnl = (pos["entry_price"] - price) / pos["entry_price"] * 100
            pnl -= COST_BPS * 2 / 10000.0 * 100
            trades.append({"entry_ts": pos["entry_date"], "exit_ts": str(date.date()), "direction": pos["dir"],
                           "entry_price": round(pos["entry_price"], 4), "exit_price": round(price, 4),
                           "net_pct": round(pnl, 6), "hold_days": days})
            pos = None

returns = np.array([t["net_pct"] for t in trades])
stats = compute_stats(returns)
print(f"  FU_ES_DONCHIAN: n={stats['n']}, mean={stats['mean_net_pct']}%, t={stats['t_stat']}, PF={stats['pf']}, Sharpe={stats['sharpe']}")
save_ledger("fu_es_donchian", trades, stats, {"strategy": "ES=F 20d Donchian breakout, 10d hold"})

# ============================================================
# 2. FU_NQ_TREND — NQ=F 50/200 SMA
# ============================================================
print("\n" + "=" * 60)
print("2. FU_NQ_TREND (NQ=F 50/200 SMA trend)")
print("=" * 60)
nq = yf.download("NQ=F", start="2003-01-01", end="2026-12-06", progress=False)
nq_close = nq['Close'].squeeze()
sma50 = nq_close.rolling(50).mean()
sma200 = nq_close.rolling(200).mean()

trades = []
pos = None
for i in range(200, len(nq_close)):
    date = nq_close.index[i]
    price = float(nq_close.iloc[i])
    if pos is None:
        if sma50.iloc[i] > sma200.iloc[i] and sma50.iloc[i-1] <= sma200.iloc[i-1]:
            pos = {"entry_date": str(date.date()), "entry_price": price, "dir": "BUY"}
    else:
        if sma50.iloc[i] < sma200.iloc[i] and sma50.iloc[i-1] >= sma200.iloc[i-1]:
            pnl = (price - pos["entry_price"]) / pos["entry_price"] * 100 - COST_BPS * 2 / 10000.0 * 100
            trades.append({"entry_ts": pos["entry_date"], "exit_ts": str(date.date()), "direction": "BUY",
                           "entry_price": round(pos["entry_price"], 4), "exit_price": round(price, 4),
                           "net_pct": round(pnl, 6), "hold_days": (date - pd.Timestamp(pos["entry_date"])).days})
            pos = None
if pos:
    price = float(nq_close.iloc[-1])
    pnl = (price - pos["entry_price"]) / pos["entry_price"] * 100 - COST_BPS * 2 / 10000.0 * 100
    trades.append({"entry_ts": pos["entry_date"], "exit_ts": str(nq_close.index[-1].date()), "direction": "BUY",
                   "entry_price": round(pos["entry_price"], 4), "exit_price": round(price, 4),
                   "net_pct": round(pnl, 6), "hold_days": (nq_close.index[-1] - pd.Timestamp(pos["entry_date"])).days, "status": "OPEN"})

returns = np.array([t["net_pct"] for t in trades if "status" not in t])
stats = compute_stats(returns)
print(f"  FU_NQ_TREND: n={stats['n']}, mean={stats['mean_net_pct']}%, t={stats['t_stat']}, PF={stats['pf']}")
save_ledger("fu_nq_trend", trades, stats, {"strategy": "NQ=F 50/200 SMA trend"})

# ============================================================
# 3. BOND_TLT_RSI — TLT RSI<30 long, 5d hold
# ============================================================
print("\n" + "=" * 60)
print("3. BOND_TLT_RSI (TLT RSI<30 long, 5d hold)")
print("=" * 60)
tlt = yf.download("TLT", start="2003-01-01", end="2026-12-06", progress=False)
tlt_close = tlt['Close'].squeeze()
rsi = calc_rsi(tlt_close, 14)

trades = []
pos = None
hold = 0
for i in range(200, len(tlt_close)):
    date = tlt_close.index[i]
    price = float(tlt_close.iloc[i])
    if pos:
        hold += 1
        if hold >= 5:
            pnl = (price - pos["entry_price"]) / pos["entry_price"] * 100 - COST_BPS * 2 / 10000.0 * 100
            trades.append({"entry_ts": pos["entry_date"], "exit_ts": str(date.date()), "direction": "BUY",
                           "entry_price": round(pos["entry_price"], 4), "exit_price": round(price, 4),
                           "net_pct": round(pnl, 6), "hold_days": hold})
            pos = None
            hold = 0
    else:
        if rsi.iloc[i] < 30:
            pos = {"entry_date": str(date.date()), "entry_price": price, "dir": "BUY"}
            hold = 0

returns = np.array([t["net_pct"] for t in trades])
stats = compute_stats(returns)
print(f"  BOND_TLT_RSI: n={stats['n']}, mean={stats['mean_net_pct']}%, t={stats['t_stat']}, PF={stats['pf']}")
save_ledger("bond_tlt_rsi", trades, stats, {"strategy": "TLT RSI(14)<30 long, 5d hold"})

# ============================================================
# 4. BOND_IEF_MR — IEF RSI mean reversion
# ============================================================
print("\n" + "=" * 60)
print("4. BOND_IEF_MR (IEF RSI<30 long, RSI>70 short, 5d hold)")
print("=" * 60)
ief = yf.download("IEF", start="2003-01-01", end="2026-12-06", progress=False)
ief_close = ief['Close'].squeeze()
rsi_ief = calc_rsi(ief_close, 14)

trades = []
pos = None
hold = 0
for i in range(200, len(ief_close)):
    date = ief_close.index[i]
    price = float(ief_close.iloc[i])
    if pos:
        hold += 1
        if hold >= 5:
            if pos["dir"] == "BUY":
                pnl = (price - pos["entry_price"]) / pos["entry_price"] * 100
            else:
                pnl = (pos["entry_price"] - price) / pos["entry_price"] * 100
            pnl -= COST_BPS * 2 / 10000.0 * 100
            trades.append({"entry_ts": pos["entry_date"], "exit_ts": str(date.date()), "direction": pos["dir"],
                           "entry_price": round(pos["entry_price"], 4), "exit_price": round(price, 4),
                           "net_pct": round(pnl, 6), "hold_days": hold})
            pos = None
            hold = 0
    else:
        if rsi_ief.iloc[i] < 30:
            pos = {"entry_date": str(date.date()), "entry_price": price, "dir": "BUY"}
            hold = 0
        elif rsi_ief.iloc[i] > 70:
            pos = {"entry_date": str(date.date()), "entry_price": price, "dir": "SHORT"}
            hold = 0

returns = np.array([t["net_pct"] for t in trades])
stats = compute_stats(returns)
print(f"  BOND_IEF_MR: n={stats['n']}, mean={stats['mean_net_pct']}%, t={stats['t_stat']}, PF={stats['pf']}")
save_ledger("bond_ief_mr", trades, stats, {"strategy": "IEF RSI(14)<30 long, >70 short, 5d hold"})

# Forward validation for all 4
print("\n" + "=" * 60)
print("FORWARD VALIDATION (OOS split 2024-01-01)")
print("=" * 60)
for name in ["fu_es_donchian", "fu_nq_trend", "bond_tlt_rsi", "bond_ief_mr"]:
    with open(os.path.join(REPO, f"reports/{name}_ledger.json")) as f:
        ledger = json.load(f)
    trades = ledger["trades"]
    is_r, oos_r = [], []
    split = datetime(2024, 1, 1)
    for t in trades:
        entry = t.get("entry_ts", "")
        dt = None
        try: dt = datetime.strptime(entry[:10], "%Y-%m-%d")
        except: pass
        pct = t.get("net_pct")
        if pct is None: continue
        pct = float(pct)
        if dt is None or dt < split:
            is_r.append(pct)
        else:
            oos_r.append(pct)
    is_s = compute_stats(np.array(is_r))
    oos_s = compute_stats(np.array(oos_r))
    v = "CONFIRMED" if oos_s.get("t_stat", 0) and oos_s["t_stat"] > 1.5 and oos_s["n"] >= 5 else \
        "REFUTED" if oos_s.get("t_stat", 0) is not None and oos_s.get("t_stat", 0) < 0 and oos_s["n"] >= 5 else \
        "INCONCLUSIVE"
    print(f"  {name:20s} IS n={is_s['n']:3d} t={is_s.get('t_stat','?'):>6}  OOS n={oos_s['n']:3d} t={oos_s.get('t_stat','?'):>6}  {v}")

print("\nPAPER ONLY — no orders, no capital, not investment advice.")
