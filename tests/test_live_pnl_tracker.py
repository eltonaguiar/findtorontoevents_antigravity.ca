"""Regression tests for the live PnL implausible-move quarantine.

The 2026-12-04 split corruption shipped MTUM at -77.68% and QUAL at -75.81%
because only BOND moves >100% were quarantined. A real 4:1 split is not a
75% loss, so every non-crypto class needs the same guard.
"""

from tools.live_pnl_tracker import _should_quarantine


def test_etf_split_sized_move_is_quarantined():
    assert _should_quarantine("ETF", -77.68) is True
    assert _should_quarantine("ETF", 60.0) is True


def test_equity_and_bond_large_moves_are_quarantined():
    assert _should_quarantine("EQUITY", 55.0) is True
    assert _should_quarantine("BOND", 602.0) is True
    assert _should_quarantine("PENNY", -51.0) is True


def test_threshold_is_strictly_greater_than_50_percent():
    assert _should_quarantine("ETF", 50.0) is False
    assert _should_quarantine("EQUITY", -50.0) is False
    assert _should_quarantine("BOND", 49.9) is False


def test_crypto_and_memecoin_are_not_quarantined_by_this_guard():
    assert _should_quarantine("CRYPTO", 80.0) is False
    assert _should_quarantine("MEMECOIN", 150.0) is False


def test_case_and_missing_class_are_handled():
    assert _should_quarantine("etf", -75.0) is True
    assert _should_quarantine("", 51.0) is True
