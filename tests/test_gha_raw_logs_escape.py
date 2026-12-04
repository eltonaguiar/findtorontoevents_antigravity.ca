"""Regression tests for the GHA Failure Digest's raw-log fetch (2026-12-04).

Two defects made every entry in the digest issue (#1389) ship without any
diagnosis:

1. `gh api .../actions/jobs/<id>/logs` on newer gh aborts with
   "the response contains terminal escape sequences; pass
   --allow-escape-sequences to output it anyway". `api_raw()` called it with no
   flag, so every failing job recorded `fetch error` instead of a log.
   The flag does NOT exist on gh 2.45.0, so it must be probed, never assumed.

2. `extract_cause()` filtered the generic "Process completed with exit code N"
   annotation out of *both* the cause and the outcome. For exit-code-only
   failures — the most common class — the digest then reported
   "no error line found in log" for a log that says `exit code 56`.

These tests stub subprocess entirely; no gh binary and no network needed. The
refusing-gh path cannot be exercised against the local gh 2.45.0 (it prints the
log happily), which is precisely why it is pinned here.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

ESCAPE_REFUSAL = (
    b"the response contains terminal escape sequences; "
    b"pass --allow-escape-sequences to output it anyway"
)
HELP_WITH_FLAG = b"      --allow-escape-sequences   Trust the response content\n"
HELP_WITHOUT_FLAG = b"      --cache duration   Cache the response\n"
JOB_PATH = "/repos/o/r/actions/jobs/123/logs"


@pytest.fixture(scope="module")
def gha_raw_logs():
    spec = importlib.util.spec_from_file_location(
        "gha_raw_logs_escape_under_test", REPO / "tools" / "gha_raw_logs.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _FakeProc:
    def __init__(self, returncode: int, stdout: bytes = b"", stderr: bytes = b""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.fixture(autouse=True)
def _reset_probe(gha_raw_logs):
    """The probe is cached on the module; every test needs a cold cache."""
    gha_raw_logs._ESCAPE_FLAG = None
    yield
    gha_raw_logs._ESCAPE_FLAG = None


def _stub(monkeypatch, mod, outputs, record):
    calls = {"n": 0}

    def fake_run(cmd, **kwargs):
        idx = min(calls["n"], len(outputs) - 1)
        calls["n"] += 1
        record.append(list(cmd))
        return outputs[idx]

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    monkeypatch.setattr(mod, "_rate_limit_wait", lambda: 0)
    return calls


def test_flag_is_appended_when_gh_help_lists_it(gha_raw_logs, monkeypatch):
    record = []
    _stub(monkeypatch, gha_raw_logs,
          [_FakeProc(0, stdout=HELP_WITH_FLAG), _FakeProc(0, stdout=b"log body")], record)
    raw = gha_raw_logs.api_raw(JOB_PATH)
    assert raw == b"log body"
    assert record[0][:3] == ["gh", "api", "--help"]
    assert "--allow-escape-sequences" in record[1], record[1]


def test_flag_is_not_appended_on_older_gh(gha_raw_logs, monkeypatch):
    """gh 2.45.0: no such flag in --help, and the plain call works."""
    record = []
    _stub(monkeypatch, gha_raw_logs,
          [_FakeProc(0, stdout=HELP_WITHOUT_FLAG), _FakeProc(0, stdout=b"log body")], record)
    raw = gha_raw_logs.api_raw(JOB_PATH)
    assert raw == b"log body"
    assert "--allow-escape-sequences" not in record[1], record[1]


def test_flag_is_not_added_to_non_log_endpoints(gha_raw_logs, monkeypatch):
    """The flag is a log-endpoint workaround; it must not leak onto every call.

    A non-log endpoint short-circuits before the --help probe, so exactly one
    subprocess call happens and the flag is never mentioned.
    """
    record = []
    _stub(monkeypatch, gha_raw_logs,
          [_FakeProc(0, stdout=b'{"jobs": []}'), _FakeProc(0, stdout=b'{"jobs": []}')], record)
    gha_raw_logs.api_raw("/repos/o/r/actions/runs/1/jobs")
    assert record == [["gh", "api", "/repos/o/r/actions/runs/1/jobs"]], record


def test_refusal_message_triggers_one_retry_with_the_flag(gha_raw_logs, monkeypatch):
    """A gh that refuses but does NOT advertise the flag in --help must still be retried."""
    record = []
    _stub(monkeypatch, gha_raw_logs,
          [_FakeProc(0, stdout=HELP_WITHOUT_FLAG),
           _FakeProc(1, stderr=ESCAPE_REFUSAL),
           _FakeProc(0, stdout=b"log body")], record)
    raw = gha_raw_logs.api_raw(JOB_PATH)
    assert raw == b"log body"
    assert record[1] == ["gh", "api", JOB_PATH]
    assert record[2] == ["gh", "api", JOB_PATH, "--allow-escape-sequences"]


def test_unrelated_error_is_raised_not_retried(gha_raw_logs, monkeypatch):
    record = []
    _stub(monkeypatch, gha_raw_logs,
          [_FakeProc(0, stdout=HELP_WITHOUT_FLAG), _FakeProc(2, stderr=b"HTTP 404: Not Found")],
          record)
    with pytest.raises(RuntimeError, match="failed rc=2"):
        gha_raw_logs.api_raw(JOB_PATH)
    assert len(record) == 2  # help probe + the single attempt


def test_ansi_escapes_are_stripped_from_log_lines(gha_raw_logs):
    raw = (b"\x1b[31m##[error]Process completed with exit code 56.\x1b[0m\n"
           b"\x1b[1;33mwarning\x1b[0m plain text\n")
    lines = gha_raw_logs.clean_lines(raw)
    assert lines[0] == "##[error]Process completed with exit code 56."
    assert lines[1] == "warning plain text"
    assert all("\x1b" not in ln for ln in lines)


def test_exit_code_only_log_reports_the_annotation_as_the_cause(gha_raw_logs):
    """The #1389 case: a log whose only annotation is a bare exit code."""
    lines = [
        " Indexing creator content into creator_mentions (batch 4: 45+)...",
        "##[error]Process completed with exit code 56.",
    ]
    cause, support, outcome = gha_raw_logs.extract_cause(lines)
    assert cause == "##[error]Process completed with exit code 56."
    assert outcome == cause
    assert support == []


