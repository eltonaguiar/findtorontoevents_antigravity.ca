#!/usr/bin/env python3
"""
Check BD-CREDIT-SPREAD-V2 open forward trade and backtest new BOND/FUTURES strategies.
1. Download fresh HYG/LQD data, check if the open trade should close
2. Backtest BOND_TLT_TREND (TLT 50/200 SMA trend following)
3. Backtest BOND_DUAL_MOMENTUM (TLT vs IEF momentum)
4. Backtest FU_ES_TREND (ES=F 50/200 SMA trend following)
5. Backtest FU_CRUDE_MR (CL=F RSI<30 long, RSI>70 short, 5d hold)
"""
import json, os
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta

REPO = "/home/eaguiar2015/findtorontoevents_antigravity.ca"

COST_BPS = 5  # 5 bps per side

def compute_stats(returns):
    n = len(returns)
    if n == 0:
        return {"n": 0, "mean_net_pct": None, "t_stat": None, "pf": None, "sharpe": None, "win_rate": None}
    mean = float(np.mean(returns))
    std = float(np.std(returns, ddof=1)) if n > 1 else 0.0
    t = float(mean / (std / np.sqrt(n))) if std > 0 and n > 1 else 0.0
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else float('inf') if len(wins) > 0 else 0.0
    sharpe = float(mean / std * np.sqrt(252)) if std > 0 else 0.0
    win_rate = float(len(wins) / n)
    # Max drawdown
    cum = np.cumprod(1 + returns / 100)
    running_max = np.maximum.accumulate(cum)
    dd = (cum - running_max) / running_max
    max_dd = float(np.min(dd)) if len(dd) > 0 else 0.0
    return {"n": n, "mean_net_pct": round(mean, 6), "t_stat": round(t, 3),
            "pf": round(pf, 3), "sharpe": round(sharpe, 3), "win_rate": round(win_rate, 3),
            "max_dd_pct": round(max_dd * 100, 3)}

def apply_cost(returns, bps=COST_BPS):
    """Apply round-trip cost in bps"""
    cost = bps * 2 / 10000.0 * 100  # convert bps to pct
    return returns - cost

def save_ledger(name, trades, stats, meta=None):
    path = os.path.join(REPO, f"reports/{name}_ledger.json")
    ledger = {
        "strategy": name,
        "generated_at": datetime.now().isoformat(),
        "stats": stats,
        "trades": trades,
        "paper_only": True,
    }
    if meta:
        ledger["meta"] = meta
    with open(path, "w") as f:
        json.dump(ledger, f, indent=2, default=str)
    print(f"  Ledger saved: {path} ({len(trades)} trades)")
    return path

# ============================================================
# PART 1: Check BD-CREDIT-SPREAD-V2 open forward trade
# ============================================================
print("=" * 60)
print("PART 1: BD-CREDIT-SPREAD-V2 open forward trade check")
print("=" * 60)

