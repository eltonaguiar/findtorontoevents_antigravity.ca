"""The backfill must retry a lost MySQL connection and nothing else.

Run #2372 (2026-12-08) went red on a single
``pymysql.err.OperationalError (2013, 'Lost connection to MySQL server during
query (timed out)')``. The job runs every two hours, so one transient cost the
whole cycle. It only INSERT IGNOREs missing rows, so re-running the session is
safe - but only for a connection loss: retrying an auth failure or a bad column
turns a clear error into a slow one.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

pymysql = pytest.importorskip("pymysql", reason="driver not installed in this job")

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from audit_trail import backfill_missing_sources as bf  # noqa: E402


def _op(code):
    return pymysql.err.OperationalError(code, "boom")


def test_a_lost_connection_is_retried_then_succeeds():
    calls, sleeps = [], []
    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise _op(2013)
        return "done"
    assert bf._with_transient_retry(flaky, attempts=3, sleeper=sleeps.append) == "done"
    assert len(calls) == 3
    assert sleeps == [5, 10], "backoff must grow, not hammer"


def test_server_gone_away_is_also_transient():
    assert bf._is_transient_db_error(_op(2006))
    assert bf._is_transient_db_error(_op(2013))


def test_a_non_transient_db_error_is_not_retried():
    calls, sleeps = [], []
    def fatal():
        calls.append(1)
        raise _op(1045)                      # access denied - retrying cannot help
    with pytest.raises(pymysql.err.OperationalError):
        bf._with_transient_retry(fatal, attempts=3, sleeper=sleeps.append)
    assert len(calls) == 1 and sleeps == []


def test_a_non_database_error_is_not_retried():
    calls = []
    def other():
        calls.append(1)
        raise ValueError("not a connection problem")
    with pytest.raises(ValueError):
        bf._with_transient_retry(other, attempts=3, sleeper=lambda s: None)
    assert len(calls) == 1


def test_retries_are_bounded():
    calls, sleeps = [], []
    def always():
        calls.append(1)
        raise _op(2013)
    with pytest.raises(pymysql.err.OperationalError):
        bf._with_transient_retry(always, attempts=3, sleeper=sleeps.append)
    assert len(calls) == 3 and len(sleeps) == 2