def test_specific_cause_still_beats_the_exit_code_annotation(gha_raw_logs):
    lines = [
        "FAILED tests/test_x.py::test_y - AssertionError: 390 != 386",
        "##[error]Process completed with exit code 1.",
    ]
    cause, _, outcome = gha_raw_logs.extract_cause(lines)
    assert cause.startswith("FAILED tests/test_x.py::test_y")
    assert outcome == "##[error]Process completed with exit code 1."


def test_a_passed_parametrized_test_is_never_the_cause(gha_raw_logs):
    """A PASSED line can carry `fatal:` in its parametrized id; it is not a cause.

    The live digest quoted
    `tests/test_safe_commit_push.py::test_auth_failure_aborts_without_retry[1-fatal: HTTP 401] PASSED [ 79%]`
    as the cause for CI Tests (issue #1389, 04:39Z run) because `\\bfatal: ` matched
    inside the test id.
    """
    lines = [
        "tests/test_safe_commit_push.py::test_auth_failure_aborts_without_retry[1-fatal: HTTP 401] PASSED [ 79%]",
        "FAILED tests/test_safe_commit_push.py::test_retry_exhaustion_is_failure - assert 0 != 0",
        "##[error]Process completed with exit code 1.",
    ]
    cause, _, outcome = gha_raw_logs.extract_cause(lines)
    assert "PASSED" not in cause, cause
    assert cause.startswith("FAILED tests/test_safe_commit_push.py::test_retry_exhaustion_is_failure")
    assert outcome == "##[error]Process completed with exit code 1."


def test_no_annotation_at_all_still_says_so(gha_raw_logs):
    cause, _, outcome = gha_raw_logs.extract_cause(["nothing to see here"])
    assert cause == "no error line found in log"
    assert outcome is None
