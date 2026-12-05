#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
forex_proactive_zscore_reversion.py  (PAPER ONLY, BACKTEST-DAILY)
FOREX: 20-day z-score mean reversion on EURUSD and GBPUSD.
z < -1.5 -> long, z > +1.5 -> short (signal at close t, executed at close t).
Exit when z reverts to 0 (long: z>=0; short: z<=0) or after 10 trading days (time exit).
Cost 0.05 bps/side (1e-5 rt fraction). Window 2020-2026.
Writes reports/forex_proactive_zscore_reversion_ledger.json and prints a stats JSON.
"""
import json
import os
import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.abspath(__file__))
HUB = os.path.join(REPO, "data", "cache", "hub_scan")
REPORTS = os.path.join(REPO, "reports")
START = "2020-01-01"
END = "2026-12-31"
COST_RT = 1e-5          # 0.05 bps/side * 2 sides
Z_ENTRY = 1.5
Z_EXIT = 0.0
HOLD = 10
Z_N = 20

STRATEGY_ID = "FOREX_ZSCORE_REVERSION"
STRATEGY_NAME = "forex_proactive_zscore_reversion"
SYMBOLS = ["EURUSD=X", "GBPUSD=X"]


def load_series(path, col="Adj Close"):
    df = pd.read_csv(path, parse_dates=True)
    if "Date" in df.columns:
        df = df.set_index("Date")
    s = df[col]
    if isinstance(s, pd.DataFrame):      # MultiIndex safety
        s = s.iloc[:, 0]
    s = pd.to_numeric(s, errors="coerce").dropna()
    s.index = pd.to_datetime(s.index)
    return s


def run_symbol(sym):
    p = os.path.join(HUB, f"{sym}_1d.csv")
    close = load_series(p)
    df = pd.DataFrame({"px": close}).sort_index()
    df["mean"] = df["px"].rolling(Z_N, min_periods=Z_N).mean()
    df["std"] = df["px"].rolling(Z_N, min_periods=Z_N).std()
    df["z"] = (df["px"] - df["mean"]) / df["std"]
    df = df.loc[START:]
    df = df.dropna(subset=["z"])
    dates = df.index
    px = df["px"].values
    z = df["z"].values
    n = len(df)

    trades = []
    i = 0
    position = None          # "long" | "short"
    entry_i = None
    entry_px = None
    while i < n:
        if position is None:
            if z[i] <= -Z_ENTRY:
                position, entry_i, entry_px = "long", i, float(px[i])
            elif z[i] >= Z_ENTRY:
                position, entry_i, entry_px = "short", i, float(px[i])
            i += 1
            continue
        # in position: check exits
        exited = False
        if position == "long" and z[i] >= Z_EXIT:
            exited = True
        elif position == "short" and z[i] <= Z_EXIT:
            exited = True
        elif (i - entry_i) >= HOLD:
            exited = True
        if exited:
            exit_px = float(px[i])
            if position == "long":
                gross = exit_px / entry_px - 1.0
            else:
                gross = 1.0 - exit_px / entry_px
            net = gross - COST_RT
            trades.append({
                "symbol": sym,
                "entry_date": dates[entry_i].strftime("%Y-%m-%d"),
                "exit_date": dates[i].strftime("%Y-%m-%d"),
                "entry_price": round(entry_px, 5),
                "exit_price": round(exit_px, 5),
                "gross_return": gross,
                "net_return": net,
                "net_pct": net * 100.0,
                "cost": COST_RT,
                "position": position,
                "tier": "BACKTEST",
            })
            position = None
            entry_i = entry_px = None
        i += 1
    return trades


def run():
    all_trades = []
    for sym in SYMBOLS:
        all_trades.extend(run_symbol(sym))
    all_trades.sort(key=lambda t: t["entry_date"])
    stats = compute_stats(all_trades)

    ledger = {
        "strategy_id": STRATEGY_ID,
        "strategy_name": STRATEGY_NAME,
        "asset_class": "FOREX",
        "description": "20-day z-score mean reversion on EURUSD/GBPUSD: z<-1.5 long, z>+1.5 short; exit at z=0 or 10d time exit.",
        "data_source": "free yfinance EURUSD=X/GBPUSD=X daily adjusted close (2020-2026)",
        "data_kind": "BACKTEST-DAILY",
        "period": f"{START}..{END}",
        "rule": "At close t compute z = (P - SMA20)/STD20 of the pair. z<=-1.5 -> long at close t; z>=+1.5 -> short at close t. Exit at close when z cross back through 0 for the position side, or after 10 trading days. One position per symbol at a time. PAPER ONLY.",
        "cost_bps_per_side": 0.05,
        "cost_round_trip_bps": 0.1,
        "stats": stats,
        "trades": all_trades,
    }
    os.makedirs(REPORTS, exist_ok=True)
    out_p = os.path.join(REPORTS, f"{STRATEGY_NAME}_ledger.json")
    with open(out_p, "w") as f:
        json.dump(ledger, f, indent=1)
    print(json.dumps({"strategy": STRATEGY_NAME, "ledger": out_p,
                      "stats": stats}, indent=1))


def compute_stats(trades):
    if not trades:
        return {}
    nr = np.array([t["net_return"] for t in trades])
    net_pct = nr * 100.0
    n = len(nr)
    mean_pct = float(net_pct.mean())
    if n > 1:
        t_iid = float(net_pct.mean() / (net_pct.std(ddof=1) / np.sqrt(n)))
    else:
        t_iid = 0.0
    tr = pd.DataFrame(trades)
    cl = tr.groupby("entry_date")["net_pct"].mean()
    if len(cl) > 1:
        t_cl = float(cl.mean() / (cl.std(ddof=1) / np.sqrt(len(cl))))
    else:
        t_cl = 0.0
    pos = nr[nr > 0].sum()
    neg = -nr[nr < 0].sum()
    pf = float(pos / neg) if neg > 0 else float("inf")
    eq = np.cumprod(1.0 + nr)
    dd = eq / np.maximum.accumulate(eq) - 1.0
    maxdd = float(dd.min() * 100.0)
    wr = float((nr > 0).mean() * 100.0)
    sharpe = float(np.mean(nr) / np.std(nr, ddof=1) * np.sqrt(252)) if n > 1 else 0.0
    return {
        "n": int(n),
        "mean_pct": round(mean_pct, 4),
        "t_iid": round(t_iid, 3),
        "t_clustered": round(t_cl, 3),
        "PF": round(pf, 3),
        "Sharpe": round(sharpe, 3),
        "maxDD_pct": round(maxdd, 3),
        "win_rate_pct": round(wr, 2),
    }


if __name__ == "__main__":
    run()
