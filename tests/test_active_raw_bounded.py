"""picks.active_raw must stay bounded (issue #1896).

The live payload on 2026-12-10 held 4,897 active_raw rows, 3,561 of them expired and the
oldest from 283 days earlier. The pool is meant to be the "Show All Picks" pre-gate view,
not the entire ledger, so terminal rows are now dropped once they leave the window while
non-terminal rows are always kept.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from audit_trail.dashboard_generator import (
    _ACTIVE_RAW_MAX_AGE_DAYS_DEFAULT,
    _active_raw_max_age_days,
    _bound_active_raw,
)

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def _pick(status: str, days_ago, **extra):
    row = {"id": f"{status}-{days_ago}", "status": status, "symbol": "BTCUSDT"}
    if days_ago is not None:
        row["timestamp"] = (NOW - timedelta(days=days_ago)).isoformat()
    row.update(extra)
    return row


def test_expired_row_outside_window_is_dropped():
    kept = _bound_active_raw([_pick("expired", 283)], now=NOW)
    assert kept == []


def test_recently_expired_row_is_kept_for_diagnostics():
    kept = _bound_active_raw([_pick("expired", 3)], now=NOW)
    assert len(kept) == 1


def test_open_row_is_kept_regardless_of_age():
    kept = _bound_active_raw([_pick("open", 400)], now=NOW)
    assert len(kept) == 1


def test_undated_terminal_row_is_kept_rather_than_silently_hidden():
    kept = _bound_active_raw([_pick("expired", None)], now=NOW)
    assert len(kept) == 1


def test_non_dict_rows_and_empty_input_are_preserved():
    assert _bound_active_raw([], now=NOW) == []
    assert _bound_active_raw(["junk"], now=NOW) == ["junk"]


@pytest.mark.parametrize("status", ["TP_HIT", "sl_hit", "Closed", "won", "LOST"])
def test_all_terminal_statuses_are_windowed_case_insensitively(status):
    assert _bound_active_raw([_pick(status, 200)], now=NOW) == []
    assert len(_bound_active_raw([_pick(status, 1)], now=NOW)) == 1


def test_window_override_and_env_fallback(monkeypatch):
    rows = [_pick("expired", 20)]
    assert _bound_active_raw(rows, max_age_days=7, now=NOW) == []
    assert _bound_active_raw(rows, max_age_days=30, now=NOW) == rows

    monkeypatch.setenv("ACTIVE_RAW_MAX_AGE_DAYS", "7")
    assert _active_raw_max_age_days() == 7
    monkeypatch.setenv("ACTIVE_RAW_MAX_AGE_DAYS", "not-a-number")
    assert _active_raw_max_age_days() == float(_ACTIVE_RAW_MAX_AGE_DAYS_DEFAULT)
    monkeypatch.delenv("ACTIVE_RAW_MAX_AGE_DAYS")
    assert _active_raw_max_age_days() == float(_ACTIVE_RAW_MAX_AGE_DAYS_DEFAULT)


def test_default_window_is_thirty_days(monkeypatch):
    monkeypatch.delenv("ACTIVE_RAW_MAX_AGE_DAYS", raising=False)
    assert _ACTIVE_RAW_MAX_AGE_DAYS_DEFAULT == 30
    assert _active_raw_max_age_days() == 30.0