# Load ledger
ledger_path = os.path.join(REPO, "reports/bond_credit_spread_v2_ledger.json")
if os.path.exists(ledger_path):
    with open(ledger_path) as f:
        bd_ledger = json.load(f)
    fwd_trades = bd_ledger.get("forward_trades", [])
    print(f"  Forward trades in ledger: {len(fwd_trades)}")
    for ft in fwd_trades:
        print(f"  Open trade: entry={ft.get('entry_date')}, dir={ft.get('direction')}, "
              f"entry_price={ft.get('entry_price')}, z={ft.get('z_at_entry')}, "
              f"projected_exit={ft.get('projected_exit_date')}, status={ft.get('status')}")

    # Download fresh HYG/LQD data
    print("\n  Downloading fresh HYG/LQD data...")
    hyg = yf.download("HYG", start="2026-10-01", end="2026-12-06", progress=False)
    lqd = yf.download("LQD", start="2026-10-01", end="2026-12-06", progress=False)
    print(f"  HYG: {len(hyg)} bars, last={hyg.index[-1].date() if len(hyg) > 0 else 'N/A'}")
    print(f"  LQD: {len(lqd)} bars, last={lqd.index[-1].date() if len(lqd) > 0 else 'N/A'}")

    if len(hyg) > 0 and len(lqd) > 0:
        # Compute spread ratio — squeeze to 1D to avoid multi-index issues
        hyg_close = hyg['Close'].squeeze()
        lqd_close = lqd['Close'].squeeze()
        spread = hyg_close / lqd_close
        spread_20 = spread.rolling(20).mean()
        spread_std = spread.rolling(20).std()
        z_score = (spread - spread_20) / spread_std

        latest_z = float(z_score.iloc[-1])
        latest_date = spread.index[-1]
        print(f"  Latest spread z-score: {latest_z:.4f} on {latest_date.date()}")

        # Check the open trade
        open_trade = next((ft for ft in fwd_trades if ft.get("status") == "OPEN"), None)
        if open_trade:
            entry_date = open_trade.get("entry_date", "")
            projected_exit = open_trade.get("projected_exit_date", "")
            direction = open_trade.get("direction", "")
            entry_price = open_trade.get("entry_price", 0)

            entry_dt = datetime.strptime(entry_date[:10], "%Y-%m-%d")
            projected_exit_dt = datetime.strptime(projected_exit[:10], "%Y-%m-%d")

            days_held = (latest_date - entry_dt).days if hasattr(latest_date, 'date') else (latest_date - entry_dt).days
            days_to_exit = (projected_exit_dt - datetime.now()).days

            print(f"  Days held: {days_held}")
            print(f"  Days to projected exit: {days_to_exit}")

            if days_to_exit <= 0:
                print("  >>> TRADE SHOULD BE CLOSED (projected exit date passed)")
                # Close at latest price
                latest_hyg = float(hyg['Close'].squeeze().iloc[-1])
                if direction == "BUY":
                    pnl_pct = (latest_hyg - entry_price) / entry_price * 100
                else:
                    pnl_pct = (entry_price - latest_hyg) / entry_price * 100
                pnl_pct -= COST_BPS * 2 / 10000.0 * 100
                print(f"  Exit price: {latest_hyg:.4f}")
                print(f"  PnL: {pnl_pct:.4f}%")
                open_trade["status"] = "CLOSED"
                open_trade["exit_date"] = str(latest_date.date())
                open_trade["exit_price"] = latest_hyg
                open_trade["pnl_pct"] = round(pnl_pct, 6)
                open_trade["days_held"] = days_held
            else:
                print(f"  Trade still OPEN — {days_to_exit} days to projected exit")
                # Mark unrealized PnL
                latest_hyg_raw = hyg['Close'].squeeze().dropna()
                latest_hyg = float(latest_hyg_raw.iloc[-1]) if len(latest_hyg_raw) > 0 else entry_price
                if direction == "BUY":
                    unrealized = (latest_hyg - entry_price) / entry_price * 100
                else:
                    unrealized = (entry_price - latest_hyg) / entry_price * 100
                print(f"  Unrealized PnL: {unrealized:.4f}%")

            # Save updated ledger
            with open(ledger_path, "w") as f:
                json.dump(bd_ledger, f, indent=2, default=str)
            print(f"  Ledger updated: {ledger_path}")
else:
    print("  Ledger not found — skipping")

# ============================================================
# PART 2: Backtest BOND_TLT_TREND
# ============================================================
print("\n" + "=" * 60)
print("PART 2: BOND_TLT_TREND (TLT 50/200 SMA trend following)")
print("=" * 60)

tlt = yf.download("TLT", start="2003-01-01", end="2026-12-06", progress=False)
print(f"  TLT data: {len(tlt)} bars from {tlt.index[0].date()} to {tlt.index[-1].date()}")

tlt_close = tlt['Close'].squeeze()
sma50 = tlt_close.rolling(50).mean()
sma200 = tlt_close.rolling(200).mean()

trades_tlt_trend = []
position = None
for i in range(len(tlt_close)):
    if i < 200:
        continue
    date = tlt_close.index[i]
    price = float(tlt_close.iloc[i])

    # Entry: SMA50 crosses above SMA200 -> BUY
    if position is None:
        if sma50.iloc[i] > sma200.iloc[i] and sma50.iloc[i-1] <= sma200.iloc[i-1]:
            position = {"entry_date": str(date.date()), "entry_price": price, "direction": "BUY"}
    # Exit: SMA50 crosses below SMA200
    elif position is not None:
        if sma50.iloc[i] < sma200.iloc[i] and sma50.iloc[i-1] >= sma200.iloc[i-1]:
            pnl = (price - position["entry_price"]) / position["entry_price"] * 100
            pnl -= COST_BPS * 2 / 10000.0 * 100
            trades_tlt_trend.append({
                "entry_ts": position["entry_date"],
                "exit_ts": str(date.date()),
                "direction": position["direction"],
                "entry_price": round(position["entry_price"], 4),
                "exit_price": round(price, 4),
                "net_pct": round(pnl, 6),
                "hold_days": (date - pd.Timestamp(position["entry_date"])).days,
            })
            position = None

