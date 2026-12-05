#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
options_proactive_vxx_contango_trend.py  (PAPER ONLY, BACKTEST-DAILY)
OPTIONS: VXX short-contango with a trend filter.
Short VXX only when VIX < VIX3M (contango) AND VXX close is below its own
20-day SMA (downtrend already established). Signal at close t, entry at close t,
fixed 10-trading-day time exit. Cost 0.05 bps/side (1e-5 rt fraction).
Window 2020-2026.
Writes reports/options_proactive_vxx_contango_trend_ledger.json and prints a stats JSON.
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
HOLD = 10
SMA_N = 20

STRATEGY_ID = "OPTIONS_VXX_CONTANGO_TREND"
STRATEGY_NAME = "options_proactive_vxx_contango_trend"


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


def run():
    vix = load_series(os.path.join(HUB, "VIX_1d.csv"))
    vix3m = load_series(os.path.join(HUB, "VIX3M_1d.csv"))
    vxx = load_series(os.path.join(HUB, "VXX_1d.csv"))

    common = vix.index.intersection(vix3m.index).intersection(vxx.index)
    df = pd.DataFrame({
        "vix": vix.reindex(common),
        "vix3m": vix3m.reindex(common),
        "vxx": vxx.reindex(common),
    })
    df = df.dropna().sort_index()
    df["sma20"] = df["vxx"].rolling(SMA_N, min_periods=SMA_N).mean()
    df = df.loc[START:]
    df = df.dropna(subset=["sma20"])
    df["contango"] = df["vix"] < df["vix3m"]
    df["trend"] = df["vxx"] < df["sma20"]
    df["signal"] = df["contango"] & df["trend"]

    dates = df.index
    px = df["vxx"].values
    sig = df["signal"].values
    n = len(df)

    trades = []
    i = 0
    while i < n:
        if sig[i] and not np.isnan(px[i]):
            entry_i = i
            entry_px = float(px[i])
            exit_i = min(entry_i + HOLD, n - 1)
            exit_px = float(px[exit_i])
            gross = 1.0 - exit_px / entry_px
            net = gross - COST_RT
            trades.append({
                "entry_date": dates[entry_i].strftime("%Y-%m-%d"),
                "exit_date": dates[exit_i].strftime("%Y-%m-%d"),
                "entry_price": round(entry_px, 4),
                "exit_price": round(exit_px, 4),
                "gross_return": gross,
                "net_return": net,
                "net_pct": net * 100.0,
                "cost": COST_RT,
                "position": "short_vxx",
                "tier": "BACKTEST",
            })
            i = exit_i + 1
        else:
            i += 1

    stats = compute_stats(trades)

    ledger = {
        "strategy_id": STRATEGY_ID,
        "strategy_name": STRATEGY_NAME,
        "asset_class": "OPTIONS",
        "description": "Short VXX only when VIX < VIX3M (contango) and VXX is below its 20-day SMA (downtrend); 10-day hold.",
        "data_source": "free yfinance VIX/VIX3M/VXX daily adjusted close (2020-2026)",
        "data_kind": "BACKTEST-DAILY",
        "period": f"{START}..{END}",
        "rule": "At close t, if VIX < VIX3M AND VXX close < VXX 20-day SMA, short VXX at that close; exit at close 10 trading days later. Flat otherwise. PAPER ONLY.",
        "cost_bps_per_side": 0.05,
        "cost_round_trip_bps": 0.1,
        "stats": stats,
        "trades": trades,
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
