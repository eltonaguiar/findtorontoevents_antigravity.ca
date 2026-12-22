"""A lost MySQL connection retries only the source that failed, not all five.

Before: one session ran all five sources, so a transient loss on the last one
re-ran the first four too, and a slow query could red the whole run.
"""
import pymysql

from audit_trail import backfill_missing_sources as b


class FakeCursor:
    def execute(self, *a, **k):
        return 0

    def fetchall(self):
        return [("src", 1)]


class FakeConn:
    def cursor(self):
        return FakeCursor()

    def close(self):
        pass


def test_transient_loss_retries_only_the_failed_source(monkeypatch):
    ran, connects = [], {"n": 0}

    def fake_connect(**creds):
        connects["n"] += 1
        return FakeConn()

    lost = {"done": False}

    def make(tag):
        def fn(cur):
            ran.append(tag)
            if tag == "two" and not lost["done"]:  # the second source loses the server once
                lost["done"] = True
                raise pymysql.err.OperationalError(2013, "Lost connection to MySQL server during query (timed out)")
            return 1
        return fn

    monkeypatch.setattr(b.pymysql, "connect", fake_connect)
    sleeps = []
    monkeypatch.setattr(b.time, "sleep", lambda s: sleeps.append(s))
    creds = {"host": "x", "user": "u", "password": "p", "database": "d"}

    total = 0
    for name, fn in [("one", make("one")), ("two", make("two"))]:
        total += b._with_transient_retry(lambda: b._run_source(creds, name, fn), attempts=3)

    assert ran == ["one", "two", "two"], "the retry must re-run only the source that lost its connection"
    assert sleeps == [5], "one backoff before the successful retry"
    assert total == 2


def test_non_transient_error_is_not_retried(monkeypatch):
    slept = []

    def fake_connect(**creds):
        raise pymysql.err.OperationalError(1045, "Access denied")

    monkeypatch.setattr(b.pymysql, "connect", fake_connect)
    monkeypatch.setattr(b.time, "sleep", lambda s: slept.append(s))
    try:
        b._with_transient_retry(lambda: b._run_source({}, "x", lambda cur: 0), attempts=3)
    except pymysql.err.OperationalError:
        pass
    else:
        raise AssertionError("a non-transient error must be raised")
    assert slept == [], "no retry sleep for an auth error"
