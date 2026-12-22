"""A slow inventory query must not red a backfill that already inserted its rows.

Run 50955805581 (2026-12-22T02:38Z) inserted all 28 rows - Claude Gainer ML 2,
Super Signals 18, Regime Terminal 8, Genome DNA 0, Predictions Engine 0 - and
then failed the whole run at 02:40:18 with

    pymysql.err.OperationalError: (2013, 'Lost connection to MySQL server
    during query (timed out)')

65s after the step started, i.e. the 60s read_timeout firing on the final
`SELECT source_system, COUNT(*) ... GROUP BY source_system` scan. Because the
connection is autocommit=True the 28 rows were already durable, so the red
build reported a completed backfill as a failure and hid the result.

These tests pin the report's independence from the backfill:
  - a hung/failed inventory query returns normally and says so
  - a connection failure in the report returns normally and says so
  - a healthy inventory still prints the per-system rows and TOTAL
"""

import sys
import types
from pathlib import Path

import pytest


def _load(monkeypatch, connect):
    """Import the module with a stub pymysql, so no driver or network is needed."""
    stub = types.ModuleType("pymysql")
    stub.connect = connect

    class _Err(Exception):
        pass

    stub.err = types.SimpleNamespace(OperationalError=_Err)
    monkeypatch.setitem(sys.modules, "pymysql", stub)

    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    mod_name = "audit_trail.backfill_missing_sources"
    sys.modules.pop(mod_name, None)
    import importlib

    return importlib.import_module(mod_name)


class _Cursor:
    def __init__(self, rows=None, exc=None):
        self.rows = rows or []
        self.exc = exc
        self.executed = []

    def execute(self, sql):
        self.executed.append(sql)
        if self.exc:
            raise self.exc
        return 1

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, cursor):
        self._cursor = cursor
        self.closed = False

    def cursor(self):
        return self._cursor

    def close(self):
        self.closed = True


def test_inventory_timeout_does_not_raise(monkeypatch, capsys):
    """The exact 50955805581 shape: timeout on the group-by, rows already committed."""
    cur = _Cursor(exc=TimeoutError("timed out"))
    mod = _load(monkeypatch, lambda **kw: _Conn(cur))

    mod._print_inventory({"host": "h"}, 28)  # must not raise

    out = capsys.readouterr().out
    assert "COMPLETE INVENTORY (28 new rows)" in out
    assert "did not finish" in out
    assert "only this summary is missing" in out


def test_inventory_connect_failure_does_not_raise(monkeypatch, capsys):
    """A report that cannot even connect must not fail the run either."""
    def boom(**kw):
        raise OSError("connection refused")

    mod = _load(monkeypatch, boom)
    mod._print_inventory({"host": "h"}, 0)

    out = capsys.readouterr().out
    assert "COMPLETE INVENTORY (0 new rows)" in out
    assert "could not connect" in out


def test_healthy_inventory_still_reports_rows(monkeypatch, capsys):
    """The happy path must be unchanged: per-system rows plus a TOTAL."""
    cur = _Cursor(rows=[("Super Signals", 18), ("Regime Terminal", 8)])
    conn = _Conn(cur)
    mod = _load(monkeypatch, lambda **kw: conn)

    mod._print_inventory({"host": "h"}, 26)

    out = capsys.readouterr().out
    assert "Super Signals" in out and "18" in out
    assert "TOTAL" in out and "26" in out
    assert conn.closed, "the report must still close its connection"


def test_inventory_failure_is_not_silent(monkeypatch, capsys):
    """Swallowing must be loud: a reader has to see that the summary is missing."""
    cur = _Cursor(exc=TimeoutError("timed out"))
    mod = _load(monkeypatch, lambda **kw: _Conn(cur))
    mod._print_inventory({"host": "h"}, 1)
    out = capsys.readouterr().out
    assert "Timed out" in out or "TimeoutError" in out
