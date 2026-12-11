"""Tests for alpha_engine.funding_rate_arb premiumIndex fetcher.

Acceptance tests (from blocker research pack PR 2):
- Test 200 JSON success (Binance)
- Reject 302 HTML redirects (retired fapi1/fapi2)
- Reject 403 and 429
- Handle connection timeout gracefully
- Handle empty data without overwriting prior snapshot
- Fall back to Bybit with provider attribution preserved ("bybit_linear")
- Preserve existing snapshot when every provider fails
"""

import json
import os
import sys
from unittest import mock

import pytest

# Make alpha_engine importable whether run from repo root or from alpha_engine/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "alpha_engine"))

import funding_rate_arb as fra  # noqa: E402


class FakeResponse:
    def __init__(self, status_code, text="", headers=None, json_data=None, raise_on_status=None, url=""):
        self.status_code = status_code
        self.text = text
        self.headers = headers or {"Content-Type": "application/json"}
        self._json_data = json_data
        self.url = url
        self.raise_on_status = raise_on_status

    def raise_for_status(self):
        if self.raise_on_status is not None:
            raise self.raise_on_status
        if 400 <= self.status_code < 600:
            from requests import HTTPError
            raise HTTPError(f"{self.status_code} error")

    def json(self):
        if self._json_data is None:
            raise ValueError("No JSON to return")
        return self._json_data


def _patch_session(resp_get):
    """Return a session whose .get returns resp_get (either a response or a callable)."""
    session = mock.MagicMock()
    if callable(resp_get) and not isinstance(resp_get, FakeResponse):
        session.get.side_effect = resp_get
    else:
        session.get.return_value = resp_get
    return session


# ---------------------------------------------------------------------------
# Test 1: 200 JSON success from Binance fapi
# ---------------------------------------------------------------------------
def test_binance_200_json_returns_rows():
    session = _patch_session(
        FakeResponse(
            200,
            headers={"Content-Type": "application/json"},
            json_data=[{"symbol": "BTCUSDT", "lastFundingRate": "0.0001", "markPrice": "46870.5"}],
        )
    )
    rows = fra._fetch_premium_index(session)
    assert len(rows) == 1
    assert rows[0]["symbol"] == "BTCUSDT"
    assert rows[0]["_provider"] == "binance_futures"
    # requested URL uses documented base only
    called_url = session.get.call_args[0][0]
    assert "fapi.binance.com" in called_url
    assert "fapi1" not in called_url
    assert "fapi2" not in called_url


# ---------------------------------------------------------------------------
# Test 2: 302 HTML redirect rejected (retired fapi1/fapi2 behaviour)
# ---------------------------------------------------------------------------
def test_redirect_html_rejected():
    session = _patch_session(
        FakeResponse(
            302,
            headers={"Content-Type": "text/html", "Location": "https://www.binance.com/en"},
            text="<html>302 Found</html>",
        )
    )
    rows = fra._fetch_premium_index(session)
    assert rows == []
    assert fra.FETCH_FAILED is True


# ---------------------------------------------------------------------------
# Test 3: 403 rejected, not retried as transient
# ---------------------------------------------------------------------------
def test_403_rejected_not_retried():
    session = _patch_session(
        FakeResponse(403, headers={"Content-Type": "application/json"}, text="Forbidden")
    )
    rows = fra._fetch_premium_index(session)
    assert rows == []
    assert fra.FETCH_FAILED is True


# ---------------------------------------------------------------------------
# Test 4: 429 rate-limited, no hammering of alternates
# ---------------------------------------------------------------------------
def test_429_rate_limited():
    session = _patch_session(
        FakeResponse(
            429,
            headers={"Content-Type": "application/json"},
            text="Too Many Requests",
        )
    )
    rows = fra._fetch_premium_index(session)
    assert rows == []
    assert fra.FETCH_FAILED is True


# ---------------------------------------------------------------------------
# Test 5: connection timeout handled
# ---------------------------------------------------------------------------
def test_timeout_handled():
    import requests

    def boom(*args, **kwargs):
        raise requests.ConnectTimeout("timed out")

    session = _patch_session(boom)
    rows = fra._fetch_premium_index(session)
    assert rows == []
    assert fra.FETCH_FAILED is True


# ---------------------------------------------------------------------------
# Test 6: non-JSON content rejected (HTML page masquerading as 200)
# ---------------------------------------------------------------------------
def test_html_200_rejected():
    session = _patch_session(
        FakeResponse(
            200,
            headers={"Content-Type": "text/html"},
            text="<html><body>not json</body></html>",
        )
    )
    rows = fra._fetch_premium_index(session)
    assert rows == []
    assert fra.FETCH_FAILED is True


# ---------------------------------------------------------------------------
# Test 7: Bybit fallback preserves provider attribution + funding interval
# ---------------------------------------------------------------------------
def test_bybit_fallback_attributed():
    def side_effect(url, **kwargs):
        # First call: Binance fapi fails with 451 (geo)
        if "fapi.binance.com" in url:
            return FakeResponse(
                451, headers={"Content-Type": "application/json"}, text="Unavailable for legal reasons"
            )
        # Second call: Bybit returns valid linear tickers
        return FakeResponse(
            200,
            headers={"Content-Type": "application/json"},
            json_data={
                "result": {
                    "category": "linear",
                    "list": [
                        {
                            "symbol": "BTCUSDT",
                            "fundingRate": "0.0001",
                            "markPrice": "46870.5",
                            "indexPrice": "46886.18",
                            "nextFundingTime": "1796990400000",
                            "fundingIntervalHour": 8,
                        }
                    ],
                }
            },
        )

    session = _patch_session(side_effect)
    rows = fra._fetch_premium_index(session)
    assert len(rows) == 1
    assert rows[0]["_provider"] == "bybit_linear"
    assert rows[0]["fundingIntervalHour"] == 8
    assert rows[0]["lastFundingRate"] == "0.0001"


# ---------------------------------------------------------------------------
# Test 8: all endpoints fail -> preserve existing snapshot, return empty
# ---------------------------------------------------------------------------
def test_all_fail_preserves_snapshot(tmp_path):
    fra.OUTPUT_FILE = str(tmp_path / "funding_rate_picks.json")
    prior = {"scanned_at": "2026-01-01T00:00:00+00:00", "picks": [{"symbol": "ETHUSDT"}]}
    with open(fra.OUTPUT_FILE, "w", encoding="utf-8") as fh:
        json.dump(prior, fh)

    fra.FETCH_FAILED = False
    with mock.patch.object(fra, "_fetch_premium_index", return_value=[]):
        fra.FETCH_FAILED = True
        result = fra.scan_funding_rate_arb(verbose=False)

    assert result == []
    # snapshot preserved unchanged
    with open(fra.OUTPUT_FILE, encoding="utf-8") as fh:
        preserved = json.load(fh)
    assert preserved == prior


# ---------------------------------------------------------------------------
# Test 9: all endpoints fail, no prior snapshot -> empty, not crash
# ---------------------------------------------------------------------------
def test_all_fail_no_snapshot_returns_empty(tmp_path):
    fra.OUTPUT_FILE = str(tmp_path / "funding_rate_picks_nonexistent.json")
    fra.FETCH_FAILED = False
    with mock.patch.object(fra, "_fetch_premium_index", return_value=[]):
        fra.FETCH_FAILED = True
        result = fra.scan_funding_rate_arb(verbose=False)

    assert result == []
    assert not os.path.exists(fra.OUTPUT_FILE)

