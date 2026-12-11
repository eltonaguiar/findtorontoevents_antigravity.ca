"""
Tests for the cross-venue market-data fallback (shared/venue_fallback.py) and
its wiring into shared/binance_api.py.

Why: `live_spike_trading` burned 15 runner-minutes on 57x HTTP 451 with zero
price lines (issue #1966 class 2/7). Binance geo-blocks US datacenter IPs;
GitHub-hosted runners are US-based. These tests pin the fallback contract:

  * the venue chain falls through in order (Coinbase -> OKX -> Bybit -> Kraken)
    Coinbase leads because Bybit 403s and Binance 451s from US GitHub runners.
  * payloads stay Binance-shaped so callers do not change
  * binance_get / binance_futures_get reach the fallback only after every
    Binance endpoint has failed
  * unknown paths return None instead of inventing data

No network calls: `_get` is stubbed in every test.
"""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared import venue_fallback as vf
from shared import binance_api as ba


BYBIT_TICKER = {"retCode": 0, "result": {"list": [{
    "symbol": "BTCUSDT", "lastPrice": "48000.5", "prevPrice24h": "49000.0",
    "highPrice24h": "49500", "lowPrice24h": "47500",
    "volume24h": "1200.5", "turnover24h": "58000000",
    "price24hPcnt": "-0.0204",
}]}}

BYBIT_KLINES = {"retCode": 0, "result": {"list": [
    ["1796907000000", "48244.9", "48251.3", "48233.1", "48242.6", "9.1", "439000"],
    ["1796901060000", "48249.2", "48277.1", "48161.0", "48176.8", "8.4", "405000"],
]}}

OKX_TICKER = {"code": "0", "data": [{
    "instId": "BTC-USDT", "last": "47000.0", "open24h": "46500.0",
    "high24h": "47500", "low24h": "46000", "vol24h": "900", "volCcy24h": "42000000",
    "ts": "1796907000000",
}]}

COINBASE_STATS = {"open": "46000", "high": "47500", "low": "45500",
                  "last": "47123.45", "volume": "12345.6"}

OKX_PREMIUM_MARK = {"code": "0", "data": [{"instId": "BTC-USDT-SWAP", "markPx": "47110.2"}]}
OKX_PREMIUM_FUNDING = {"code": "0", "data": [{"instId": "BTC-USDT-SWAP",
                                              "fundingRate": "0.00012000",
                                              "fundingTime": "1796918400000"}]}


def _router(table):
    """Return a fake _get that answers by URL substring, else None."""
    def fake_get(url, params=None):
        for key, payload in table.items():
            if key in url:
                return payload
        return None
    return fake_get


# ── venue chain ────────────────────────────────────────────────────────────

def test_ticker_prefers_coinbase():
    with patch.object(vf, "_get", _router({
        "coinbase": COINBASE_STATS, "bybit": BYBIT_TICKER, "okx.com": OKX_TICKER,
    })):
        row = vf.spot_ticker("BTCUSDT")
    assert row["_source_venue"] == "coinbase"
    assert float(row["lastPrice"]) == pytest.approx(47123.45)


def test_ticker_falls_through_to_okx_when_coinbase_dead():
    with patch.object(vf, "_get", _router({"bybit": BYBIT_TICKER, "okx.com": OKX_TICKER})):
        row = vf.spot_ticker("BTCUSDT")
    assert row["_source_venue"] == "okx"
    assert float(row["lastPrice"]) == pytest.approx(47000.0)


def test_ticker_falls_through_to_okx_when_bybit_dead():
    with patch.object(vf, "_get", _router({"okx.com": OKX_TICKER})):
        row = vf.spot_ticker("BTCUSDT")
    assert row["_source_venue"] == "okx"
    assert row["symbol"] == "BTCUSDT"
    # change computed from open24h, in percent
    assert float(row["priceChangePercent"]) == pytest.approx(
        (47000.0 / 46500.0 - 1) * 100, abs=0.01)


def test_ticker_falls_through_to_coinbase_when_bybit_and_okx_dead():
    with patch.object(vf, "_get", _router({"coinbase": COINBASE_STATS})):
        row = vf.spot_ticker("BTCUSDT")
    assert row["_source_venue"] == "coinbase"
    assert float(row["lastPrice"]) == pytest.approx(47123.45)


def test_ticker_returns_none_when_every_venue_is_down():
    with patch.object(vf, "_get", lambda *a, **k: None):
        assert vf.spot_ticker("BTCUSDT") is None


