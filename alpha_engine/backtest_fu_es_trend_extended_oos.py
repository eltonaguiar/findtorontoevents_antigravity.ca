#!/usr/bin/env python3
"""
T2.2: FU_ES_TREND backtest re-run with extended OOS (2023-01-01 -> 2026-12-05).

Reproduces the batch9 FU_NQ_TREND implementation exactly (alpha_engine/backtest_batch9_bond_futures.py),
applied to ES=F (same pattern as the NQ extended-OOS run, alpha_engine/backtest_fu_nq_trend_extended_oos.py):
  - Instrument: ES=F daily OHLC (yfinance)
  - Entry   : SMA50 crosses above SMA200 (close-based golden cross)
  - Exit    : SMA50 crosses below SMA200 (death cross)
  - Cost    : 5 bps round trip, deducted on exit (incl. mark-to-market close of open trade)
  - Open position at end is carried and valued at latest close (status=OPEN)

Split (by entry date):
  - IS   : 2010-01-01 <= entry < 2023-01-01
  - OOS  : 2023-01-01 <= entry <= 2026-12-05

Outputs stats per period: n, mean, t-stat, PF, Sharpe, win rate, maxDD.
Saves full ledger to reports/fu_es_trend_extended_ledger.json
"""
import json, os
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime

REPO = r"C:/Users/zerou/findtorontoevents_repo"
REPORT_DIR = os.path.join(REPO, "reports")
COST_BPS = 5
IS_START = pd.Timestamp("2010-01-01")
IS_END = pd.Timestamp("2023-01-01")   # OOS begins here
DATA_START = "2003-01-01"
DATA_END = "2026-12-06"

def compute_stats(returns):
    returns = np.asarray(returns, dtype=float)
    n = len(returns)
    if n == 0:
        return {"n": 0, "mean_net_pct": None, "t_stat": None, "pf": None,
                "sharpe": None, "win_rate": None, "max_dd_pct": None}
    mean = float(np.mean(returns))
    std = float(np.std(returns, ddof=1)) if n > 1 else 0.0
    t = float(mean / (std / np.sqrt(n))) if std > 0 and n > 1 else 0.0
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    if len(losses) > 0 and losses.sum() != 0:
        pf = float(wins.sum() / abs(losses.sum()))
    elif len(wins) > 0:
        pf = float('inf')
    else:
        pf = 0.0
    sharpe = float(mean / std * np.sqrt(252)) if std > 0 else 0.0
    win_rate = float(len(wins) / n) if n > 0 else 0.0
    cum = np.cumprod(1 + returns / 100.0)
    running_max = np.maximum.accumulate(cum)
    dd = (cum - running_max) / running_max
    max_dd = float(np.min(dd)) if len(dd) > 0 else 0.0
    return {"n": n, "mean_net_pct": round(mean, 6), "t_stat": round(t, 3),
            "pf": (round(pf, 3) if np.isfinite(pf) else None),
            "sharpe": round(sharpe, 3), "win_rate": round(win_rate, 3),
            "max_dd_pct": round(max_dd * 100, 3)}

