"""The guardian's GitHub client must survive a transient transport error, not just a 5xx.

Evidence (2026-12-27)
---------------------
`actions-failure-guardian` run 52077493831 (07:51Z on main) failed with:

  File "scripts/actions_failure_guardian.py", line 453, in _get_last_commit_dt
    resp = gh_request("GET", f"/repos/{repo}/commits", token, ...)
  File "scripts/actions_failure_guardian.py", line 50, in gh_request
    _last_resp = requests.request(...)
  requests.exceptions.ReadTimeout: HTTPSConnectionPool(host='api.github.com', port=443):
    Read timed out. (read timeout=30)

`gh_request` retried only HTTP 500/502/503/504, so a single read timeout escaped the
loop and reddened the repo's own health watchdog. 37 of the 39 previous guardian runs
were green, so this is a transient error, not a broken API.

What this module enforces
-------------------------
1. A transport error (`requests.Timeout`, `ConnectionError`, ...) is retried with
   backoff, and a later successful response is returned.
2. A persistent transport error is re-raised after the last attempt (never silently
   returns None, which callers would dereference).
3. The existing 5xx retry and the immediate return on a 4xx still behave as before.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parent.parent
pytest.importorskip("requests")
spec = importlib.util.spec_from_file_location(
    "guardian", ROOT / "scripts" / "actions_failure_guardian.py"
)
guardian = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guardian)


class _Resp:
    def __init__(self, status_code: int, text: str = ""):
        self.status_code = status_code
        self.text = text


@pytest.fixture
def no_sleep(monkeypatch):
    calls = []
    monkeypatch.setattr(guardian.time, "sleep", lambda s: calls.append(s))
    return calls


def test_timeout_is_retried_then_succeeds(monkeypatch, no_sleep):
    seq = [requests.ReadTimeout("read timed out"), requests.ConnectionError("reset"),
           _Resp(200)]

    def fake_request(*a, **k):
        item = seq.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(guardian.requests, "request", fake_request)
    resp = guardian.gh_request("GET", "/repos/x/y/commits", "tok")
    assert resp.status_code == 200
    assert seq == []  # the retry did consume the later attempts
    assert no_sleep == [2, 4]  # backoff between attempts


def test_persistent_timeout_raises_after_last_attempt(monkeypatch, no_sleep):
    calls = []

    def fake_request(*a, **k):
        calls.append(1)
        raise requests.ReadTimeout("still timing out")

    monkeypatch.setattr(guardian.requests, "request", fake_request)
    with pytest.raises(requests.ReadTimeout):
        guardian.gh_request("GET", "/repos/x/y/commits", "tok")
    assert len(calls) == 4
    assert no_sleep == [2, 4, 6]


def test_5xx_still_retried_and_4xx_returned_immediately(monkeypatch, no_sleep):
    seq = [_Resp(502), _Resp(200)]

    def fake_request(*a, **k):
        return seq.pop(0)

    monkeypatch.setattr(guardian.requests, "request", fake_request)
    assert guardian.gh_request("GET", "/x", "tok").status_code == 200
    assert no_sleep == [2]

    no_sleep.clear()
    calls = []

    def fake_403(*a, **k):
        calls.append(1)
        return _Resp(403, "rate limit")

    monkeypatch.setattr(guardian.requests, "request", fake_403)
    resp = guardian.gh_request("GET", "/x", "tok")
    assert resp.status_code == 403
    assert len(calls) == 1  # 4xx is not retried
    assert no_sleep == []
