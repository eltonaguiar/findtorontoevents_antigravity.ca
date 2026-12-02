"""Regression tests for tools/gha_raw_logs.py rate-limit resilience (2026-12-02).

Background: `gh run list` 403ing on an exhausted 5000/hr PAT bucket turned the
GHA Failure Digest — the reporter that exists to surface other failures — red
twice on 2026-12-02 (runs 46828875962 at 06:59Z, 46829843096 at 07:06Z).
`sh()` now waits out the window (bounded) and retries instead of raising on
the first 403, and says `::warning::` when it finally gives up.

These tests stub subprocess entirely — no network, no gh binary needed.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def gha_raw_logs():
    spec = importlib.util.spec_from_file_location(
        "gha_raw_logs_under_test", REPO / "tools" / "gha_raw_logs.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _FakeProc:
    def __init__(self, returncode: int, stdout: bytes = b"", stderr: bytes = b""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


RATE_403 = b'{"message": "API rate limit exceeded for user ID 38769710", "status": "403"}'


def _stub(monkeypatch, mod, outputs, record):
    """subprocess.run returns `outputs` in order (last one repeats)."""
    calls = {"n": 0}

    def fake_run(cmd, **kwargs):
        idx = min(calls["n"], len(outputs) - 1)
        calls["n"] += 1
        record.append(cmd)
        return outputs[idx]

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    monkeypatch.setattr(mod, "_rate_limit_wait", lambda: 0)
    sleeps = []
    monkeypatch.setattr(mod.time, "sleep", lambda s: sleeps.append(s))
    return sleeps, calls


def test_transient_403_is_retried_then_succeeds(gha_raw_logs, monkeypatch):
    record = []
    sleeps, calls = _stub(
        monkeypatch,
        gha_raw_logs,
        [_FakeProc(1, stdout=RATE_403), _FakeProc(0, stdout=b'{"runs": []}')],
        record,
    )
    out = gha_raw_logs.sh(["gh", "run", "list", "--limit", "300"])
    assert out == '{"runs": []}'
    assert calls["n"] == 2
    assert len(sleeps) == 1  # one bounded backoff, then success


def test_non_rate_error_raises_immediately_without_sleep(gha_raw_logs, monkeypatch):
    record = []
    sleeps, calls = _stub(
        monkeypatch,
        gha_raw_logs,
        [_FakeProc(2, stderr=b"error: unknown flag --bogus")],
        record,
    )
    with pytest.raises(RuntimeError, match="failed rc=2"):
        gha_raw_logs.sh(["gh", "run", "list"])
    assert calls["n"] == 1
    assert sleeps == []


def test_persistent_403_gives_up_after_bounded_retries(gha_raw_logs, monkeypatch, capsys):
    record = []
    sleeps, calls = _stub(monkeypatch, gha_raw_logs, [_FakeProc(1, stdout=RATE_403)], record)
    with pytest.raises(RuntimeError) as excinfo:
        gha_raw_logs.sh(["gh", "api", "some/path"])
    # first attempt + _MAX_RATE_RETRIES retries, then a clean failure with the
    # rate-limit reason visible (and a ::warning so the Actions step annotates).
    assert calls["n"] == gha_raw_logs._MAX_RATE_RETRIES + 1
    assert len(sleeps) == gha_raw_logs._MAX_RATE_RETRIES
    assert "rate limit exceeded" in str(excinfo.value)


def test_binary_mode_returns_bytes(gha_raw_logs, monkeypatch):
    record = []
    _stub(monkeypatch, gha_raw_logs, [_FakeProc(0, stdout=b"\x00\x01raw")], record)
    assert gha_raw_logs.sh(["gh", "api", "x"], binary=True) == b"\x00\x01raw"


def test_max_wait_cap_is_enforced_by_rate_limit_wait(gha_raw_logs, monkeypatch):
    """_rate_limit_wait must never sleep the job past its own budget."""
    future = str(int(__import__("time").time()) + 10_000)  # reset ~2.7h away
    body = ('{"resources": {"core": {"remaining": 0, "reset": %s}}}' % future).encode()

    monkeypatch.setattr(
        gha_raw_logs.subprocess,
        "run",
        lambda *a, **k: _FakeProc(0, stdout=body),
    )
    wait = gha_raw_logs._rate_limit_wait()
    assert wait <= gha_raw_logs._MAX_RATE_WAIT or wait == 60
    # Far-future reset -> capped fallback of 60s, not a 2.7h wait inside a
    # 20-minute job.
    assert wait == 60