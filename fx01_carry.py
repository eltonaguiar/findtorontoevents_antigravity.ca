#!/usr/bin/env python3
"""FX-01 carry_long_high_yield -- paper backtest (PAPER ONLY).

Universe: FXA (AUD), FXB (GBP), FXC (CAD), FXF (CHF), EWZ (Brazil real proxy;
BZF is delisted on Yahoo -- HTTP 404 "Quote not found", so EWZ is used per task
instructions and recorded here).

Carry proxy: trailing 12-month distribution yield of each currency ETF,
computed at each month-end signal date as
    TTM_yield(t) = sum(dividends with ex-date in (t-365d, t]) / close(t)
Currency ETFs pass through the foreign-vs-USD short-term interest differential
as distributions, so the TTM distribution yield is a defensible proxy for the
interest-rate carry of each currency vs USD. FXF (CHF) has zero distributions
after 2024-04 (negative rate regime) -> ~0 carry, which is correct.

Rule: at the close of the last trading day of each month, go long the ETF with
the highest TTM yield. Hold to the close of the last trading day of the next
month (monthly rebalance). Long-only (no short leg), so cost = 0.05bps/side
per task spec = 0.10bps round trip = 1e-5 per trade. Period 2020-01 .. 2026-12.
"""
from __future__ import annotations
import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd
import yfinance as yf

ROOT = os.path.dirname(os.path.abspath(__file__))
UNIVERSE = ["FXA", "FXB", "FXC", "FXF", "EWZ"]
# EWZ stands in for the Brazilian real (BZF delisted). Recorded here.
BRAZIL_PROXY = "EWZ"
START = "2018-06-01"
END = "2027-01-01"
COST_PER_SIDE = 0.000005   # 0.05 bps
COST_RT = 2 * COST_PER_SIDE  # 0.1 bps = 1e-5
BT_START = dt.date(2020, 1, 1)
BT_END = dt.date(2026, 12, 31)


def main():
    # ---- download -----------------------------------------------------------
    px = pd.DataFrame()
    div = {}
    for tk in UNIVERSE:
        t = yf.Ticker(tk)
        h = t.history(start=START, end=END, auto_adjust=False)
        close = h["Close"]
        px[tk] = close
        d = t.dividends
        div[tk] = d
    px = px.dropna(how="all")
    px = px.ffill().dropna()
    # business-day index
    px = px[~px.index.duplicated()].sort_index()
    # dividends as clean series (ex-date)
    for tk in UNIVERSE:
        d = div[tk]
        if d is None:
            d = pd.Series(dtype=float)
        d = d[~d.index.duplicated()].sort_index()
        div[tk] = d

    # ---- monthly rebalance schedule ----------------------------------------
    # last trading day of each calendar month in [BT_START, BT_END]
    idx = px.index
    month_last = {}
    for ts in idx:
        d = ts.date()
        if BT_START <= d <= BT_END:
            key = (d.year, d.month)
            month_last[key] = ts  # sorted index -> last wins
    months = sorted(month_last.keys())

    def ttm_yield(tk, asof):
        """Trailing 12m distribution yield as of date asof."""
        d = div[tk]
        if d.empty:
            return 0.0
        lo = asof - dt.timedelta(days=365)
        mask = (d.index.date >= lo) & (d.index.date <= asof)
        s = float(d[mask].sum()) if mask.any() else 0.0
        try:
            p = float(px.loc[:pd.Timestamp(asof), tk].iloc[-1])
        except Exception:
            return 0.0
        return s / p if p > 0 else 0.0

    trades = []
    for i in range(len(months) - 1):
        E_ts = month_last[months[i]]
        X_ts = month_last[months[i + 1]]
        E_date = E_ts.date()
        # carry signal as of entry date (uses only info available at E)
        carries = {tk: ttm_yield(tk, E_date) for tk in UNIVERSE}
        best = max(carries, key=carries.get)
        entry_px = float(px.loc[E_ts, best])
        exit_px = float(px.loc[X_ts, best])
        gross = exit_px / entry_px - 1.0
        net = gross - COST_RT
        trades.append({
            "entry_date": E_date.isoformat(),
            "exit_date": X_ts.date().isoformat(),
            "entry_ts": E_ts.isoformat(),
            "exit_ts": X_ts.isoformat(),
            "entry_price": round(entry_px, 6),
            "exit_price": round(exit_px, 6),
            "gross_return": gross,
            "net_return": net,
            "position": best,
            "carry_signal": round(carries[best], 6),
            "carry_rank": {tk: round(v, 6) for tk, v in carries.items()},
            "cost": COST_RT,
            "tier": "BACKTEST",
        })

    # ---- stats ---------------------------------------------------------------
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
    peak = np.maximum.accumulate(eq)
    dd = eq / peak - 1.0
    maxdd = float(dd.min()) * 100.0
    mean_pct = mean * 100.0
    cross = np.cumprod(1.0 + nets) - 1.0
    total_ret = float(cross[-1]) if n else 0.0

    stats = {
        "n": n,
        "mean_pct": round(mean_pct, 4),
        "mean_net_pct": round(mean, 5),
        "t": round(t_stat, 2) if t_stat is not None else None,
        "PF": round(pf, 2) if pf is not None else None,
        "Sharpe": round(sharpe, 3) if sharpe is not None else None,
        "maxDD_pct": round(maxdd, 2),
        "total_return": round(total_ret, 4),
        "data_kind": "BACKTEST-DAILY",
    }

    ledger = {
        "strategy": "fx01_carry_long_high_yield",
        "id": "FX-01",
        "agent": "hermes-desktop",
        "protocol": "strategy-record/v1",
        "data_kind": "BACKTEST-DAILY",
        "asset_class": "FOREX",
        "universe": UNIVERSE,
        "brazil_proxy": BRAZIL_PROXY,
        "carry_proxy": "trailing 12m distribution yield (currency ETF distributions = interest-rate differential vs USD)",
        "period": {"start": f"{months[0][0]}-{months[0][1]:02d}-01",
                   "end": f"{months[-1][0]}-{months[-1][1]:02d}-31"},
        "rule": "Each month-end, go long the highest trailing-12m-distribution-yield currency ETF (FXA/FXB/FXC/FXF/EWZ); hold to next month-end. Long-only.",
        "cost_bps_per_side": 0.05,
        "cost_round_trip": COST_RT,
        "initial_capital": 1.0,
        "final_capital": round(1.0 + total_ret, 6),
        "total_return": round(total_ret, 6),
        "num_trades": n,
        "stats": stats,
        "trades": trades,
        "conventions": {
            "signal": "long highest TTM distribution-yield ETF at month-end close",
            "hold_period": "one month (last trading day to last trading day)",
            "cost": "0.05 bps per side (0.10 bps round trip), long-only",
            "brazil_note": "BZF delisted/404 on Yahoo; EWZ used as the Brazil real proxy",
            "data_source": "yfinance daily close + dividends (2018-06..2026-12)",
        },
    }

    out = os.path.join(ROOT, "reports", "fx01_carry_ledger.json")
    with open(out, "w") as f:
        json.dump(ledger, f, indent=2, default=str)
    print(json.dumps(stats, indent=2))
    print("ledger ->", out)
    print("first trades:")
    for t in trades[:5]:
        print(" ", t["entry_date"], t["exit_date"], t["position"], round(t["net_return"] * 100, 3))
    print("last trades:")
    for t in trades[-3:]:
        print(" ", t["entry_date"], t["exit_date"], t["position"], round(t["net_return"] * 100, 3))


if __name__ == "__main__":
    main()
