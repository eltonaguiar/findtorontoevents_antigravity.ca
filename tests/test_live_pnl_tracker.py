"""Regression tests for the live PnL split guard.

The 2026-12-04 split corruption shipped MTUM at -77.68% and QUAL at -75.81%.
A blanket 50% quarantine would have hidden PANW +75.48%, a real five-month
move, so the guard checks split history before quarantining a large non-crypto
move. Crypto and memecoin are exempt.

Also covers the 2026-12-11 lock-wait fix: the run used to hold one transaction
open across ~188 network quote fetches and commit once, so a concurrent caller
died with MySQL (1205, 'Lock wait timeout exceeded') — Model Picks Emission
run 48691022676. Updates are now applied in short batches after pricing.
"""

from datetime import datetime, timezone

import pymysql
import pytest

from tools.live_pnl_tracker import (
    UPDATE_BATCH_SIZE,
    _apply_split_adjustment,
    _apply_updates,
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


class _FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=None):
        self.conn.statements.append((sql, params))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeConn:
    """Records commits; optionally fails the first N commits or executions."""

    def __init__(self, commit_errors=None, execute_error=None):
        self.statements = []
        self.commits = 0
        self.rollbacks = 0
        self._commit_errors = list(commit_errors or [])
        self._execute_error = execute_error

    def cursor(self):
        return _FakeCursor(self)

    def commit(self):
        self.commits += 1
        if self._commit_errors:
            err = self._commit_errors.pop(0)
            if err is not None:
                raise err

    def rollback(self):
        self.rollbacks += 1


def test_apply_updates_commits_in_batches_not_one_long_transaction():
    rows = [(1.0, 0.5, i) for i in range(UPDATE_BATCH_SIZE * 2 + 1)]
    conn = _FakeConn()

    written = _apply_updates(conn, rows)

    assert written == len(rows)
    # One UPDATE per row, but only ceil(n / batch) commits, so no transaction
    # spans the whole run.
    assert len(conn.statements) == len(rows)
    assert conn.commits == 3


def test_apply_updates_retries_a_lock_wait_timeout(monkeypatch):
    import tools.live_pnl_tracker as lpt

    monkeypatch.setattr(lpt.time, "sleep", lambda _s: None)
    lock_err = pymysql.err.OperationalError(
        1205, "Lock wait timeout exceeded; try restarting transaction")
    conn = _FakeConn(commit_errors=[lock_err])

    written = _apply_updates(conn, [(1.0, 0.5, 7)])

    assert written == 1
    assert conn.rollbacks == 1
    assert conn.commits == 2  # failed attempt + successful retry


def test_apply_updates_does_not_swallow_other_operational_errors(monkeypatch):
    import tools.live_pnl_tracker as lpt

    monkeypatch.setattr(lpt.time, "sleep", lambda _s: None)
    conn = _FakeConn(commit_errors=[
        pymysql.err.OperationalError(2003, "Can't connect to MySQL server")])

    with pytest.raises(pymysql.err.OperationalError):
        _apply_updates(conn, [(1.0, 0.5, 7)])


def test_apply_updates_with_nothing_priced_never_opens_a_transaction():
    conn = _FakeConn()

    assert _apply_updates(conn, []) == 0
    assert conn.commits == 0
