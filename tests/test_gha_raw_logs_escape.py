"""Regression tests for the GHA Failure Digest's raw-log fetch (2026-12-04).

Two defects made every entry in the digest issue (#1389) ship without any
diagnosis:

1. `gh api .../actions/jobs/<id>/logs` on newer gh aborts with
   "the response contains terminal escape sequences; pass
   --allow-escape-sequences to output it anyway". That flag does NOT exist on
   gh 2.45.0. The fix is to stop calling that endpoint and use
   `gh run view --log --job <id>` instead (works on both fleets).

2. `extract_cause()` filtered the generic "Process completed with exit code N"
   annotation out of *both* the cause and the outcome. For exit-code-only
   failures — the most common class — the digest then reported
   "no error line found in log" for a log that says `exit code 56`.

These tests stub subprocess entirely; no gh binary and no network needed.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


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


def test_fetch_job_log_uses_gh_run_view(gha_raw_logs, monkeypatch):
    record = []
    _stub(monkeypatch, gha_raw_logs, [_FakeProc(0, stdout=b"job\tstep\tlog body\n")], record)
    raw = gha_raw_logs.fetch_job_log("o/r", 111, 222)
    assert raw == b"job\tstep\tlog body\n"
    assert record == [[
        "gh", "run", "view", "111",
        "--repo", "o/r",
        "--log",
        "--job", "222",
    ]], record


def test_fetch_job_routes_through_run_view(gha_raw_logs, monkeypatch):
    record = []
    body = (
        b"index\tIndex All Creator Content\t"
        b"##[error]Process completed with exit code 56.\n"
    )
    _stub(monkeypatch, gha_raw_logs, [_FakeProc(0, stdout=body)], record)
    info = gha_raw_logs.fetch_job("o/r", 222, "index-content", 111, save=False)
    assert record[0][:4] == ["gh", "run", "view", "111"]
    assert "--log" in record[0]
    assert "--job" in record[0] and "222" in record[0]
    assert "allow-escape-sequences" not in " ".join(record[0])
    assert info["cause"] == "##[error]Process completed with exit code 56."


def test_fetch_job_log_raises_on_failure(gha_raw_logs, monkeypatch):
    record = []
    _stub(monkeypatch, gha_raw_logs, [_FakeProc(1, stderr=b"HTTP 404: Not Found")], record)
    with pytest.raises(RuntimeError, match="failed rc=1"):
        gha_raw_logs.fetch_job_log("o/r", 1, 2)
    assert len(record) == 1


def test_run_view_prefix_and_ansi_are_stripped(gha_raw_logs):
    raw = (
        b"job\tstep\t\x1b[31m##[error]Process completed with exit code 56.\x1b[0m\n"
        b"job\tstep\t\x1b[1;33mwarning\x1b[0m plain text\n"
    )
    lines = gha_raw_logs.clean_lines(raw)
    assert lines[0] == "##[error]Process completed with exit code 56."
    assert lines[1] == "warning plain text"
    assert all("\x1b" not in ln for ln in lines)
    assert all("\t" not in ln for ln in lines)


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


def test_no_annotation_at_all_still_says_so(gha_raw_logs):
    cause, _, outcome = gha_raw_logs.extract_cause(["nothing to see here"])
    assert cause == "no error line found in log"
    assert outcome is None
