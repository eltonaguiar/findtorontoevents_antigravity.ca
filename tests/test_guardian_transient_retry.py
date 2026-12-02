"""Unit tests for the guardian's bounded transient-retry wrapper.

Context: run 46865746362 (2026-12-02 10:53Z) died red with
`RuntimeError: Failed to fetch runs page 4: 502 {"message": "Server Error"}`
- a bare GitHub hiccup killed the failure-guardian itself. These tests pin
the retry contract: transient HTTP/network failures retried with bounded
backoff, non-retryable statuses and the 403-rate path left untouched.
"""
import json
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import actions_failure_guardian as g # noqa: E402


class _Resp:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._p = payload or {}
        self.text = json.dumps(self._p) # load_runs interpolates resp.text

    def json(self):
        return self._p


def _runs_payload(runs):
    return {"workflow_runs": runs}


def _mk_run(rid=1):
    return {"id": rid, "name": "wf", "status": "completed", "conclusion": "failure",
            "run_number": 7, "head_branch": "main", "html_url": "u", "created_at": "t"}


def _patch(monkeypatch, responses):
    """gh_request stub returning responses in order; record sleep calls."""
    state = {"calls": 0, "sleeps": []}

    def _gh(method, path, token, **kwargs):
        i = state["calls"]
        state["calls"] += 1
        item = responses[i] if i < len(responses) else responses[-1]
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(g, "gh_request", _gh)
    monkeypatch.setattr(g.time, "sleep", lambda s: state["sleeps"].append(s))
    return state


def test_502_retries_then_succeeds(monkeypatch):
    # page 1: 502, 502, 200; page 2: 200 empty -> stop
    state = _patch(monkeypatch, [
        _Resp(502, {"message": "Server Error"}),
        _Resp(502, {"message": "Server Error"}),
        _Resp(200, _runs_payload([_mk_run()])),
        _Resp(200, _runs_payload([])),
    ])
    runs = g.load_runs("o/r", "tok", pages=3, per_page=1)
    assert [r["id"] for r in runs] == [1]
    assert state["calls"] == 4 # 3 attempts page 1 + empty page 2
    assert state["sleeps"] == [3, 6] # bounded exponential backoff


def test_persistent_502_gives_up_after_max_retries(monkeypatch):
    state = _patch(monkeypatch, [_Resp(502, {"message": "Server Error"})])
    with pytest.raises(RuntimeError, match="502"):
        g.load_runs("o/r", "tok", pages=1, per_page=10)
    assert state["calls"] == g.MAX_FETCH_RETRIES # bounded, never more
    assert state["sleeps"] == [3, 6] # no sleep after the final attempt


def test_403_rate_limit_not_retried(monkeypatch):
    # existing behavior: 403-rate means "skip this cycle" - must not be retried
    state = _patch(monkeypatch, [_Resp(403, {"message": "API rate limit exceeded"})])
    assert g.load_runs("o/r", "tok", pages=2, per_page=10) == []
    assert state["calls"] == 1
    assert state["sleeps"] == []


def test_non_retryable_4xx_returns_immediately(monkeypatch):
    state = _patch(monkeypatch, [_Resp(404, {"message": "Not Found"})])
    with pytest.raises(RuntimeError, match="404"):
        g.load_runs("o/r", "tok", pages=1, per_page=10)
    assert state["calls"] == 1
    assert state["sleeps"] == []


def test_network_error_retries_then_succeeds(monkeypatch):
    state = _patch(monkeypatch, [
        requests.exceptions.Timeout("read timed out"),
        _Resp(200, _runs_payload([])),
    ])
    runs = g.load_runs("o/r", "tok", pages=1, per_page=10)
    assert runs == []
    assert state["calls"] == 2
    assert state["sleeps"] == [3]


def test_network_error_exhausted_raises(monkeypatch):
    state = _patch(monkeypatch, [
        requests.exceptions.ConnectionError("reset"),
    ])
    with pytest.raises(requests.exceptions.ConnectionError):
        g.load_runs("o/r", "tok", pages=1, per_page=10)
    assert state["calls"] == g.MAX_FETCH_RETRIES
    assert state["sleeps"] == [3, 6]