def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    print("Downloading ES=F ...")
    es = yf.download("ES=F", start=DATA_START, end=DATA_END, progress=False)
    close = es["Close"]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    close = close.squeeze().dropna()
    print(f"  bars={len(close)}, last={close.index[-1].date()}, close={float(close.iloc[-1]):.2f}")

    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()

    # --- batch9-exact trade loop ---
    trades = []
    pos = None
    for i in range(200, len(close)):
        date = close.index[i]
        price = float(close.iloc[i])
        if pos is None:
            if sma50.iloc[i] > sma200.iloc[i] and sma50.iloc[i - 1] <= sma200.iloc[i - 1]:
                pos = {"entry_date": str(date.date()), "entry_price": price, "dir": "BUY"}
        else:
            if sma50.iloc[i] < sma200.iloc[i] and sma50.iloc[i - 1] >= sma200.iloc[i - 1]:
                pnl = (price - pos["entry_price"]) / pos["entry_price"] * 100 \
                      - COST_BPS * 2 / 10000.0 * 100
                trades.append({"entry_ts": pos["entry_date"], "exit_ts": str(date.date()),
                              "direction": "BUY",
                              "entry_price": round(pos["entry_price"], 4),
                              "exit_price": round(price, 4),
                              "net_pct": round(pnl, 6),
                              "hold_days": (date - pd.Timestamp(pos["entry_date"])).days})
                pos = None
    if pos:
        price = float(close.iloc[-1])
        pnl = (price - pos["entry_price"]) / pos["entry_price"] * 100 \
              - COST_BPS * 2 / 10000.0 * 100
        trades.append({"entry_ts": pos["entry_date"], "exit_ts": str(close.index[-1].date()),
                      "direction": "BUY",
                      "entry_price": round(pos["entry_price"], 4),
                      "exit_price": round(price, 4),
                      "net_pct": round(pnl, 6),
                      "hold_days": (close.index[-1] - pd.Timestamp(pos["entry_date"])).days,
                      "status": "OPEN"})

    # --- split IS/OOS by entry date ---
    is_trades, oos_trades = [], []
    for t in trades:
        entry = pd.Timestamp(t["entry_ts"])
        if IS_START <= entry < IS_END:
            is_trades.append(t)
        elif entry >= IS_END:
            oos_trades.append(t)

    def fmt(name, trades_in, label):
        closed = [t for t in trades_in if "status" not in t]
        s = compute_stats([t["net_pct"] for t in closed])
        s_all = compute_stats([t["net_pct"] for t in trades_in])  # incl. MTM open
        print(f"\n  {name} [{label}]")
        print(f"    trades total={len(trades_in)}  closed={len(closed)}  open={len(trades_in)-len(closed)}")
        print(f"    CLOSED-ONLY: n={s['n']} mean={s['mean_net_pct']}%  t={s['t_stat']}  "
              f"PF={s['pf']}  Sharpe={s['sharpe']}  win={s['win_rate']}  maxDD={s['max_dd_pct']}%")
        print(f"    INCL-OPEN(MTM): n={s_all['n']} mean={s_all['mean_net_pct']}%  t={s_all['t_stat']}  "
              f"PF={s_all['pf']}  Sharpe={s_all['sharpe']}  win={s_all['win_rate']}  maxDD={s_all['max_dd_pct']}%")
        return {"closed_only": s, "incl_open_mtm": s_all}

    is_stats = fmt("IS", is_trades, "2010-01-01..2022-12-31")
    oos_stats = fmt("OOS", oos_trades, "2023-01-01..2026-12-05")

    # full-sample (all trades incl. pre-2010) for reference
    full_s = compute_stats([t["net_pct"] for t in trades if "status" not in t])
    print(f"\n  FULL (2003-2026, closed only): n={full_s['n']} t={full_s['t_stat']} PF={full_s['pf']} Sharpe={full_s['sharpe']}")

    ledger = {
        "strategy": "fu_es_trend_extended",
        "generated_at": datetime.now().isoformat(),
        "meta": {
            "strategy": "ES=F 50/200 SMA trend (SMA cross, close-based)",
            "code": "alpha_engine/backtest_fu_es_trend_extended_oos.py",
            "pattern": "alpha_engine/backtest_batch9_bond_futures.py (FU_NQ_TREND) -> ES=F",
            "instrument": "ES=F", "data_source": "yfinance daily OHLC",
            "cost_bps_round_trip": COST_BPS * 2,
            "is_window": "2010-01-01..2022-12-31 (entry date)",
            "oos_window": "2023-01-01..2026-12-05 (entry date)",
            "data_start": DATA_START, "data_end": DATA_END,
            "last_bar": str(close.index[-1].date()),
            "last_close": float(close.iloc[-1]),
            "note": "OOS closed n=1 standalone; incl-OPEN(MTM) carries the open 2025-07-01 long to latest close."
        },
        "stats": {
            "is_closed_only": is_stats["closed_only"],
            "is_incl_open_mtm": is_stats["incl_open_mtm"],
            "oos_closed_only": oos_stats["closed_only"],
            "oos_incl_open_mtm": oos_stats["incl_open_mtm"],
            "full_closed_only": full_s,
        },
        "is_trades": is_trades,
        "oos_trades": oos_trades,
        "all_trades": trades,
        "paper_only": True,
    }
    out = os.path.join(REPORT_DIR, "fu_es_trend_extended_ledger.json")
    with open(out, "w") as f:
        json.dump(ledger, f, indent=2, default=str)
    print(f"\nSaved ledger: {out}")

if __name__ == "__main__":
    main()
