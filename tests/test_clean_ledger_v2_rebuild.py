"""Regression tests for the clean-ledger-v2 rebuild.

Run 51987438303 (2026-12-26 18:08Z) failed at the rebuild step with exit 1 and
NO ``::error`` annotation, so the failure was silent in the annotations view.
Its ``run_sql`` helper also retried a lost MySQL connection only once, with no
backoff at all. Both are pinned here:

  * a lost connection (2006/2013) is retried more than once, with a growing
    backoff and a reconnect before each attempt;
  * a non-transient error (auth, bad SQL) is still raised on the first attempt;
  * a rebuild failure prints one ``::error title=...`` line naming the real
    cause, with workflow-command characters escaped.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

pymysql = pytest.importorskip("pymysql", reason="driver not installed in this job")

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import build_clean_ledger_v2 as led  # noqa: E402


class _FakeConnection:
    def __init__(self):
        self.pings = 0

    def ping(self, reconnect=False):
        assert reconnect is True, "a retry must ask pymysql to reconnect"
        self.pings += 1


class _FakeCursor:
    def __init__(self, errors, rowcount=7):
        self._errors = list(errors)
        self.calls = 0
        self.rowcount = rowcount
        self.connection = _FakeConnection()

    def execute(self, sql):
        self.calls += 1
        if self._errors:
            raise self._errors.pop(0)


def _op(code, msg="boom"):
    return pymysql.err.OperationalError(code, msg)


def test_a_lost_connection_is_retried_with_growing_backoff():
    sleeps = []
    cur = _FakeCursor([_op(2013), _op(2006)])
    assert led.run_sql(cur, "SELECT 1", dry_run=False, label="t",
                       sleeper=sleeps.append) == 7
    assert cur.calls == 3, "two lost connections must be retried, not one"
    assert sleeps == [1.0, 2.0], "backoff must grow between attempts"
    assert cur.connection.pings == 2


def test_a_non_transient_db_error_is_not_retried():
    sleeps = []
    cur = _FakeCursor([_op(1045, "access denied")])
    with pytest.raises(pymysql.err.OperationalError):
        led.run_sql(cur, "SELECT 1", dry_run=False, sleeper=sleeps.append)
    assert cur.calls == 1 and sleeps == []


def test_retries_are_bounded():
    sleeps = []
    cur = _FakeCursor([_op(2013)] * 10)
    with pytest.raises(pymysql.err.OperationalError):
        led.run_sql(cur, "SELECT 1", dry_run=False, sleeper=sleeps.append)
    assert cur.calls == 3 and sleeps == [1.0, 2.0]


def test_a_failure_emits_an_error_annotation_with_the_cause():
    line = led.failure_annotation(
        _op(2013, "Lost connection to MySQL server during query"))
    assert line.startswith("::error title="), "must be an annotation, not a bare traceback"
    assert "2013" in line and "Lost connection" in line
    assert "\n" not in line


def test_the_annotation_escapes_workflow_command_characters():
    line = led.failure_annotation(ValueError("100% broken\nsecond line"))
    assert "%25" in line and "%0A" in line
    assert "\n" not in line


def test_main_annotates_a_connection_failure(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["build_clean_ledger_v2.py", "--execute"])

    def boom(autocommit=False):
        raise _op(2003, "Can't connect to MySQL server")

    monkeypatch.setattr(led, "get_conn", boom)
    with pytest.raises(pymysql.err.OperationalError):
        led.main()
    out = capsys.readouterr().out
    assert "::error title=clean-ledger-v2 rebuild failed: MySQL 2003::" in out
    assert "Can't connect to MySQL server" in out


def test_the_workflow_step_has_an_annotation_fallback():
    """A crash before Python's own annotation (import error, missing module)
    must still surface in the annotations view."""
    import yaml  # noqa: PLC0415 - only this test needs it

    wf = (REPO_ROOT / ".github" / "workflows" / "clean-ledger-v2-rebuild.yml").read_text()
    doc = yaml.safe_load(wf)
    steps = doc["jobs"]["rebuild"]["steps"]
    step = next(s for s in steps if s.get("name") == "Rebuild at_pick_outcomes_v2")
    run = step["run"]
    assert "pipefail" in run, "the step must not swallow python's exit code"
    assert "::error title=" in run, "a failing rebuild must always annotate"
