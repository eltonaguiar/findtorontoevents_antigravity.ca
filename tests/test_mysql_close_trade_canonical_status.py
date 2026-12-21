"""Regression tests: mysql_close_trade must emit canonical trading_picks.status.

The 2026-12-21 DB Freshness Guardian run (CI 50767989040) failed with
status_standardization RED: trading_picks had 2 rows with status='WON' and
exit_reason='TP_HIT_RESOLVED'. The primary close path,
audit_trail/mysql_client.py::mysql_close_trade, mapped TP exits to legacy
"WON", so every outcome_resolver pass through it re-seeded the RED even
though the fallback raw-UPDATE path already used
outcome_resolver.canonical_status_for_pick().
"""
from __future__ import annotations

import pytest

import audit_trail.mysql_client as mysql_client
from alpha_engine.outcome_resolver import CANONICAL_PICK_STATUSES
from alpha_engine.outcome_resolver import canonical_status_for_pick


def _status_written_by_close_trade(**kwargs):
    captured = {}

    def fake_execute(sql, params=None):
        captured["sql"] = sql
        captured["params"] = params
        return 1

    original = mysql_client._execute_with_retry
    mysql_client._execute_with_retry = fake_execute
    try:
        affected = mysql_client.mysql_close_trade(**kwargs)
    finally:
        mysql_client._execute_with_retry = original
    assert affected == 1
    return captured["params"][0]


CASES = [
    # (exit_reason, pnl_pct, expected_status)
    ("TP", 1.0, "TP_HIT"),
    ("TP_HIT", 0.31, "TP_HIT"),
    ("TP_HIT_RESOLVED", 0.31, "TP_HIT"),
    ("TP_HIT_RESOLVED", -0.31, "LOST"),
    ("SL", -0.5, "SL_HIT"),
    ("SL_HIT", -0.31, "SL_HIT"),
    ("SL_HIT_RESOLVED", -0.31, "SL_HIT"),
    ("SL_HIT", 0.5, "TIME_EXIT"),
    ("TIME_EXIT", 0.2, "EXPIRED"),
    ("MAX_HOLD", -0.2, "EXPIRED"),
    ("EXPIRED", 0.0, "EXPIRED"),
    ("", 0.5, "TIME_EXIT"),
    ("", -0.5, "LOST"),
    ("", 0.0, "EXPIRED"),
]


@pytest.mark.parametrize("exit_reason,pnl_pct,expected", CASES)
def test_mysql_close_trade_emits_canonical_status(exit_reason, pnl_pct, expected):
    got = _status_written_by_close_trade(
        symbol="AVAXUSDT",
        direction="SHORT",
        exit_price=5.811,
        exit_reason=exit_reason,
        pnl_pct=pnl_pct,
    )
    assert got == expected
    assert got in CANONICAL_PICK_STATUSES
    assert got != "WON"


@pytest.mark.parametrize("exit_reason,pnl_pct,expected", CASES)
def test_mysql_close_trade_matches_outcome_resolver_mapping(
    exit_reason, pnl_pct, expected
):
    """The primary close path and the fallback UPDATE path must agree."""
    got = _status_written_by_close_trade(
        symbol="AVAXUSDT",
        direction="SHORT",
        exit_price=5.811,
        exit_reason=exit_reason,
        pnl_pct=pnl_pct,
    )
    fallback = canonical_status_for_pick(
        {"id": "test", "exit_reason": exit_reason, "pnl_pct": pnl_pct}
    )
    assert got == fallback


def test_tp_hit_resolved_row_from_ci_50767989040_maps_to_tp_hit():
    """Exact shape of the 2 rows found in production on 2026-12-21."""
    got = _status_written_by_close_trade(
        symbol="STXUSDT",
        direction="SHORT",
        exit_price=0.188,
        exit_reason="TP_HIT_RESOLVED",
        pnl_pct=0.0529,
    )
    assert got == "TP_HIT"
