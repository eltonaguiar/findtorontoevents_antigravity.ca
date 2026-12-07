#!/usr/bin/env python3
"""Guard: derivatives data must survive Binance Futures being geo-blocked.

WHY THIS FILE EXISTS
    `alpha_engine/coinalyze_client.py` handed out open interest, funding rate
    and long/short ratio by calling https://fapi.binance.com directly, once per
    endpoint per symbol, with no failover. GitHub Actions runners are US-based
    and fapi answers **HTTP 451** there, so alpha-engine-fast run 47764372926
    (2026-12-07) produced:

        220 x "Binance API error /fapi/v1/openInterest: 451 Client Error"
        220 x "Binance API error /futures/data/openInterestHist: 451 ..."
         16 x "Binance API error /fapi/v1/fundingRate: 451 ..."
         16 x "Binance API error /futures/data/globalLongShortAccountRatio: 451 ..."

    Every one of those returned the neutral default (oi=0, funding=0,
    long_short_ratio=1.0), so every strategy consuming derivatives data was
    silently operating on placeholders while the job reported SUCCESS.

    Two behaviours are asserted here:
      1. One 451 is enough — the breaker stops probing fapi for the rest of the
         process instead of repeating the doomed request ~470 times.
      2. The Bybit v5 derivatives endpoints actually feed the same return shape,
         so callers get real numbers rather than defaults.

    These are unit tests with a stubbed HTTP layer: no network, no API keys.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine import coinalyze_client as cz  # noqa: E402


class _FakeResp:
    def __init__(self, status: int, payload):
        self.status_code = status
        self._payload = payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"{self.status_code} Client Error")

    def json(self):
        return self._payload


@pytest.fixture
def bybit_only(monkeypatch):
    """Stub HTTP: fapi is 451, Bybit serves plausible derivative data."""
    state = {"fapi": [], "bybit": []}

    def fake_get(url, params=None, timeout=None):
        if "binance.com" in url:
            state["fapi"].append(url)
            return _FakeResp(451, {})
        state["bybit"].append(url)
        if "/open-interest" in url:
            return _FakeResp(
                200,
                {
                    "retCode": 0,
                    "result": {
                        "list": [
                            {"openInterest": "120000.0"},
                            {"openInterest": "110000.0"},
                        ]
                    },
                },
            )
        if "/tickers" in url:
            return _FakeResp(
                200, {"retCode": 0, "result": {"list": [{"markPrice": "50000.0"}]}}
            )
        if "/funding/history" in url:
            return _FakeResp(
                200,
                {
                    "retCode": 0,
                    "result": {
                        "list": [
                            {
                                "fundingRate": "0.00012",
                                "fundingRateTimestamp": "1796619600000",
                            }
                        ]
                    },
                },
            )
        if "/account-ratio" in url:
            return _FakeResp(
                200,
                {
                    "retCode": 0,
                    "result": {
                        "list": [{"buyRatio": "0.62", "sellRatio": "0.38"}]
                    },
                },
            )
        return _FakeResp(404, {})

    monkeypatch.setattr(cz, "requests", types.SimpleNamespace(get=fake_get))
    monkeypatch.setattr(cz, "_cache", {})
    monkeypatch.setattr(cz, "_FAPI_GEOBLOCKED", False)
    monkeypatch.setattr(cz, "_BYBIT_UNAVAILABLE", False)
    return state


def test_single_geoblock_probe_stops_fapi(bybit_only):
    """After the first 451, fapi must not be contacted again."""
    for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "ADAUSDT"):
        cz.get_derivatives_snapshot(symbol)

    assert cz._FAPI_GEOBLOCKED is True
    assert len(bybit_only["fapi"]) == 1, (
        "expected exactly one fapi probe before the breaker engages, got "
        f"{len(bybit_only['fapi'])}"
    )


def test_bybit_fallback_supplies_real_values(bybit_only):
    """The fallback must fill the same keys with non-default data."""
    snap = cz.get_derivatives_snapshot("BTCUSDT")

    # 120000 contracts * 50000 mark price
    assert snap["oi"] == pytest.approx(6_000_000_000)
    # (120000 - 110000) / 110000 * 100
    assert snap["oi_change_24h"] == pytest.approx(9.09)
    assert snap["funding_rate"] == pytest.approx(0.00012)
    assert snap["long_short_ratio"] == pytest.approx(1.6316, abs=1e-3)
    assert snap["signal"] in {"BULLISH", "BEARISH", "NEUTRAL"}


def test_funding_and_ratio_use_bybit_independently(bybit_only):
    """Each getter must fall back on its own, not only inside the snapshot."""
    funding = cz.get_funding_rate("ETHUSDT")
    assert funding["funding_rate"] == pytest.approx(0.00012)
    assert funding["funding_time"] == 1796619600000

    ratio = cz.get_long_short_ratio("ETHUSDT")
    assert ratio["long_short_ratio"] == pytest.approx(1.6316, abs=1e-3)


def test_all_sources_down_returns_neutral_defaults(monkeypatch):
    """No Binance and no Bybit must degrade to the documented defaults."""

    def fake_get(url, params=None, timeout=None):
        return _FakeResp(404, {})

    monkeypatch.setattr(cz, "requests", types.SimpleNamespace(get=fake_get))
    monkeypatch.setattr(cz, "_cache", {})
    monkeypatch.setattr(cz, "_FAPI_GEOBLOCKED", False)
    monkeypatch.setattr(cz, "_BYBIT_UNAVAILABLE", False)

    snap = cz.get_derivatives_snapshot("BTCUSDT")
    assert snap["oi"] == 0
    assert snap["oi_change_24h"] == 0
    assert snap["long_short_ratio"] == pytest.approx(1.0)


def test_blocked_bybit_is_probed_only_once(monkeypatch):
    """A Cloudflare 403 from api.bybit.com must not be retried per symbol.

    alpha-engine-fast run 47769189578 logged 259 Bybit 403s and zero successes:
    GitHub-hosted runners are blocked, so every symbol paid a doomed round trip.
    """
    calls = {"n": 0}

    def fake_get(url, params=None, timeout=None):
        if "binance.com" in url:
            return _FakeResp(451, {})
        calls["n"] += 1
        return _FakeResp(403, {"retmsg": "Forbidden"})

    monkeypatch.setattr(cz, "requests", types.SimpleNamespace(get=fake_get))
    monkeypatch.setattr(cz, "_cache", {})
    monkeypatch.setattr(cz, "_FAPI_GEOBLOCKED", False)
    monkeypatch.setattr(cz, "_BYBIT_UNAVAILABLE", False)

    for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "ADAUSDT", "XRPUSDT"):
        snap = cz.get_derivatives_snapshot(symbol)
        assert snap["oi"] == 0  # degrades to defaults, as documented

    assert cz._BYBIT_UNAVAILABLE is True
    assert calls["n"] == 1, (
        f"expected one Bybit probe before the breaker, got {calls['n']}"
    )
