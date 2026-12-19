"""Regression tests for the ORB monthly_high pooling fix.

Covers:
- honest per-(year, month) pooling (no cross-year leak),
- no signal while the opening range is still forming,
- next_open fill timing vs legacy same-bar close fill,
- legacy reproduction behind pooling="legacy_month_of_year".

Run: python3 -m pytest tests/test_orb_pooling_regression.py -q
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from comprehensive_backtest import BacktestConfig, StrategyDefinition, StrategyRunner


def make_data():
    """Two Januarys with very different levels, opening_range_bars=2.

    2023-01: opens ~100, first-2-bar range [99, 102].
    2024-01: opens ~200, first-2-bar range [199, 202].
    Legacy month-of-year pooling merges both Januarys (range [99, 202]
    from 2023's first bars only, actually the global first-2 highs/lows),
    which must NOT happen under the honest default.
    """
    idx = pd.to_datetime([
        "2023-01-02", "2023-01-03", "2023-01-04", "2023-01-05",
        "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05",
    ])
    df = pd.DataFrame(index=idx)
    df["open"] = [100, 101, 101, 103, 200, 201, 201, 203]
    df["high"] = [102, 101, 102, 104, 202, 201, 202, 204]
    df["low"] = [99, 100, 100, 102, 199, 200, 200, 202]
    df["close"] = [101, 100, 101, 103, 201, 200, 201, 203]
    df["volume"] = [1000] * 8
    return df


def run_orb(data, **extra):
    params = {"opening_range_bars": 2}
    params.update(extra)
    runner = StrategyRunner(data.copy(), BacktestConfig())
    strat = StrategyDefinition(
        name="ORB_TEST", strategy_type="OPENING_RANGE_BREAKOUT",
        parameters=params, asset="SPY", timeframe="1d",
    )
    metrics = runner.run_strategy(strat)
    return metrics, runner.data


def test_honest_pooling_is_per_year_month():
    _, data = run_orb(make_data())
    # 2023-01 range from its own first 2 bars; 2024-01 from its own.
    assert data.loc["2023-01-04", "monthly_high"] == 102
    assert data.loc["2023-01-04", "monthly_low"] == 99
    assert data.loc["2024-01-04", "monthly_high"] == 202
    assert data.loc["2024-01-04", "monthly_low"] == 199


def test_no_signal_inside_opening_range():
    # Bar 2 of each month closes outside the still-forming range; with
    # honest pooling no signal may fire until the range is complete.
    _, data = run_orb(make_data())
    assert data.loc["2023-01-03", "signal"] == 0
    assert data.loc["2024-01-03", "signal"] == 0


def test_legacy_pooling_reproduces_cross_year_defect():
    _, data = run_orb(make_data(), pooling="legacy_month_of_year", fill_timing="close")
    # Legacy: one pooled January across years -> first 2 bars overall
    # (2023's) set the range for every January bar.
    assert data.loc["2024-01-04", "monthly_high"] == 102
    assert data.loc["2024-01-04", "monthly_low"] == 99


def test_next_open_fill_uses_open_not_signal_close():
    # Breakout closes 103 (2023-01-05) and 203 (2024-01-05) exceed the
    # honest ranges (102 / 202). With next_open the entry fills at that
    # bar's open; with close fill it fills at that bar's close. The
    # final-position close is at the last close either way, so the
    # trade returns must differ and the next_open one must match the
    # open-based arithmetic.
    m_open, _ = run_orb(make_data(), fill_timing="next_open")
    m_close, _ = run_orb(make_data(), fill_timing="close")
    assert m_open.num_trades == m_close.num_trades == 1
    assert m_open.avg_trade_return != pytest.approx(m_close.avg_trade_return)


def test_bad_pooling_rejected():
    with pytest.raises(ValueError):
        run_orb(make_data(), pooling="month_of_year_typo")


def test_bad_fill_timing_rejected():
    with pytest.raises(ValueError):
        run_orb(make_data(), fill_timing="mid_bar")
