"""Regression tests for the live PnL split guard.

The 2026-12-04 split corruption shipped MTUM at -77.68% and QUAL at -75.81%.
A blanket 50% quarantine would have hidden PANW +75.48%, a real five-month
move, so the guard checks split history before quarantining a large non-crypto
move. Crypto and memecoin are exempt.
"""

from datetime import datetime, timezone

from tools.live_pnl_tracker import (
    _apply_split_adjustment,
    _should_quarantine,
    _split_factor,
)


def test_etf_split_sized_move_is_quarantined():
    assert _should_quarantine("ETF", -77.68, 4.0) is True
    assert _should_quarantine("ETF", 60.0, None) is True


def test_real_large_move_with_no_split_is_not_quarantined():
    assert _should_quarantine("EQUITY", 75.48, 1.0) is False
    assert _should_quarantine("ETF", 60.0, 1.0) is False


def test_hard_cap_quarantines_implausible_moves_even_without_a_split():
    assert _should_quarantine("BOND", 602.0, 1.0) is True
    assert _should_quarantine("PENNY", -201.0, 1.0) is True


def test_threshold_is_strictly_greater_than_50_percent():
    assert _should_quarantine("ETF", 50.0, None) is False
    assert _should_quarantine("EQUITY", -50.0, None) is False
    assert _should_quarantine("BOND", 49.9, None) is False


def test_crypto_and_memecoin_are_not_quarantined_by_this_guard():
    assert _should_quarantine("CRYPTO", 80.0, None) is False
    assert _should_quarantine("MEMECOIN", 150.0, None) is False


def test_split_factor_sums_only_splits_after_entry():
    entry = datetime(2026, 7, 19, tzinfo=timezone.utc)
    now = datetime(2026, 12, 4, tzinfo=timezone.utc)
    events = [(datetime(2026, 10, 1, tzinfo=timezone.utc), 4.0)]
    assert _split_factor(events, entry, now) == 4.0
    assert _split_factor(events, datetime(2026, 10, 2, tzinfo=timezone.utc), now) == 1.0


def test_multiple_splits_compound_and_naive_timestamps_are_utc():
    entry = datetime(2026, 1, 1, tzinfo=timezone.utc)
    now = datetime(2026, 12, 4, tzinfo=timezone.utc)
    events = [(datetime(2026, 3, 1), 2.0), (datetime(2026, 6, 1), 2.0)]
    assert _split_factor(events, entry, now) == 4.0
    assert _split_factor([], entry, now) == 1.0


def test_forward_split_adjusts_entry_and_tp_sl():
    entry, tp, sl = _apply_split_adjustment(302.09, 513.21, 446.13, 4.0)
    assert round(entry, 4) == 75.5225
    assert round(tp, 4) == 128.3025
    assert round(sl, 4) == 111.5325


def test_reverse_split_adjusts_entry_and_tp_sl():
    entry, tp, sl = _apply_split_adjustment(8.295, 10.0, 7.0, 1 / 7)
    assert round(entry, 4) == 58.065
    assert round(tp, 4) == 70.0
    assert round(sl, 4) == 49.0


def test_adjusted_split_is_trusted_not_quarantined():
    assert _should_quarantine("ETF", -10.72, 4.0, split_adjusted=True) is False
    assert _should_quarantine("ETF", -77.68, 4.0, split_adjusted=False) is True
    assert _should_quarantine("BOND", -0.75, 1 / 7, split_adjusted=True) is False


def test_known_split_without_adjustment_is_quarantined():
    assert _should_quarantine("ETF", -75.81, 4.0) is True
    assert _should_quarantine("BOND", 594.8, 1 / 7) is True

