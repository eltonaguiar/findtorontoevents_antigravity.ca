#!/usr/bin/env python3
"""FU-08 event_drift -- paper backtest (PAPER ONLY).

Long ES=F from the close of the trading day before each FOMC decision date to
the close of the 3rd trading day after it (4 trading days total). Cost
0.05bps/side = 0.10bps round trip = 1e-5. Period 2020-01 .. 2026-12.

FOMC meeting dates (decision dates) for 2020-2026 hardcoded from the task spec.
A meeting is skipped when the required exit bar falls after the last available
data date (e.g. 2026-12-09 decision is beyond the data through 2026-12-04).
"""
from __future__ import annotations
import datetime as dt
import json
import os

import numpy as np
import pandas as pd
import yfinance as yf

ROOT = os.path.dirname(os.path.abspath(__file__))
SYMBOL = "ES=F"
COST_PER_SIDE = 0.000005
COST_RT = 2 * COST_PER_SIDE
START = "2019-06-01"
END = "2027-01-01"

FOMC = [
    # 2020
    "2020-01-29", "2020-03-03", "2020-03-15", "2020-04-29", "2020-06-10",
    "2020-07-29", "2020-09-16", "2020-11-05", "2020-12-16",
    # 2021
    "2021-01-27", "2021-03-17", "2021-04-28", "2021-06-16", "2021-07-28",
    "2021-09-22", "2021-11-03", "2021-12-15",
    # 2022
    "2022-01-26", "2022-03-16", "2022-05-04", "2022-06-15", "2022-07-27",
    "2022-09-21", "2022-11-02", "2022-12-14",
    # 2023
    "2023-02-01", "2023-03-22", "2023-05-03", "2023-06-14", "2023-07-26",
    "2023-09-20", "2023-11-01", "2023-12-13",
    # 2024
    "2024-01-31", "2024-03-20", "2024-05-01", "2024-06-12", "2024-07-31",
    "2024-09-18", "2024-11-07", "2024-12-18",
    # 2025
    "2025-01-29", "2025-03-19", "2025-05-07", "2025-06-18", "2025-07-30",
    "2025-09-17", "2025-10-29", "2025-12-10",
    # 2026
    "2026-01-28", "2026-03-18", "2026-05-06", "2026-06-17", "2026-07-29",
    "2026-09-16", "2026-11-04", "2026-12-09",
]


def main():
    h = yf.Ticker(SYMBOL).history(start=START, end=END, auto_adjust=False)
    idx = pd.DatetimeIndex(h.index).tz_localize(None)
    close = pd.Series(h["Close"].values, index=idx)

    # integer positions on the trading-day axis
    pos = {ts: i for i, ts in enumerate(idx)}
    dates = list(idx)

    trades = []
    skipped = []
    for m in FOMC:
        M = pd.Timestamp(m)
        # entry: last trading day strictly before M
        before = [ts for ts in dates if ts < M]
        if not before:
            skipped.append((m, "no trading day before meeting"))
            continue
        E = before[-1]
        # exit: 3rd trading day after M
        try:
            iM = pos.get(M)
        except Exception:
            iM = None
        if iM is None:
            # M not a trading day: use first trading day >= M as baseline
            ge = [ts for ts in dates if ts >= M]
            if not ge:
                skipped.append((m, "no trading day at/after meeting"))
                continue
            baseline_i = pos[ge[0]]
            exit_i = baseline_i + 3
        else:
            exit_i = iM + 3
        if exit_i >= len(dates):
            skipped.append((m, "exit beyond data end"))
            continue
        X = dates[exit_i]
        ep = float(close.loc[E])
        xp = float(close.loc[X])
        gross = xp / ep - 1.0
        net = gross - COST_RT
        trades.append({
            "meeting_date": m,
            "entry_date": E.date().isoformat(),
            "exit_date": X.date().isoformat(),
            "entry_ts": E.isoformat(),
            "exit_ts": X.isoformat(),
            "entry_price": round(ep, 2),
            "exit_price": round(xp, 2),
            "gross_return": gross,
            "net_return": net,
            "position": "LONG ES=F",
            "cost": COST_RT,
            "tier": "BACKTEST",
        })

    nets = np.array([t["net_return"] for t in trades])
    n = len(nets)
    mean = float(nets.mean())
    sd = float(nets.std(ddof=1)) if n > 1 else 0.0
    t_stat = mean / (sd / np.sqrt(n)) if n > 1 and sd > 0 else None
    wins = nets[nets > 0].sum()
    loss = abs(nets[nets <= 0].sum())
    pf = float(wins / loss) if loss > 0 else None
    sharpe = float(mean / sd) if sd > 0 else None
    eq = np.cumprod(1.0 + nets)
    dd = eq / np.maximum.accumulate(eq) - 1.0
    maxdd = float(dd.min()) * 100.0
    total_ret = float(eq[-1] - 1.0) if n else 0.0

    stats = {
        "n": n,
        "mean_pct": round(mean * 100.0, 4),
        "mean_net_pct": round(mean, 5),
        "t": round(t_stat, 2) if t_stat is not None else None,
        "PF": round(pf, 2) if pf is not None else None,
        "Sharpe": round(sharpe, 3) if sharpe is not None else None,
        "maxDD_pct": round(maxdd, 2),
        "total_return": round(total_ret, 4),
        "data_kind": "BACKTEST-DAILY",
    }

    ledger = {
        "strategy": "fu08_event_drift",
        "id": "FU-08",
        "agent": "hermes-desktop",
        "protocol": "strategy-record/v1",
        "data_kind": "BACKTEST-DAILY",
        "asset_class": "FUTURES",
        "universe": ["ES=F"],
        "period": {"start": "2020-01-01", "end": "2026-12-31"},
        "rule": "Long ES=F from close of trading day before each FOMC decision through close of 3rd trading day after it (4 trading days), 2020-2026.",
        "cost_bps_per_side": 0.05,
        "cost_round_trip": COST_RT,
        "initial_capital": 1.0,
        "final_capital": round(1.0 + total_ret, 6),
        "total_return": round(total_ret, 6),
        "num_trades": n,
        "stats": stats,
        "trades": trades,
        "skipped_meetings": skipped,
        "conventions": {
            "event": "FOMC decision dates (hardcoded 2020-2026 list)",
            "hold_period": "4 trading days total (entry day before, exit 3 days after)",
            "cost": "0.05 bps per side (0.10 bps round trip)",
            "data_source": "yfinance ES=F daily (2019-06..2026-12)",
        },
    }

    out = os.path.join(ROOT, "reports", "fu08_event_drift_ledger.json")
    with open(out, "w") as f:
        json.dump(ledger, f, indent=2, default=str)
    print(json.dumps(stats, indent=2))
    print("ledger ->", out)
    print("skipped:", skipped)
    print("first trades:")
    for t in trades[:5]:
        print(" ", t["meeting_date"], t["entry_date"], t["exit_date"], round(t["net_return"] * 100, 3))
    print("last trades:")
    for t in trades[-3:]:
        print(" ", t["meeting_date"], t["entry_date"], t["exit_date"], round(t["net_return"] * 100, 3))


if __name__ == "__main__":
    main()
