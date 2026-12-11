"""The Drift DLOB host is gone; one dead host must not look like ten broken markets.

2026-12-10: dlob.drift.trade returned NXDOMAIN while copy-trader-intelligence stayed green,
printing "[ERROR] DLOB /l2: ... Max retries exceeded" once per market and reporting
"Active picks: 0".
"""
from __future__ import annotations

import socket

import pytest

from copy_trader_intel import drift_scraper


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch):
    monkeypatch.setattr(drift_scraper, "_DLOB_STATE", {"checked": False, "unavailable": None})


def test_dead_dns_short_circuits_and_says_so_once(monkeypatch, capsys):
    calls = {"getaddrinfo": 0, "requests": 0}

    def _fail(host, port):
        calls["getaddrinfo"] += 1
        raise socket.gaierror("Name or service not known")

    def _no_request(*a, **k):
        calls["requests"] += 1
        raise AssertionError("requests.get must not run once the host is known dead")

    monkeypatch.setattr(socket, "getaddrinfo", _fail)
    monkeypatch.setattr(drift_scraper.requests, "get", _no_request)

    for _ in range(5):
        assert drift_scraper.dlob_get("/l2", {"marketIndex": 0}) is None

    out = capsys.readouterr().out
    assert out.count("[SKIP]") == 1, out
    assert "::warning title=drift dlob unreachable::" in out
    assert "[ERROR]" not in out
    assert calls["requests"] == 0
    assert calls["getaddrinfo"] == 1, "DNS must be resolved once per process, not per call"
    assert "does not resolve" in (drift_scraper.dlob_unavailable_reason() or "")


def test_reachable_host_still_requests_and_returns_json(monkeypatch):
    seen = []

    class _Resp:
        status_code = 200
        def json(self):
            return {"bids": [], "asks": []}

    def _get(url, **kwargs):
        seen.append(url)
        return _Resp()

    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [("ok",)])
    monkeypatch.setattr(drift_scraper.requests, "get", _get)

    assert drift_scraper.dlob_get("/l2", {"marketIndex": 1}) == {"bids": [], "asks": []}
    assert seen and seen[0].endswith("/l2")
    assert drift_scraper.dlob_unavailable_reason() is None
