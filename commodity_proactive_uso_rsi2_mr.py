#!/usr/bin/env python3
"""
COMMODITY crude oil mean reversion on USO RSI(2) extremes, PAPER ONLY.

USO RSI(2) < 10 -> long, hold 5 trading days; RSI(2) > 90 -> short, hold 5 trading days.
Only one position at a time (non-overlapping); signal evaluated at close, entry at that close.
Cost 0.05 bps/side (2 sides round trip = 0.1 bps).
Data: free yfinance USO (crude ETF proxy; preferred over CL futures: no roll cost).
"""
import json
import os
import numpy as np
import pandas as pd
import yfinance as yf

ROOT = os.path.dirname(os.path.abspath(__file__))
TICKER = "USO"
START, END = "2020-01-01", "2026-12-31"
RSI_PERIOD, LOWER, UPPER = 2, 10.0, 90.0
HOLD = 5
COST_BPS_PER_SIDE = 0.05
COST_ROUND_TRIP = 2 * COST_BPS_PER_SIDE / 1e4  # 0.1 bps decimal

STRATEGY_ID = "COMMODITY_USO_RSI2_MR"
STRATEGY_NAME = "commodity_proactive_uso_rsi2_mr"

CACHE = os.path.join(ROOT, "data", "cache", "commodity_proactive_uso_rsi2.csv")


def rsi(close, period):
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    ag = gain.rolling(period).mean()
    al = loss.rolling(period).mean()
    rs = ag / al
    return 100.0 - 100.0 / (1.0 + rs)


def main():
    if os.path.exists(CACHE):
        px = pd.read_csv(CACHE, index_col=0, parse_dates=True)
        px["Close"] = pd.to_numeric(px["Close"], errors="coerce")
    else:
        d = yf.download(TICKER, start=START, end=END, auto_adjust=True, progress=False)
        c = d["Close"]
        c = c.iloc[:, 0] if isinstance(c, pd.DataFrame) else c
        px = pd.DataFrame({"Close": c})
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        px.to_csv(CACHE)
    close = px["Close"]
    r = rsi(close, RSI_PERIOD)
    dates = px.index
    trades = []
    i = RSI_PERIOD + 1
    while i < len(dates) - HOLD:
        sig = float(r.iloc[i])
        if np.isnan(sig):
            i += 1
            continue
        if sig < LOWER:
            pos = "long"
        elif sig > UPPER:
            pos = "short"
        else:
            i += 1
            continue
        exit_i = i + HOLD
        entry_date = dates[i]
        exit_date = dates[exit_i]
        entry_p = float(close.iloc[i])
        exit_p = float(close.iloc[exit_i])
        ret = exit_p / entry_p - 1.0
        gross = ret if pos == "long" else -ret
        net = gross - COST_ROUND_TRIP
        trades.append({
            "entry_date": entry_date.strftime("%Y-%m-%d"),
            "exit_date": exit_date.strftime("%Y-%m-%d"),
            "entry_price": round(entry_p, 4),
            "exit_price": round(exit_p, 4),
            "signal_rsi2": round(sig, 2),
            "gross_return": round(gross, 6),
            "net_return": round(net, 6),
            "net_pct": round(net * 100, 4),
            "cost": round(COST_ROUND_TRIP, 8),
            "position": pos,
            "tier": "BACKTEST",
        })
        i = exit_i + 1  # non-overlapping; re-evaluate after exit

    n = len(trades)
    nets = np.array([t["net_return"] for t in trades])
    mean = float(nets.mean())
    std = float(nets.std(ddof=1)) if n > 1 else 0.0
    t_iid = float(mean / (std / np.sqrt(n))) if std > 0 and n > 1 else 0.0
    # entry-date clustered t: cluster by entry date (Week of same date)
    grp = {}
    for t in trades:
        grp.setdefault(t["entry_date"], []).append(t["net_return"])
    cmeans = np.array([np.mean(v) for v in grp.values()])
    cstd = float(cmeans.std(ddof=1)) if len(cmeans) > 1 else 0.0
    t_clustered = float(cmeans.mean() / (cstd / np.sqrt(len(cmeans)))) if cstd > 0 and len(cmeans) > 1 else 0.0
    wins = nets[nets > 0]
    losses = nets[nets < 0]
    PF = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else (float("inf") if len(wins) > 0 else 0.0)
    sharpe = float(mean / std) if std > 0 else 0.0
    win_rate = float((nets > 0).mean() * 100.0)
    eq = np.cumprod(1.0 + nets)
    peak = np.maximum.accumulate(eq)
    dd = eq / peak - 1.0
    maxdd = float(dd.min()) if len(dd) else 0.0

    stats = {
        "n": n,
        "mean_pct": round(mean * 100, 4),
        "t_iid": round(t_iid, 3),
        "t_clustered": round(t_clustered, 3),
        "PF": round(PF, 3),
        "Sharpe": round(sharpe, 3),
        "maxDD_pct": round(maxdd * 100, 3),
        "win_rate_pct": round(win_rate, 1),
    }
    ledger = {
        "strategy_id": STRATEGY_ID,
        "strategy_name": STRATEGY_NAME,
        "asset_class": "COMMODITY",
        "description": "Crude oil mean reversion on USO RSI(2) extremes: RSI(2)<10 long, RSI(2)>90 short, 5d hold",
        "data_source": "free yfinance USO daily adjusted close (2020-2026), ETF proxy preferred over CL futures (no roll cost)",
        "data_kind": "BACKTEST-DAILY",
        "period": f"{START}..{END}",
        "rule": "USO RSI(2) < 10 -> long 5 trading days; RSI(2) > 90 -> short 5 trading days; one position at a time, signal at close entry at that close. PAPER ONLY.",
        "cost_bps_per_side": COST_BPS_PER_SIDE,
        "cost_round_trip_bps": 2 * COST_BPS_PER_SIDE,
        "stats": stats,
        "trades": trades,
    }
    out = os.path.join(ROOT, "reports", f"{STRATEGY_NAME}_ledger.json")
    with open(out, "w") as f:
        json.dump(ledger, f, indent=1)
    print(json.dumps({k: stats[k] for k in ("n", "mean_pct", "t_iid", "t_clustered", "PF", "Sharpe", "maxDD_pct", "win_rate_pct")}, indent=1))
    print("ledger:", out)
    print("first trades:", json.dumps(trades[:3], indent=1))


if __name__ == "__main__":
    main()
