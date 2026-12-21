"""mysql_close_trade must write canonical trading_picks.status values.

The DB Freshness Guardian's status_standardization check fails on any
trading_picks.status outside CANONICAL_STATUSES (tools/db_freshness_check.py).
mysql_close_trade is the preferred close path of the hourly outcome resolver,
so a legacy label emitted here re-seeds non-canonical rows faster than the
hourly standardize_statuses.py sweep can rewrite them.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from audit_trail import mysql_client
from audit_trail.mysql_client import canonical_close_status, mysql_close_trade
from tools.db_freshness_check import CANONICAL_STATUSES

REASONS = ["TP", "TP_HIT", "TP_HIT_RESOLVED", "TP1_HIT", "TP2_HIT",
           "SL", "SL_HIT", "SL_HIT_RESOLVED", "STOP_LOSS", "ATR_TRAIL",
           "TRAIL", "TRAIL_SL", "TIME_EXIT", "MAX_HOLD", "EXPIRED",
           "FORCE_CLOSED_TOXIC", "PRICE_RESOLVED", ""]


@pytest.mark.parametrize("reason", REASONS)
@pytest.mark.parametrize("pnl", [12.5, 0.0, -3.25, None])
def test_every_close_status_is_canonical(reason, pnl):
    assert canonical_close_status(reason, pnl) in CANONICAL_STATUSES


def test_tp_reason_positive_pnl_is_tp_hit():
    assert canonical_close_status("TP_HIT_RESOLVED", 4.2) == "TP_HIT"


def test_sl_reason_negative_pnl_is_sl_hit():
    assert canonical_close_status("SL", -1.5) == "SL_HIT"


def test_unknown_reason_positive_pnl_is_time_exit_not_tp_hit():
    # A profitable close with no TP reason is not a confirmed TP hit.
    assert canonical_close_status("PRICE_RESOLVED", 2.0) == "TIME_EXIT"


def test_unknown_reason_negative_pnl_is_lost():
    assert canonical_close_status("PRICE_RESOLVED", -2.0) == "LOST"


def test_unknown_reason_zero_or_null_pnl_is_expired():
    assert canonical_close_status("", 0) == "EXPIRED"
    assert canonical_close_status("", None) == "EXPIRED"


def test_time_exit_reason_is_expired():
    assert canonical_close_status("MAX_HOLD", 5.0) == "EXPIRED"


def test_tp_reason_with_negative_pnl_trusts_pnl_sign_and_reports():
    seen = []
    status = canonical_close_status("TP_HIT", -1.0, on_contradiction=lambda r, p: seen.append((r, p)))
    assert status == "LOST"
    assert seen == [("TP_HIT", -1.0)]


def test_sl_reason_with_positive_pnl_trusts_pnl_sign_and_reports():
    seen = []
    status = canonical_close_status("SL_HIT", 1.0, on_contradiction=lambda r, p: seen.append((r, p)))
    assert status == "TIME_EXIT"
    assert seen == [("SL_HIT", 1.0)]


@pytest.mark.parametrize(
    "reason, pnl",
    [("TP_HIT_RESOLVED", 3.0), ("SL_HIT_RESOLVED", -0.8), ("PRICE_RESOLVED", 1.1)],
)
def test_mysql_close_trade_persists_canonical_status(monkeypatch, reason, pnl):
    captured = {}

    def fake_execute(sql, params=(), retries=None):
        captured["sql"] = sql
        captured["params"] = params
        return 1

    monkeypatch.setattr(mysql_client, "_execute_with_retry", fake_execute)
    affected = mysql_close_trade(
        symbol="BTCUSDT", direction="LONG", exit_price=100.0,
        exit_reason=reason, pnl_pct=pnl, closed_at="2026-12-21T10:00:00Z",
    )
    assert affected == 1
    assert "UPDATE trading_picks" in captured["sql"]
    assert captured["params"][0] in CANONICAL_STATUSES
    assert captured["params"][0] != "WON"
