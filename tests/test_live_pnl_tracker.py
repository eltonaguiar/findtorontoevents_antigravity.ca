"""Regression tests for the live PnL split guard.

The 2026-12-04 split corruption shipped MTUM at -77.68% and QUAL at -75.81%.
A blanket 50% quarantine would have hidden PANW +75.48%, a real five-month
move, so the guard checks split history before quarantining a large non-crypto
move. Crypto and memecoin are exempt.
"""

from datetime import datetime, timezone

from tools.live_pnl_tracker import _should_quarantine, _split_factor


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
