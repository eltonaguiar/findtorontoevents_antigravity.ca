#!/usr/bin/env python3
"""bond_proactive_tips_breakeven_momentum.py

TIPS breakeven-proxy momentum (PAPER ONLY, BACKTEST).
Signal: TIP 20d return - TLT 20d return > 0.5% -> long TIP / short TLT;
        TLT - TIP > 0.5% -> long TLT / short TIP.
Hold up to 10 trading days; reverse early if the opposite threshold trips.
Dollar-neutral equal-weight: gross = 0.5*leg1_ret - 0.5*leg2_ret.
Timing: signal decided at close of bar i, executed at close of bar i+1.
        a reversal exits the old leg and enters the new leg at the same close.
Cost: 0.05 bps per side; a 2-leg round trip = 4 sides = 0.2 bps = 2e-5.
Data: yfinance TIP/TLT daily adjusted close, 2020-01-01..2026-12-31.
Distinct from the retired BD-04 (FRED T10YIE level rule): this is a direct
ETF-pair price momentum on the relative 20d return.
"""
import json
import numpy as np
import pandas as pd
import yfinance as yf

HOLD_DAYS = 10
THRESH = 0.005
COST_RT = 4 * 0.05e-4
START = "2020-01-01"

def load(tickers):
    df = yf.download(tickers, start="2019-06-01", end="2026-12-31",
                     progress=False, auto_adjust=True)
    return df["Close"] if isinstance(df.columns, pd.MultiIndex) else df

def run():
    px = load(["TIP", "TLT"]).dropna()
    px = px[px.index >= START]
    tip, tlt = px["TIP"], px["TLT"]
    spread = tip.pct_change(20) - tlt.pct_change(20)
    long_sig = spread > THRESH
    short_sig = spread < -THRESH

    dates = list(px.index)
    pos = 0
    entry_exec = None
    trades = []
    for i in range(1, len(dates)):
        if pos == 0:
            if long_sig.iloc[i] or short_sig.iloc[i]:
                pos = 1 if long_sig.iloc[i] else -1
                entry_exec = i + 1
                if entry_exec >= len(dates):
                    break
            continue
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
        entry_tip = float(tip.iloc[entry_exec])
        exit_tip = float(tip.iloc[exit_exec])
        entry_tlt = float(tlt.iloc[entry_exec])
        exit_tlt = float(tlt.iloc[exit_exec])
        if pos == 1:
            g = 0.5 * (exit_tip / entry_tip - 1) - 0.5 * (exit_tlt / entry_tlt - 1)
            position = "long_tip_short_tlt"
        else:
            g = 0.5 * (exit_tlt / entry_tlt - 1) - 0.5 * (exit_tip / entry_tip - 1)
            position = "long_tlt_short_tip"
        net = g - COST_RT
        trades.append({
            "entry_date": dates[entry_exec].strftime("%Y-%m-%d"),
            "exit_date": dates[exit_exec].strftime("%Y-%m-%d"),
            "entry_tip_price": round(entry_tip, 4),
            "exit_tip_price": round(exit_tip, 4),
            "entry_tlt_price": round(entry_tlt, 4),
            "exit_tlt_price": round(exit_tlt, 4),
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
        "strategy_id": "BOND_TIPS_BREAKEVEN_MOMENTUM",
        "strategy_name": "bond_proactive_tips_breakeven_momentum",
        "asset_class": "BOND",
        "description": "TIP/TLT 20d return spread momentum (breakeven proxy), dollar-neutral, 10d hold",
        "data_source": "yfinance TIP/TLT daily adjusted close (2020-2026)",
        "data_kind": "BACKTEST-DAILY",
        "period": "2020-01-01..2026-12-31",
        "rule": ("TIP 20d return - TLT 20d return > 0.5% -> long TIP/short TLT; "
                 "TLT - TIP > 0.5% -> long TLT/short TIP; hold 10d or until reversal"),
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
    out = "reports/bond_proactive_tips_breakeven_momentum_ledger.json"
    with open(out, "w") as f:
        json.dump(ledger, f, indent=2)
    print(json.dumps(ledger["stats"], indent=2))
    print("ledger:", out, "trades:", n)

if __name__ == "__main__":
    run()
