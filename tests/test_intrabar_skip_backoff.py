"""Regression tests for the 2026-12-06 intrabar-lane starvation fix.

evidence: audit-dashboard run 47602605427 (2026-12-06T03:55Z) loaded 245
unresolved at_signal_outcomes rows and resolved 0 — 219 NO_OHLCV, 26
BAD_GEOMETRY. The rows were re-selected on every run forever, so the lane
looked healthy while MAX(intrabar_resolved_at) went 11.3h stale.

These tests pin the three behaviours that stop that:
  1. the unresolved query backs off rows whose last attempt failed;
  2. OHLCV lookup falls back to the other table for mislabelled classes;
  3. skips are recorded separately from real resolutions.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.reresolve_intrabar_signal_outcomes import (  # noqa: E402
    SHADOW_COLS, fetch_ohlcv, fetch_picks, valid_geometry,
)


class FakeCursor:
    """Records SQL; returns scripted rows per call."""

    def __init__(self, per_call=None):
        self.per_call = list(per_call or [])
        self.calls = []
        self._rows = []

    def execute(self, sql, args=None):
        self.calls.append((sql, args))
        self._rows = self.per_call.pop(0) if self.per_call else []

    def fetchall(self):
        return self._rows


def test_unresolved_query_backs_off_recently_attempted_rows():
    cur = FakeCursor()
    fetch_picks(cur, 500, 90, only_unresolved=True, retry_hours=6)
    sql = cur.calls[-1][0]
    assert "intrabar_resolved_at IS NULL" in sql
    assert "intrabar_attempted_at" in sql
    assert "INTERVAL 6 HOUR" in sql


def test_retry_hours_is_honoured():
    cur = FakeCursor()
    fetch_picks(cur, 500, 90, only_unresolved=True, retry_hours=18)
    assert "INTERVAL 18 HOUR" in cur.calls[-1][0]


def test_dry_run_query_does_not_filter_on_resolution():
    cur = FakeCursor()
    fetch_picks(cur, 10, 90, only_unresolved=False)
    sql = cur.calls[-1][0]
    assert "intrabar_resolved_at IS NULL" not in sql
    assert "intrabar_attempted_at" not in sql


def test_fetch_ohlcv_falls_back_to_the_other_table():
    # GLD is stored with asset_class='CRYPTO' but its bars live in stock_ohlcv.
    bar = {"timestamp": 1, "high": 2.0, "low": 0.5, "close": 1.0}
    cur = FakeCursor(per_call=[[], [bar]])
    rows = fetch_ohlcv(cur, "GLD", "CRYPTO", 0, 10)
    assert rows == [bar]
    assert "crypto_ohlcv" in cur.calls[0][0]
    assert "stock_ohlcv" in cur.calls[1][0]


def test_fetch_ohlcv_does_not_second_guess_a_populated_primary_table():
    bar = {"timestamp": 1}
    cur = FakeCursor(per_call=[[bar]])
    assert fetch_ohlcv(cur, "BTCUSDT", "CRYPTO", 0, 10) == [bar]
    assert len(cur.calls) == 1  # no wasted second query


def test_fetch_ohlcv_returns_empty_when_neither_table_has_bars():
    cur = FakeCursor(per_call=[[], []])
    assert fetch_ohlcv(cur, "NOPEUSDT", "CRYPTO", 0, 10) == []
    assert len(cur.calls) == 2


def test_skip_columns_exist_and_are_not_the_freshness_column():
    assert "intrabar_attempted_at" in SHADOW_COLS
    assert "intrabar_skip_reason" in SHADOW_COLS
    assert "intrabar_resolved_at" in SHADOW_COLS


def test_skip_stamp_never_writes_the_freshness_column():
    """A skip must not advance MAX(intrabar_resolved_at) — that is the signal
    tools/db_freshness_check.py grades, so writing skips there would fake a green
    lane (the exact self-deception this fix removes)."""
    import inspect
    import re
    from tools import reresolve_intrabar_signal_outcomes as mod

    # Flatten Python's adjacent-literal concatenation ("a " "b") so the SQL is
    # one string, the same text the DB would receive.
    src = re.sub(r'"\s*\n\s*"', "", inspect.getsource(mod))
    assert "UPDATE at_signal_outcomes SET intrabar_attempted_at=NOW()" in src, \
        "skip-stamp UPDATE not found — has the query been renamed?"

    # The skip-stamp statement's SET clause (everything between that anchor and WHERE).
    rest = src.split("UPDATE at_signal_outcomes SET intrabar_attempted_at=NOW(),", 1)[1]
    set_clause, where_clause = rest.split("WHERE", 1)
    assert "intrabar_skip_reason" in set_clause, set_clause
    assert "intrabar_resolved_at" not in set_clause, set_clause
    # ...and it only ever stamps rows that are still unresolved.
    assert "intrabar_resolved_at IS NULL" in where_clause, where_clause

    # Meanwhile the real resolution write DOES set resolved_at — the honest signal.
    assert "intrabar_resolved_at=NOW()" in src


def test_bad_geometry_still_rejected():
    assert valid_geometry(100, 105, 95, "LONG") is True
    assert valid_geometry(100, 105, 101, "LONG") is False  # SL above entry
    assert valid_geometry(100, 95, 105, "SHORT") is True
    assert valid_geometry(0, 105, 95, "LONG") is False
