#!/usr/bin/env python3
"""T1 acceptance leg: a synthetic forward row must yield at least one CLOSED trade.

The old defect was an order bug - a regression gate ran before the forward_start filter,
so the first forward trade could never close. This test exercises the real measure()
path with a stubbed price feed, so a re-introduced filter-order bug fails here instead of
showing up as a page that says "no trades yet" forever.

The row is synthetic and deliberately NOT registered: it proves the measurement path, not
the rule.
"""
import os
import sys

import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hub_prereg_forward as hpf  # noqa: E402

FORWARD_START = "2020-07-01"


def _bars(days=520, period=40):
    idx = pd.bdate_range("2019-01-01", periods=days)
    t = np.arange(days, dtype=float)
    close = 100.0 + 8.0 * np.sin(2.0 * np.pi * t / period) + 0.02 * t
    return pd.DataFrame({"Open": close, "High": close * 1.01, "Low": close * 0.99,
                         "Close": close}, index=idx)


def _row(start=FORWARD_START):
    return {"id": "SYN-1", "family": "z_fade", "asset_class": "FOREX",
            "params": {"lookback": 20, "threshold": 1.0}, "universe": ["SYN"],
            "forward_start": start, "registered_at": "2020-06-30T00:00:00Z",
            "cost_bps_rt": 3.0, "gate": {"min_closed_trades": 1, "min_net_pct": 0, "min_t": 0.0, "min_pf": 0.0}}


def test_synthetic_forward_row_closes_trades(monkeypatch):
    monkeypatch.setattr(hpf, "fetch", lambda sym, start, cache: _bars())
    r = hpf.measure(_row(), cache=None, trials=1)
    assert r["n"] >= 1, "no closed forward trade: the forward_start filter is eating entries"
    assert r["trades"], "closed count without trade rows"
    for x in r["trades"]:
        assert x["exit_ts"] >= FORWARD_START[:10], "trade closed before the forward window"
        assert x["entry_ts"] >= FORWARD_START[:10], "entry before the forward window"


def test_forward_start_filter_is_strict(monkeypatch):
    """A start after every bar leaves open positions at most, never closed trades."""
    monkeypatch.setattr(hpf, "fetch", lambda sym, start, cache: _bars())
    r = hpf.measure(_row(start="2030-01-01"), cache=None, trials=1)
    assert r["n"] == 0


if __name__ == "__main__":
    import types
    class _MP:
        def __init__(self): self._undo = []
        def setattr(self, obj, name, val):
            self._undo.append((obj, name, getattr(obj, name))); setattr(obj, name, val)
        def undo(self):
            for obj, name, val in reversed(self._undo): setattr(obj, name, val)
    mp = _MP()
    try:
        test_synthetic_forward_row_closes_trades(mp)
        mp.undo(); mp = _MP()
        test_forward_start_filter_is_strict(mp)
        mp.undo()
        print("OK: synthetic forward row closes trades; strict filter holds")
    except AssertionError as e:
        mp.undo(); raise
