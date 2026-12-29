"""Regression: the EQ forward tracker's gate slice is cut on EXIT, not entry.

Same defect class as the ETF tracker's 2026-12-29 failure (run 52459012161,
fixed in #2881): slicing the hub-ledger gate on `entry_ts <= forward_start`
drops any trade that entered after forward_start but exited before the hub
window end, so the row fails its own gate on every run.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TRACKER = REPO_ROOT / "tools" / "eq_forward_tracker.py"


@pytest.fixture(scope="module")
def tracker():
    spec = importlib.util.spec_from_file_location("eq_forward_tracker", TRACKER)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _trade(entry: str, exit_: str) -> dict:
    return {"entry_ts": entry, "exit_ts": exit_, "net_pct": 0.5}


def test_gate_slice_is_the_hub_ledger(tracker):
    forward_start = "2026-12-06"
    bt_end = "2026-12-14"
    trades = [
        _trade("2020-01-02", "2020-01-20"),
        _trade("2026-12-02", "2026-12-05"),
        _trade("2026-12-11", bt_end),        # entered after forward, exited by the end
        _trade("2026-12-15", "2027-01-05"),  # forward trade, exits after the end
    ]

    got = tracker.backtest_slice(trades, bt_end)
    assert len(got) == 3
    assert got[-1]["exit_ts"] == bt_end

    # The old entry-based cut drops the third trade: the regression.
    old = [t for t in trades if t["entry_ts"] <= forward_start]
    assert not any(t["exit_ts"] == bt_end for t in old)


def test_slice_is_stable_as_forward_bars_arrive(tracker):
    bt_end = "2026-12-14"
    base = [_trade("2020-01-02", "2020-01-20"), _trade("2026-12-08", bt_end)]
    later = base + [_trade("2026-12-15", "2026-12-20"), _trade("2026-12-22", "2027-01-02")]
    assert tracker.backtest_slice(base, bt_end) == tracker.backtest_slice(later, bt_end)
