"""Regression tests for the auto-shutdown monitor drawdown gate (2026-12-24).

The gate used to divide the current give-back by the *peak cumulative profit*.
That denominator goes to zero for any source whose best-ever cumulative PnL is
small, so the ratio was unbounded: run 51543867993 printed
"drawdown=50338% of cumulative profits" and 23 of 28 HARD_STOP values exceeded
100%. A metric with no upper bound cannot rank risk and makes a 20% threshold
meaningless. It also under-reported: alpha_engine scored 0.00 while its
compounded equity had fallen 81% from its peak.

These tests pin the replacement: peak-to-trough drawdown on the compounded
equity curve, bounded to [0, 1].
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools.auto_shutdown_monitor import (  # noqa: E402
    MIN_TRADES_FOR_HARD_STOP,
    max_drawdown_pct_of_equity,
    max_drawdown_pct_of_profits,
)


def _legacy_ratio(returns: list[float]) -> float:
    """The pre-2026-12-24 formula, kept here only to document the unboundedness."""
    cum = peak = worst = 0.0
    for r in returns:
        cum += r
        if cum > peak:
            peak = cum
        if peak > 0:
            dd = (cum - peak) / peak
            if dd < worst:
                worst = dd
    return abs(worst)


def test_drawdown_is_bounded_to_one_for_catastrophic_source():
    """The old ratio blew past 100% here; the new one cannot exceed 1."""
    # A tiny early gain (0.07%) followed by a long stream of losses: the old
    # peak-profits denominator is ~0, so the ratio explodes.
    returns = [0.0007] + [-0.009] * 100
    mdd = max_drawdown_pct_of_equity(returns)
    assert 0.0 <= mdd <= 1.0
    # equity 1.0007 * 0.991**100 = 0.405 -> 59.5% below the peak
    assert mdd == pytest.approx(0.5951, abs=1e-3)
    # Same series under the old formula: unbounded, and useless as a threshold.
    assert _legacy_ratio(returns) > 1000.0


def test_drawdown_detects_losses_the_cumulative_sum_hides():
    """alpha_engine: flat-then-collapse. Old metric said 0.00, equity MDD is large."""
    returns = [0.005] * 40 + [0.005] * 20 + [-0.15, -0.15, -0.15, -0.15, -0.15]
    mdd = max_drawdown_pct_of_equity(returns)
    # 5 consecutive -15% trades from peak is a large, real drawdown.
    assert mdd > 0.20
    assert mdd <= 1.0


def test_drawdown_is_zero_for_monotonically_rising_equity():
    returns = [0.01] * 50
    assert max_drawdown_pct_of_equity(returns) == pytest.approx(0.0, abs=1e-12)


def test_drawdown_matches_hand_computed_peak_to_trough():
    # equity: 1.0 -> 1.1 -> 0.99 -> 1.089 ; trough 0.99 vs peak 1.1 = 10%
    returns = [0.10, -0.10, 0.10]
    assert max_drawdown_pct_of_equity(returns) == pytest.approx(0.10, abs=1e-9)


def test_total_loss_trade_saturates_at_one():
    assert max_drawdown_pct_of_equity([0.05, -1.0, 0.05]) == 1.0


def test_empty_and_equal_to_old_alias():
    assert max_drawdown_pct_of_equity([]) == 0.0
    sample = [0.02, -0.05, 0.03, -0.11, 0.04]
    assert max_drawdown_pct_of_profits(sample) == max_drawdown_pct_of_equity(sample)


def test_hard_stop_min_sample_guard_is_documented_value():
    assert MIN_TRADES_FOR_HARD_STOP >= 10


def test_check_source_does_not_hard_stop_on_tiny_sample():
    """A 3-trade sample that dips 23% from peak must not fail CI."""
    from tools.auto_shutdown_monitor import check_source

    rows = [{"pnl_pct": 10.0}, {"pnl_pct": -20.0}, {"pnl_pct": -13.0}]

    class FakeCursor:
        def execute(self, *a, **k):
            return None

        def fetchall(self):
            return rows

    res = check_source(FakeCursor(), "tiny_source")
    assert res["n"] == 3
    assert res["status"] != "HARD_STOP"
    assert "max_drawdown_pct" in res
    assert res["max_drawdown_pct"] == res["mdd_pct_of_profits"]
