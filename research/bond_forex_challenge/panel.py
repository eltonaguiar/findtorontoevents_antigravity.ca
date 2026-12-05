#!/usr/bin/env python3
"""panel.py — stdlib-only loader for data/cache/hub_scan/*_1d.csv.

Same daily OHLC panel the hub scans. Loaded read-only. Two header dialects
exist in the wild on this panel ("Date,Adj Close,close,high,low,open,volume"
and "date,adj_close,close,high,low,open,volume"), and a third with no adjusted
column at all (the *_X_1d.csv variants); normalise all three.

Adjusted close is the return series (it carries dividends and splits). The
open is not published adjusted, so the adjusted open is reconstructed as
    oadj = open * (adj_close / close)
which is what any honest open-to-close backtest on a dividend-paying ETF has
to do; using raw open against adjusted close invents the dividend on entry day.
"""
from __future__ import annotations

import csv
import datetime as _dt
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCAN = os.path.join(ROOT, "data", "cache", "hub_scan")

_COLS = {
    "date": "date", "Date": "date",
    "adj close": "adj", "Adj Close": "adj", "adj_close": "adj",
    "close": "close", "Close": "close",
    "open": "open", "Open": "open",
    "high": "high", "low": "low", "volume": "volume",
}


class Series:
    __slots__ = ("symbol", "dates", "o", "h", "l", "c", "adj", "ix")

    def __init__(self, symbol, dates, o, h, l, c, adj):
        self.symbol = symbol
        self.dates = dates
        self.o, self.h, self.l, self.c, self.adj = o, h, l, c, adj
        self.ix = {d: i for i, d in enumerate(dates)}

    def __len__(self):
        return len(self.dates)

    def ret_pct(self, i0, i1, side="LONG"):
        """Adjusted return from open at i0 to close at i1, in percent."""
        a, b = self.adj[i0], self.adj[i1]
        if not a or not b:
            return None
        r = (b / a - 1.0) * 100.0
        return r if side == "LONG" else -r

    def first_on_or_after(self, d):
        for i, x in enumerate(self.dates):
            if x >= d:
                return i
        return None


def file_for(symbol):
    """Resolve the panel filename for a symbol.

    The hub refers to futures as CL=F / GC=F, but the cache writes them as
    CL_F_1d.csv (and a few FX files exist in both = and _ spellings), so try
    the literal name first and then the underscore variant.
    """
    primary = os.path.join(SCAN, "%s_1d.csv" % symbol)
    if os.path.exists(primary):
        return primary
    alt = os.path.join(SCAN, "%s_1d.csv" % symbol.replace("=", "_"))
    if os.path.exists(alt):
        return alt
    return primary


def mtime_utc(path):
    return _dt.datetime.fromtimestamp(
        os.path.getmtime(path), _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(symbol):
    path = file_for(symbol)
    with open(path, newline="") as fh:
        rd = csv.reader(fh)
        header = next(rd)
        names = [_COLS.get(h.strip(), _COLS.get(h.strip().lower())) for h in header]
        idx = {}
        for pos, nm in enumerate(names):
            if nm:
                idx[nm] = pos
        need = ("date", "open", "high", "low", "close")
        miss = [k for k in need if k not in idx]
        if miss:
            raise ValueError("%s missing columns %s" % (path, miss))
        has_adj = "adj" in idx
        dates, o, h, l, c, adj = [], [], [], [], [], []
        for row in rd:
            if not row or len(row) <= max(idx.values()):
                continue
            try:
                d = _dt.date.fromisoformat(row[idx["date"]].strip()[:10])
                vo = float(row[idx["open"]])
                vh = float(row[idx["high"]])
                vl = float(row[idx["low"]])
                vc = float(row[idx["close"]])
            except ValueError:
                continue
            if vo <= 0 or vc <= 0:
                continue
            va = float(row[idx["adj"]]) if has_adj else vc
            if va <= 0:
                va = vc
            dates.append(d)
            o.append(vo * (va / vc))      # adjusted open
            h.append(vh)
            l.append(vl)
            c.append(vc)
            adj.append(va)
    return Series(symbol, dates, o, h, l, c, adj)


# Symbol groups actually on the panel (verified 2026-12-04, see report header).
FX_HUB = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X",
          "USDCHF=X", "NZDUSD=X"]                      # the 7 the hub trades
FX_WIDE = FX_HUB + ["EURGBP=X", "EURJPY=X", "GBPJPY=X", "NZDJPY=X", "EURCHF=X",
                    "EURCAD=X", "NZDCAD=X", "CADCHF=X", "EURSEK=X", "EURNOK=X",
                    "USDSEK=X", "USDNOK=X"]
BOND = ["TLT", "IEF", "LQD", "SHY", "HYG"]
ETF = ["SPY", "QQQ", "GLD", "IWM"]
EQUITY_CORE = ["SPY", "QQQ", "IWM", "NVDA", "MSFT", "AAPL"]
VOL = ["VIX", "VIX3M", "VXX"]
BH = ["SPY", "QQQ", "GLD", "BTC-USD", "NVDA", "MSFT"]


class Panel:
    """Lazy cache of Series plus the mtimes needed for evidence lines."""

    def __init__(self):
        self._s = {}
        self.mtimes = {}

    def get(self, symbol):
        if symbol not in self._s:
            s = load(symbol)
            self._s[symbol] = s
            # record the path actually read, so an evidence line never names a
            # file that does not exist (CL=F -> CL_F_1d.csv).
            rel = os.path.relpath(file_for(symbol), ROOT)
            self.mtimes[rel] = mtime_utc(file_for(symbol))
        return self._s[symbol]

    def mtime(self, symbol):
        return mtime_utc(file_for(symbol))

    def common_dates(self, symbols):
        sets = [set(self.get(s).dates) for s in symbols]
        out = sets[0]
        for x in sets[1:]:
            out &= x
        return sorted(out)
