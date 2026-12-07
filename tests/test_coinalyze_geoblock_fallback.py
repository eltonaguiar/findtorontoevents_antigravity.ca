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

    Bybit turned out to be blocked from runner IPs too (HTTP 403, Cloudflare),
    so a third source was added at the end of the chain: OKX v5 public market
    data. Two more behaviours are asserted here:
      3. With fapi 451 *and* Bybit 403, OKX supplies real values.
      4. When every source fails, the snapshot reports `available: False` so a
         caller can tell an outage from a genuinely flat market.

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
    monkeypatch.setattr(cz, "_OKX_UNAVAILABLE", False)
    return state


@pytest.fixture
def okx_when_bybit_blocked(monkeypatch):
    """Stub HTTP as CI sees it: fapi 451, Bybit 403, OKX healthy."""
    state = {"fapi": [], "bybit": [], "okx": []}

    def fake_get(url, params=None, timeout=None):
        if "binance.com" in url:
            state["fapi"].append(url)
            return _FakeResp(451, {})
        if "bybit.com" in url:
            state["bybit"].append(url)
            return _FakeResp(403, {"retmsg": "Forbidden"})
        state["okx"].append((url, params or {}))
        # Longest path first: "open-interest-volume" also contains
        # "/public/open-interest".
        if "open-interest-volume" in url:
            return _FakeResp(
                200,
                {
                    "code": "0",
                    "data": [
                        ["1796637600000", "110.0", "5"],
                        ["1796540000000", "100.0", "4"],
                    ],
                },
            )
        if "/public/open-interest" in url:
            return _FakeResp(
                200,
                {"code": "0", "data": [{"oi": "3471107.35", "oiUsd": "1666850047.22"}]},
            )
        if "/public/funding-rate" in url:
            return _FakeResp(
                200,
                {
                    "code": "0",
                    "data": [
                        {"fundingRate": "-0.0000912", "fundingTime": "1796659200000"}
                    ],
                },
            )
        if "long-short-account-ratio" in url:
            return _FakeResp(200, {"code": "0", "data": [["1796637600000", "2.03"]]})
        return _FakeResp(404, {})

    monkeypatch.setattr(cz, "requests", types.SimpleNamespace(get=fake_get))
    monkeypatch.setattr(cz, "_cache", {})
    monkeypatch.setattr(cz, "_FAPI_GEOBLOCKED", False)
    monkeypatch.setattr(cz, "_BYBIT_UNAVAILABLE", False)
    monkeypatch.setattr(cz, "_OKX_UNAVAILABLE", False)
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
    """No Binance, Bybit or OKX must degrade to the documented defaults."""

    def fake_get(url, params=None, timeout=None):
        return _FakeResp(404, {})

    monkeypatch.setattr(cz, "requests", types.SimpleNamespace(get=fake_get))
    monkeypatch.setattr(cz, "_cache", {})
    monkeypatch.setattr(cz, "_FAPI_GEOBLOCKED", False)
    monkeypatch.setattr(cz, "_BYBIT_UNAVAILABLE", False)
    monkeypatch.setattr(cz, "_OKX_UNAVAILABLE", False)

    snap = cz.get_derivatives_snapshot("BTCUSDT")
    assert snap["oi"] == 0
    assert snap["oi_change_24h"] == 0
    assert snap["long_short_ratio"] == pytest.approx(1.0)
    # The point of the flag: an outage must be distinguishable from a flat market.
    assert snap["available"] is False
    assert snap["source"] == "unavailable"


def test_blocked_bybit_is_probed_only_once(monkeypatch):
    """A Cloudflare 403 from api.bybit.com must not be retried per symbol.

    alpha-engine-fast run 47769189578 logged 259 Bybit 403s and zero successes:
    GitHub-hosted runners are blocked, so every symbol paid a doomed round trip.
    """
    calls = {"bybit": 0, "okx": 0}

    def fake_get(url, params=None, timeout=None):
        if "binance.com" in url:
            return _FakeResp(451, {})
        if "bybit.com" in url:
            calls["bybit"] += 1
            return _FakeResp(403, {"retmsg": "Forbidden"})
        calls["okx"] += 1
        return _FakeResp(403, {"retmsg": "Forbidden"})

    monkeypatch.setattr(cz, "requests", types.SimpleNamespace(get=fake_get))
    monkeypatch.setattr(cz, "_cache", {})
    monkeypatch.setattr(cz, "_FAPI_GEOBLOCKED", False)
    monkeypatch.setattr(cz, "_BYBIT_UNAVAILABLE", False)
    monkeypatch.setattr(cz, "_OKX_UNAVAILABLE", False)

    for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "ADAUSDT", "XRPUSDT"):
        snap = cz.get_derivatives_snapshot(symbol)
        assert snap["oi"] == 0  # degrades to defaults, as documented
        assert snap["available"] is False

    assert cz._BYBIT_UNAVAILABLE is True
    assert calls["bybit"] == 1, (
        f"expected one Bybit probe before the breaker, got {calls['bybit']}"
    )
    # OKX is inside the same chain, so it must also be probed only once.
    assert calls["okx"] == 1, f"expected one OKX probe, got {calls['okx']}"


def test_okx_supplies_real_values_when_binance_and_bybit_are_blocked(
    okx_when_bybit_blocked,
):
    """The CI scenario: fapi 451 + Bybit 403 must still yield real data."""
    snap = cz.get_derivatives_snapshot("BTCUSDT")

    assert snap["available"] is True
    assert snap["source"] == "okx"
    # oiUsd is already a USD value, so it is used verbatim.
    assert snap["oi"] == pytest.approx(1666850047.22)
    # 110 against the closest point >= 24h older (100)
    assert snap["oi_change_24h"] == pytest.approx(10.0)
    assert snap["funding_rate"] == pytest.approx(-0.0000912)
    assert snap["long_short_ratio"] == pytest.approx(2.03)

    # OKX ids are derived from the Binance-style symbol.
    oi_params = [p for u, p in okx_when_bybit_blocked["okx"] if "/public/open-interest" in u]
    assert oi_params and oi_params[0]["instId"] == "BTC-USDT-SWAP"


def test_okx_helpers_map_ratio_and_reject_non_perp(okx_when_bybit_blocked):
    """The ratio is already long/short, and non-USDT symbols are refused."""
    ratio = cz.get_long_short_ratio("ETHUSDT")
    assert ratio["long_short_ratio"] == pytest.approx(2.03)
    # 2.03 / (1 + 2.03) = 0.67 long, so 0.33 short
    assert ratio["long_account"] == pytest.approx(0.67, abs=1e-2)
    assert ratio["short_account"] == pytest.approx(0.33, abs=1e-2)

    assert cz._okx_inst_id("BTCUSDT") == "BTC-USDT-SWAP"
    assert cz._okx_inst_id("SPY") is None
    assert cz._okx_inst_id("BTC-USD") is None