if position is not None:
    price = float(tlt_close.iloc[-1])
    pnl = (price - position["entry_price"]) / position["entry_price"] * 100
    trades_tlt_trend.append({
        "entry_ts": position["entry_date"],
        "exit_ts": str(tlt_close.index[-1].date()),
        "direction": position["direction"],
        "entry_price": round(position["entry_price"], 4),
        "exit_price": round(price, 4),
        "net_pct": round(pnl, 6),
        "hold_days": (tlt_close.index[-1] - pd.Timestamp(position["entry_date"])).days,
        "status": "OPEN",
    })

returns = np.array([t["net_pct"] for t in trades_tlt_trend if "status" not in t])
stats = compute_stats(returns)
print(f"  BOND_TLT_TREND: n={stats['n']}, mean={stats['mean_net_pct']}%, t={stats['t_stat']}, PF={stats['pf']}, Sharpe={stats['sharpe']}, maxDD={stats['max_dd_pct']}%")
save_ledger("bond_tlt_trend", trades_tlt_trend, stats, {"strategy": "TLT 50/200 SMA trend following"})

# ============================================================
# PART 3: Backtest BOND_DUAL_MOMENTUM (TLT vs IEF)
# ============================================================
print("\n" + "=" * 60)
print("PART 3: BOND_DUAL_MOMENTUM (TLT vs IEF relative momentum)")
print("=" * 60)

ief = yf.download("IEF", start="2003-01-01", end="2026-12-06", progress=False)
ief_close = ief['Close'].squeeze()
print(f"  IEF data: {len(ief)} bars")

tlt_r = tlt_close.pct_change(126)
ief_r = ief_close.pct_change(126)

trades_dual = []
position = None
for i in range(200, min(len(tlt_close), len(ief))):
    date = tlt_close.index[i]
    price_tlt = float(tlt_close.iloc[i])
    price_ief = float(ief_close.iloc[i])

    if position is None:
        # Buy whichever has higher 126d momentum
        if tlt_r.iloc[i] > ief_r.iloc[i] and tlt_r.iloc[i] > 0:
            position = {"entry_date": str(date.date()), "entry_price": price_tlt, "direction": "BUY", "instrument": "TLT"}
        elif ief_r.iloc[i] > tlt_r.iloc[i] and ief_r.iloc[i] > 0:
            position = {"entry_date": str(date.date()), "entry_price": price_ief, "direction": "BUY", "instrument": "IEF"}
    else:
        # Exit after 42 days or if momentum turns negative
        days_held = (date - pd.Timestamp(position["entry_date"])).days
        if days_held >= 42:
            if position["instrument"] == "TLT":
                pnl = (price_tlt - position["entry_price"]) / position["entry_price"] * 100
            else:
                pnl = (price_ief - position["entry_price"]) / position["entry_price"] * 100
            pnl -= COST_BPS * 2 / 10000.0 * 100
            trades_dual.append({
                "entry_ts": position["entry_date"],
                "exit_ts": str(date.date()),
                "direction": "BUY",
                "instrument": position["instrument"],
                "entry_price": round(position["entry_price"], 4),
                "exit_price": round(price_tlt if position["instrument"] == "TLT" else price_ief, 4),
                "net_pct": round(pnl, 6),
                "hold_days": days_held,
            })
            position = None

returns = np.array([t["net_pct"] for t in trades_dual])
stats = compute_stats(returns)
print(f"  BOND_DUAL_MOMENTUM: n={stats['n']}, mean={stats['mean_net_pct']}%, t={stats['t_stat']}, PF={stats['pf']}, Sharpe={stats['sharpe']}")
save_ledger("bond_dual_momentum", trades_dual, stats, {"strategy": "TLT vs IEF 126d dual momentum, 42d hold"})

# ============================================================
# PART 4: Backtest FU_ES_TREND (ES=F 50/200 SMA)
# ============================================================
print("\n" + "=" * 60)
print("PART 4: FU_ES_TREND (ES=F 50/200 SMA trend following)")
print("=" * 60)

es = yf.download("ES=F", start="2003-01-01", end="2026-12-06", progress=False)
print(f"  ES=F data: {len(es)} bars")

es_close = es['Close'].squeeze()
sma50_es = es_close.rolling(50).mean()
sma200_es = es_close.rolling(200).mean()

