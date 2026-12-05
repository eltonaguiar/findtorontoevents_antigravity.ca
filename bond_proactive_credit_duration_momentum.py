#!/usr/bin/env python3
"""bond_proactive_credit_duration_momentum.py

Aggregate credit duration momentum (PAPER ONLY, BACKTEST).
Signal: LQD 20d return - HYG 20d return > 1% -> long LQD / short HYG;
        HYG 20d return - LQD 20d return > 1% -> long HYG / short LQD.
Hold up to 10 trading days; reverse early if the opposite threshold trips.
Dollar-neutral equal-weight: gross = 0.5*leg1_ret - 0.5*leg2_ret.
Timing: signal decided at close of bar i, executed at close of bar i+1.
        a reversal exits the old leg and enters the new leg at the same close.
Cost: 0.05 bps per side; a 2-leg round trip = 4 sides = 0.2 bps = 2e-5.
Data: yfinance LQD/HYG daily adjusted close, 2020-01-01..2026-12-31.
"""
import json
import numpy as np
import pandas as pd
import yfinance as yf

HOLD_DAYS = 10
THRESH = 0.01
COST_RT = 4 * 0.05e-4
START = "2020-01-01"

def load(tickers):
    df = yf.download(tickers, start="2019-06-01", end="2026-12-31",
                     progress=False, auto_adjust=True)
    return df["Close"] if isinstance(df.columns, pd.MultiIndex) else df

def run():
    px = load(["LQD", "HYG"]).dropna()
    px = px[px.index >= START]
    lqd, hyg = px["LQD"], px["HYG"]
    spread = lqd.pct_change(20) - hyg.pct_change(20)
    long_sig = spread > THRESH
    short_sig = spread < -THRESH

    dates = list(px.index)
    pos = 0
    entry_exec = None   # bar index whose close is the entry price
    trades = []
    for i in range(1, len(dates)):
        if pos == 0:
            if long_sig.iloc[i] or short_sig.iloc[i]:
                pos = 1 if long_sig.iloc[i] else -1
                entry_exec = i + 1
                if entry_exec >= len(dates):
                    break
            continue
        # in a position: decide exit/reversal at close of bar i
        exit_now = False
        flip = 0
        if pos == 1 and short_sig.iloc[i]:
            exit_now, flip = True, -1
        elif pos == -1 and long_sig.iloc[i]:
            exit_now, flip = True, 1
        elif i - entry_exec >= HOLD_DAYS:
            exit_now = True
        if not exit_now:
            continue
        exit_exec = i + 1
        if exit_exec >= len(dates):
            break
        entry_lqd = float(lqd.iloc[entry_exec])
        exit_lqd = float(lqd.iloc[exit_exec])
        entry_hyg = float(hyg.iloc[entry_exec])
        exit_hyg = float(hyg.iloc[exit_exec])
        if pos == 1:
            g = 0.5 * (exit_lqd / entry_lqd - 1) - 0.5 * (exit_hyg / entry_hyg - 1)
            position = "long_lqd_short_hyg"
        else:
            g = 0.5 * (exit_hyg / entry_hyg - 1) - 0.5 * (exit_lqd / entry_lqd - 1)
            position = "long_hyg_short_lqd"
        net = g - COST_RT
        trades.append({
            "entry_date": dates[entry_exec].strftime("%Y-%m-%d"),
            "exit_date": dates[exit_exec].strftime("%Y-%m-%d"),
            "entry_lqd_price": round(entry_lqd, 4),
            "exit_lqd_price": round(exit_lqd, 4),
            "entry_hyg_price": round(entry_hyg, 4),
            "exit_hyg_price": round(exit_hyg, 4),
            "gross_return": round(g, 6),
            "net_return": round(net, 6),
            "net_pct": round(net * 100, 4),
            "cost": COST_RT,
            "position": position,
            "tier": "BACKTEST",
        })
        if flip:
            pos = flip
            entry_exec = exit_exec
        else:
            pos = 0
            entry_exec = None

    nets = np.array([t["net_return"] for t in trades])
    n = len(nets)
    mean = float(nets.mean()) if n else 0.0
    std = float(nets.std(ddof=1)) if n > 1 else 0.0
    t_iid = mean / (std / np.sqrt(n)) if n > 1 and std > 0 else None
    s = pd.Series([t["net_pct"] for t in trades], index=[t["entry_date"] for t in trades])
    day_means = s.groupby(level=0).mean()
    t_cl = (float(day_means.mean()) / (float(day_means.std(ddof=1)) / np.sqrt(len(day_means)))
             if len(day_means) > 1 and float(day_means.std(ddof=1)) > 0 else None)
    wins = float(nets[nets > 0].sum())
    losses = float(abs(nets[nets <= 0].sum()))
    pf = round(wins / losses, 2) if losses else None
    eq = np.cumprod(1 + nets)
    peak = np.maximum.accumulate(np.concatenate([[1.0], eq]))
    mdd = float((np.concatenate([[1.0], eq]) / peak - 1).min()) * 100
    sharp = mean / std if std > 0 else 0.0

    ledger = {
        "strategy_id": "BOND_AGGREGATE_CREDIT_MOMENTUM",
        "strategy_name": "bond_proactive_credit_duration_momentum",
        "asset_class": "BOND",
        "description": "LQD/HYG 20d return spread momentum, dollar-neutral, 10d hold",
        "data_source": "yfinance LQD/HYG daily adjusted close (2020-2026)",
        "data_kind": "BACKTEST-DAILY",
        "period": "2020-01-01..2026-12-31",
        "rule": ("LQD 20d return - HYG 20d return > 1% -> long LQD/short HYG; "
                 "HYG - LQD > 1% -> long HYG/short LQD; hold 10d or until reversal"),
        "cost_bps_per_side": 0.05,
        "cost_round_trip_bps": 0.2,
        "stats": {
            "n": n, "mean_pct": round(mean * 100, 4), "t_iid": round(t_iid, 3) if t_iid else None,
            "t_clustered": round(t_cl, 3) if t_cl else None, "PF": pf,
            "Sharpe": round(sharp, 3), "maxDD_pct": round(mdd, 3),
            "win_rate_pct": round(100 * (nets > 0).mean(), 1) if n else None,
        },
        "trades": trades,
    }
    out = "reports/bond_proactive_credit_duration_momentum_ledger.json"
    with open(out, "w") as f:
        json.dump(ledger, f, indent=2)
    print(json.dumps(ledger["stats"], indent=2))
    print("ledger:", out, "trades:", n)

if __name__ == "__main__":
    run()
