#!/usr/bin/env python3
"""Exact generator for hub row HEN-ETF_MOM_126_21_42.

Rule as published on the row: rank the 10 sector SPDR ETFs by trailing 126-day
momentum, skipping the most recent 21 days; hold the top 3 for 42 days, then
rebalance every 21 bars; 10 bps round trip.

Reuses the momentum/rebalance engine in tools/etf_momentum_sweep.py
(`topn_momentum`) but pins the row's own universe and parameter set, which the
sweep's default ETF_UNIVERSE (SPY,QQQ,GLD,TLT,IWM) does not cover.

  python3 tools/hermes_etf_mom_126_21_42.py
PAPER ONLY.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import etf_momentum_sweep as sweep  # noqa: E402
import registry_measure as rm       # noqa: E402

SECTOR_SPDR = ["XLY", "XLP", "XLE", "XLF", "XLV", "XLI", "XLB", "XLK", "XLU", "XLRE"]
LOOKBACK, SKIP, TOPN, HOLD, REBAL = 126, 21, 3, 42, 21
OUT = os.path.join(ROOT, "research", "theory_lab", "hermes_etf_mom_126_21_42_ledger.json")


def load_calendar(sym="SPY"):
    """SPY OHLC from yfinance. The hub_scan SPY_1d.csv is date,close only (anchor
    benchmark cache) and cannot serve as an OHLC trading calendar."""
    import yfinance as yf
    cache = os.path.join(ROOT, "data", "cache", "hub_var")
    os.makedirs(cache, exist_ok=True)
    fp = os.path.join(cache, sym + "_ohlc.csv")
    if os.path.exists(fp) and os.path.getsize(fp) > 2000:
        d = rm.pd.read_csv(fp, index_col=0, parse_dates=True)
    else:
        d = yf.download(sym, start="2010-01-01", auto_adjust=False, progress=False)
        if getattr(d.columns, "nlevels", 1) > 1:
            d.columns = [c[0] for c in d.columns]
        d = d[["Open", "High", "Low", "Close"]].dropna()
        d.to_csv(fp)
    d.index = rm.pd.to_datetime(d.index)
    if getattr(d.index, "tz", None) is not None:
        d.index = d.index.tz_localize(None)
    d.columns = [c.lower() for c in d.columns]
    return d.sort_index()


def topn_momentum_spdr(syms, lookback, skip, topn, hold_days, rebalance_hold, calendar="SPY"):
    """topn_momentum from tools/etf_momentum_sweep.py, but SPY is used ONLY as the
    trading calendar - the row ranks the 10 sector SPDRs, not SPY itself."""
    frames = {s: rm.frame(s) for s in syms}
    frames = {s: d for s, d in frames.items() if d is not None and len(d) > 250}
    cal = load_calendar(calendar)
    r = {s: frames[s]["close"].pct_change(lookback).shift(skip) for s in syms if s in frames}
    R = rm.pd.DataFrame(r).dropna()
    out = []
    for i in range(0, len(cal) - hold_days - 2, rebalance_hold):
        pos = R.index.searchsorted(cal.index[i]) - 1
        if pos < 0:
            continue
        top = R.iloc[pos].nlargest(topn).index
        for s in top:
            df = frames[s]
            p = df.index.searchsorted(cal.index[i])
            if p >= len(df) - hold_days - 1:
                continue
            out.append(rm.mk(s, "LONG", p, df["open"].iloc[p], p + hold_days,
                             df["open"].iloc[p + hold_days], "REBALANCE", df, sweep.COST))
    return out


def main():
    trades = topn_momentum_spdr(SECTOR_SPDR, LOOKBACK, SKIP, TOPN, HOLD, REBAL)
    st = rm.stats(trades)
    print(json.dumps(st, indent=1))
    payload = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
               "engine": "tools/hermes_etf_mom_126_21_42.py",
               "rule": {"universe": SECTOR_SPDR, "lookback": LOOKBACK, "skip": SKIP,
                        "topn": TOPN, "hold": HOLD, "rebalance_every": REBAL,
                        "cost_bps_rt": sweep.COST,
                        "prices": "open of the rebalance bar, exit at open after hold bars"},
               "stats": st, "trades": trades}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1)
    print("wrote", OUT, len(trades), "trades")


if __name__ == "__main__":
    main()