trades_es = []
position = None
for i in range(200, len(es_close)):
    date = es_close.index[i]
    price = float(es_close.iloc[i])

    if position is None:
        if sma50_es.iloc[i] > sma200_es.iloc[i] and sma50_es.iloc[i-1] <= sma200_es.iloc[i-1]:
            position = {"entry_date": str(date.date()), "entry_price": price, "direction": "BUY"}
    elif position is not None:
        if sma50_es.iloc[i] < sma200_es.iloc[i] and sma50_es.iloc[i-1] >= sma200_es.iloc[i-1]:
            pnl = (price - position["entry_price"]) / position["entry_price"] * 100
            pnl -= COST_BPS * 2 / 10000.0 * 100
            trades_es.append({
                "entry_ts": position["entry_date"],
                "exit_ts": str(date.date()),
                "direction": "BUY",
                "entry_price": round(position["entry_price"], 4),
                "exit_price": round(price, 4),
                "net_pct": round(pnl, 6),
                "hold_days": (date - pd.Timestamp(position["entry_date"])).days,
            })
            position = None

if position is not None:
    price = float(es_close.iloc[-1])
    pnl = (price - position["entry_price"]) / position["entry_price"] * 100
    trades_es.append({
        "entry_ts": position["entry_date"],
        "exit_ts": str(es_close.index[-1].date()),
        "direction": "BUY",
        "entry_price": round(position["entry_price"], 4),
        "exit_price": round(price, 4),
        "net_pct": round(pnl, 6),
        "hold_days": (es_close.index[-1] - pd.Timestamp(position["entry_date"])).days,
        "status": "OPEN",
    })

returns = np.array([t["net_pct"] for t in trades_es if "status" not in t])
stats = compute_stats(returns)
print(f"  FU_ES_TREND: n={stats['n']}, mean={stats['mean_net_pct']}%, t={stats['t_stat']}, PF={stats['pf']}, Sharpe={stats['sharpe']}, maxDD={stats['max_dd_pct']}%")
save_ledger("fu_es_trend", trades_es, stats, {"strategy": "ES=F 50/200 SMA trend following"})

# ============================================================
# PART 5: Backtest FU_CRUDE_MR (CL=F RSI mean reversion)
# ============================================================
print("\n" + "=" * 60)
print("PART 5: FU_CRUDE_MR (CL=F RSI<30 long, RSI>70 short, 5d hold)")
print("=" * 60)

cl = yf.download("CL=F", start="2003-01-01", end="2026-12-06", progress=False)
print(f"  CL=F data: {len(cl)} bars")

cl_close = cl['Close'].squeeze()
delta = cl_close.diff()
gain = delta.where(delta > 0, 0)
loss = -delta.where(delta < 0, 0)
avg_gain = gain.rolling(14).mean()
avg_loss = loss.rolling(14).mean()
rs = avg_gain / avg_loss
rsi = 100 - (100 / (1 + rs))

trades_crude = []
position = None
hold_count = 0
for i in range(200, len(cl_close)):
    date = cl_close.index[i]
    price = float(cl_close.iloc[i])

    if position is not None:
        hold_count += 1
        if hold_count >= 5:
            if position["direction"] == "BUY":
                pnl = (price - position["entry_price"]) / position["entry_price"] * 100
            else:
                pnl = (position["entry_price"] - price) / position["entry_price"] * 100
            pnl -= COST_BPS * 2 / 10000.0 * 100
            trades_crude.append({
                "entry_ts": position["entry_date"],
                "exit_ts": str(date.date()),
                "direction": position["direction"],
                "entry_price": round(position["entry_price"], 4),
                "exit_price": round(price, 4),
                "net_pct": round(pnl, 6),
                "hold_days": hold_count,
            })
            position = None
            hold_count = 0
    else:
        if rsi.iloc[i] < 30:
            position = {"entry_date": str(date.date()), "entry_price": price, "direction": "BUY"}
            hold_count = 0
        elif rsi.iloc[i] > 70:
            position = {"entry_date": str(date.date()), "entry_price": price, "direction": "SHORT"}
            hold_count = 0

returns = np.array([t["net_pct"] for t in trades_crude])
stats = compute_stats(returns)
print(f"  FU_CRUDE_MR: n={stats['n']}, mean={stats['mean_net_pct']}%, t={stats['t_stat']}, PF={stats['pf']}, Sharpe={stats['sharpe']}")
save_ledger("fu_crude_mr", trades_crude, stats, {"strategy": "CL=F RSI(14) mean reversion, 5d hold"})

# ============================================================
# SUMMARY
# ============================================================
print("\n" + "=" * 60)
print("SUMMARY")
print("=" * 60)
print("  BOND_TLT_TREND:      See above")
print("  BOND_DUAL_MOMENTUM:  See above")
print("  FU_ES_TREND:         See above")
print("  FU_CRUDE_MR:         See above")
print("  BD-CREDIT-SPREAD-V2: See above (open trade check)")
print("\nPAPER ONLY — no orders, no capital, not investment advice.")
