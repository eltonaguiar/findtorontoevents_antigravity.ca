"""Regression tests for the CLOB 404/410 "market gone" path.

2026-12-12: the first version of the fix referenced ``self.gone_markets`` inside
``PolymarketClobClient._get`` but never created it, so the exact case it handled
raised ``AttributeError``. These tests pin the attribute and the retry policy.
"""

import requests

from alpha_engine.prediction_market_signals import PolymarketClobClient


class _Resp:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = {} if payload is None else payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError("HTTP %s" % self.status_code)

    def json(self):
        return self._payload


def _client(monkeypatch, responses):
    client = PolymarketClobClient()
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append(params)
        return responses[min(len(calls) - 1, len(responses) - 1)]

    monkeypatch.setattr(client.session, "get", fake_get)
    return client, calls


def _no_sleep(monkeypatch):
    monkeypatch.setattr("alpha_engine.prediction_market_signals.time.sleep",
                        lambda *_: None)


def test_gone_markets_exists_before_any_request():
    client = PolymarketClobClient()
    assert client.gone_markets == set()


def test_410_returns_none_without_retry(monkeypatch):
    _no_sleep(monkeypatch)
    client, calls = _client(monkeypatch, [_Resp(410)])
    assert client._get("/prices-history", {"token_id": "42"}) is None
    assert len(calls) == 1
    assert "42" in client.gone_markets


def test_404_is_also_treated_as_gone(monkeypatch):
    _no_sleep(monkeypatch)
    client, calls = _client(monkeypatch, [_Resp(404)])
    assert client._get("/prices-history", {"token_id": "43"}) is None
    assert len(calls) == 1
    assert "43" in client.gone_markets


def test_server_error_still_retries_and_is_not_recorded(monkeypatch):
    _no_sleep(monkeypatch)
    client, calls = _client(monkeypatch, [_Resp(500)])
    assert client._get("/prices-history", {"token_id": "44"}) is None
    assert len(calls) == client._MAX_RETRIES
    assert client.gone_markets == set()


def test_success_returns_body(monkeypatch):
    _no_sleep(monkeypatch)
    client, calls = _client(monkeypatch, [_Resp(200, {"history": []})])
    assert client._get("/prices-history", {"token_id": "45"}) == {"history": []}
    assert len(calls) == 1
    assert client.gone_markets == set()
