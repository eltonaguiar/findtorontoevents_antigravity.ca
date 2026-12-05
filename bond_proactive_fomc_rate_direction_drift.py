#!/usr/bin/env python3
"""bond_proactive_fomc_rate_direction_drift.py

FOMC post-meeting drift conditional on the policy direction (PAPER ONLY, BACKTEST).
Rule: after each FOMC statement date (2020-2026), if the effective fed funds rate
(DFF) DECREASED -> long TLT for 5 trading days; if it INCREASED -> short TLT for
5 trading days; if essentially unchanged -> flat (no trade).
Entry = close of the statement day (decision released 14:00 ET), exit = close
5 trading days later. Cost = 2 sides x 0.05 bps = 1e-5.
Falsifier: if n>=30 and clustered t < 1.5, or mean net <= 0 at n>=30, the
direction-conditional drift edge is false.
FOMC dates: official Fed calendar + FRASER (incl. the 2020-03-03 and
2020-03-15 unscheduled meetings; the 2020-03-17/18 meeting was cancelled).
Data: yfinance TLT daily adjusted close; FRED DFF (fredgraph.csv).
"""
import json
import urllib.request

import numpy as np
import pandas as pd
import yfinance as yf

HOLD = 5
COST_RT = 2 * 0.05e-4
FOMC_DATES = [
    "2020-01-29", "2020-03-03", "2020-03-15", "2020-04-29", "2020-06-10",
    "2020-07-29", "2020-09-16", "2020-11-05", "2020-12-16",
    "2021-01-27", "2021-03-17", "2021-04-28", "2021-06-16", "2021-07-28",
    "2021-09-22", "2021-11-03", "2021-12-15",
    "2022-01-26", "2022-03-16", "2022-05-04", "2022-06-15", "2022-07-27",
    "2022-09-21", "2022-11-02", "2022-12-14",
    "2023-02-01", "2023-03-22", "2023-05-03", "2023-06-14", "2023-07-26",
    "2023-09-20", "2023-11-01", "2023-12-13",
    "2024-01-31", "2024-03-20", "2024-05-01", "2024-06-12", "2024-07-31",
    "2024-09-18", "2024-11-07", "2024-12-18",
    "2025-01-29", "2025-03-19", "2025-05-07", "2025-06-18", "2025-07-30",
    "2025-09-17", "2025-10-29", "2025-12-10",
    "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17", "2026-07-29",
    "2026-09-16", "2026-10-28",
]

def fetch_dff():
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFF"
    raw = urllib.request.urlopen(url, timeout=30).read().decode().strip().splitlines()
    rows = []
    for l in raw[1:]:
        parts = l.split(",")
        if len(parts) == 2 and parts[1] not in ("", "."):
            rows.append((parts[0], float(parts[1])))
    s = pd.Series(dict(rows))
    s.index = pd.to_datetime(s.index)
    return s.sort_index()

def run():
    _df = yf.download("TLT", start="2019-12-01", end="2026-12-31",
                      progress=False, auto_adjust=True)
    if isinstance(_df.columns, pd.MultiIndex):
        tlt = _df["Close"]["TLT"].dropna()
    else:
        tlt = _df["Close"].dropna()
    dates = list(tlt.index)
    dff = fetch_dff()
    trades = []
    for ev in FOMC_DATES:
        evd = pd.Timestamp(ev)
        entry_dates = [d for d in dates if d >= evd]
        if not entry_dates:
            continue
        entry_date = entry_dates[0]
        idx = dates.index(entry_date)
        xidx = idx + HOLD
        if xidx >= len(dates):
            continue
        # classify direction from DFF observations on/after the statement date
        wins = dff[dff.index >= evd]
        if len(wins) < 2:
            continue
        chg = float(wins.iloc[1]) - float(wins.iloc[0])
        if abs(chg) < 0.02:
            continue  # essentially unchanged -> flat
        direction = 1 if chg < 0 else -1  # cut -> long, hike -> short
        p0 = float(tlt.iloc[idx])
        p1 = float(tlt.iloc[xidx])
        g = direction * (p1 / p0 - 1.0)
        net = g - COST_RT
        trades.append({
            "entry_date": entry_date.strftime("%Y-%m-%d"),
            "exit_date": dates[xidx].strftime("%Y-%m-%d"),
            "entry_tlt_price": round(p0, 4),
            "exit_tlt_price": round(p1, 4),
            "dff_change": round(chg, 3),
            "gross_return": round(g, 6),
            "net_return": round(net, 6),
            "net_pct": round(net * 100, 4),
            "cost": COST_RT,
            "position": "long_tlt" if direction == 1 else "short_tlt",
            "tier": "BACKTEST",
        })

    nets = np.array([t["net_return"] for t in trades])
    n = len(nets)
    mean = float(nets.mean()) if n else 0.0
    std = float(nets.std(ddof=1)) if n > 1 else 0.0
    t_iid = mean / (std / np.sqrt(n)) if n > 1 and std > 0 else None
    s = pd.Series([t["net_pct"] for t in trades], index=[t["entry_date"] for t in trades])
    day_means = s.groupby(level=0).mean()
    t_cl = (float(day_means.mean()) / (float(day_means.std(ddof=1)) / np.sqrt(len(day_means)))
             if len(day_means) > 1 and float(day_means.std(ddof=1)) > 0 else None)
    wins_sum = float(nets[nets > 0].sum())
    losses = float(abs(nets[nets <= 0].sum()))
    pf = round(wins_sum / losses, 2) if losses else None
    eq = np.cumprod(1 + nets)
    peak = np.maximum.accumulate(np.concatenate([[1.0], eq]))
    mdd = float((np.concatenate([[1.0], eq]) / peak - 1).min()) * 100
    sharp = mean / std if std > 0 else 0.0

    ledger = {
        "strategy_id": "BOND_FOMC_RATE_DIRECTION_DRIFT",
        "strategy_name": "bond_proactive_fomc_rate_direction_drift",
        "asset_class": "BOND",
        "description": ("FOMC post-meeting drift conditional on fed-funds direction: long TLT after "
                        "cuts, short TLT after hikes, 5 trading days"),
        "data_source": "yfinance TLT daily adjusted close; FRED DFF (fredgraph.csv); official FOMC calendar",
        "data_kind": "BACKTEST-DAILY",
        "period": "2020-01-01..2026-12-31",
        "rule": ("After each FOMC statement date: DFF decreased -> long TLT, DFF increased -> short TLT "
                 "for 5 trading days; unchanged -> flat; cost 0.05 bps/side x 2 sides"),
        "cost_bps_per_side": 0.05,
        "cost_round_trip_bps": 0.1,
        "stats": {
            "n": n, "mean_pct": round(mean * 100, 4), "t_iid": round(t_iid, 3) if t_iid else None,
            "t_clustered": round(t_cl, 3) if t_cl else None, "PF": pf,
            "Sharpe": round(sharp, 3), "maxDD_pct": round(mdd, 3),
            "win_rate_pct": round(100 * (nets > 0).mean(), 1) if n else None,
        },
        "trades": trades,
    }
    out = "reports/bond_proactive_fomc_rate_direction_drift_ledger.json"
    with open(out, "w") as f:
        json.dump(ledger, f, indent=2)
    print(json.dumps(ledger["stats"], indent=2))
    print("ledger:", out, "trades:", n)

if __name__ == "__main__":
    run()
