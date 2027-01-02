"""Regression: the ETF forward tracker's gate slice is cut on EXIT, not entry.

Reproduces the 2026-12-29 failure of the "ETF forward tracker
(ET-02/03/04/05/07)" run 52459012161:

    [REGRESSION-FAIL] ET-03: replay n=113 vs hub n=114;
    replay end=2026-12-07 vs hub end=2026-12-28. Refusing forward emit.

ET-03's rule (SPY above its 200d SMA) was still holding on the last bar, so its
last trade was an OPEN_END exit on the hub window's end date. The gate sliced
the replay on `entry_ts <= forward_start`, which drops exactly that trade - it
entered before forward_start and had not exited yet - so the row failed its own
gate on every run until a later bar flipped the trade closed.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TRACKER = REPO_ROOT / "tools" / "etf_forward_tracker.py"


@pytest.fixture(scope="module")
def tracker():
    spec = importlib.util.spec_from_file_location("etf_forward_tracker", TRACKER)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _trade(entry: str, exit_: str) -> dict:
    return {"entry_ts": entry, "exit_ts": exit_, "net_pct": 0.5}


def test_open_at_forward_start_counts_in_the_backtest_ledger(tracker):
    forward_start = "2026-12-06"
    bt_end = "2026-12-28"
    trades = [
        _trade("2020-01-02", "2020-01-20"),
        _trade("2026-11-01", "2026-11-19"),
        _trade("2026-12-02", "2026-12-05"),           # closed just before forward
        _trade("2026-12-11", bt_end),                 # ET-03: entered after forward, exited at the end
        _trade("2026-12-20", "2027-01-05"),           # forward trade, still open at the end
    ]

    got = tracker.backtest_slice(trades, bt_end)
    assert len(got) == 4
    assert got[-1]["exit_ts"] == bt_end

    # The old entry-based cut drops the trade that entered after forward_start
    # but exited before the hub window end: the regression.
    old = [t for t in trades if t["entry_ts"] <= forward_start]
    assert not any(t["exit_ts"] == bt_end for t in old)


def test_slice_is_stable_as_forward_bars_arrive(tracker):
    bt_end = "2026-12-28"
    base = [_trade("2020-01-02", "2020-01-20"), _trade("2026-12-02", bt_end)]
    later = base + [_trade("2026-12-11", "2027-01-05"), _trade("2026-12-20", "2026-12-30")]
    assert tracker.backtest_slice(base, bt_end) == tracker.backtest_slice(later, bt_end)