def test_ticker_ignores_zero_price_payloads():
    dead = {"retCode": 0, "result": {"list": [{"symbol": "BTCUSDT", "lastPrice": "0"}]}}
    with patch.object(vf, "_get", _router({"bybit": dead, "okx.com": OKX_TICKER})):
        row = vf.spot_ticker("BTCUSDT")
    assert row["_source_venue"] == "okx"


# ── klines ─────────────────────────────────────────────────────────────────

def test_klines_are_binance_shaped_and_chronological():
    with patch.object(vf, "_get", _router({"bybit": BYBIT_KLINES})):
        rows = vf.spot_klines("BTCUSDT", "1m", 2)
    assert len(rows) == 2
    assert all(len(r) == 12 for r in rows), "Binance klines carry 12 fields"
    assert rows[0][0] < rows[1][0], "oldest candle first, like Binance"
    assert rows[-1][4] == "48242.6"  # close
    assert vf.LAST_VENUE == "bybit"


def test_klines_unsupported_interval_returns_none_from_coinbase():
    with patch.object(vf, "_get", _router({"coinbase": []})):
        assert vf._coinbase_klines("BTC", "USD", "3m", 10) is None


# ── futures ────────────────────────────────────────────────────────────────

def test_futures_premium_via_okx():
    table = {"mark-price": OKX_PREMIUM_MARK, "funding-rate": OKX_PREMIUM_FUNDING}
    with patch.object(vf, "_get", _router(table)):
        row = vf.futures_premium("BTCUSDT")
    assert row["_source_venue"] == "okx"
    assert float(row["markPrice"]) == pytest.approx(47110.2)
    assert float(row["lastFundingRate"]) == pytest.approx(0.00012)


def test_futures_premium_none_when_both_venues_dead():
    with patch.object(vf, "_get", lambda *a, **k: None):
        assert vf.futures_premium("BTCUSDT") is None


# ── binance_api wiring ─────────────────────────────────────────────────────

def test_binance_get_uses_venue_fallback_only_after_all_mirrors_fail():
    calls = {"binance": 0}

    def fake_request(base, path, params=None, timeout=10):
        calls["binance"] += 1
        return None

    with patch.object(ba, "_make_request", fake_request), \
         patch.object(ba._vf, "spot_ticker", return_value={
             "symbol": "BTCUSDT", "lastPrice": "47123.45",
             "openPrice": "46000", "highPrice": "47500", "lowPrice": "45500",
             "volume": "1", "quoteVolume": "1", "priceChangePercent": "2.4",
             "closeTime": 0, "_source_venue": "coinbase"}):
        row = ba.binance_get("/api/v3/ticker/24hr", {"symbol": "BTCUSDT"})

    assert row["_source_venue"] == "coinbase"
    assert calls["binance"] > 0, "Binance mirrors must be tried first"


def test_binance_get_keeps_native_data_when_a_mirror_answers():
    def fake_request(base, path, params=None, timeout=10):
        return {"symbol": "BTCUSDT", "lastPrice": "99999"}

    with patch.object(ba, "_make_request", fake_request), \
         patch.object(ba._vf, "spot_ticker") as fallback:
        row = ba.binance_get("/api/v3/ticker/24hr", {"symbol": "BTCUSDT"})

    assert row["lastPrice"] == "99999"
    fallback.assert_not_called()


def test_price_path_is_reshaped():
    with patch.object(ba, "_make_request", lambda *a, **k: None), \
         patch.object(ba._vf, "spot_ticker", return_value={
             "symbol": "ETHUSDT", "lastPrice": "1474.09", "_source_venue": "bybit"}):
        assert ba.get_binance_price("ETHUSDT") == pytest.approx(1474.09)


def test_open_interest_has_no_venue_equivalent_and_returns_none():
    with patch.object(ba, "_make_request", lambda *a, **k: None):
        assert ba.binance_futures_get("/fapi/v1/openInterest",
                                      {"symbol": "BTCUSDT"}) is None


def test_venue_fallback_can_be_disabled(monkeypatch):
    monkeypatch.setattr(ba, "VENUE_FALLBACK_ENABLED", False)
    with patch.object(ba, "_make_request", lambda *a, **k: None), \
         patch.object(ba._vf, "spot_ticker") as fallback:
        assert ba.binance_get("/api/v3/ticker/24hr", {"symbol": "BTCUSDT"}) is None
    fallback.assert_not_called()


def test_unknown_path_never_invents_a_payload():
    with patch.object(ba, "_make_request", lambda *a, **k: None):
        assert ba.binance_get("/api/v3/depth", {"symbol": "BTCUSDT"}) is None
