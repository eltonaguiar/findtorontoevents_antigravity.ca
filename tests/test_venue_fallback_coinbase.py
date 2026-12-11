"""Offline shape tests for Coinbase-first venue fallback (no network)."""
from unittest.mock import patch
from shared import venue_fallback as vf


def test_spot_klines_tries_coinbase_before_bybit():
    order = []

    def cb(base, quote, interval, limit):
        order.append("coinbase")
        return [[1, "1", "1", "1", "1", "1", 2, "0", 0, "0", "0", "0"]]

    def okx(base, quote, interval, limit):
        order.append("okx")
        return None

    def bybit(base, quote, interval, limit):
        order.append("bybit")
        return None

    with patch.object(vf, "_coinbase_klines", cb), patch.object(vf, "_okx_klines", okx), patch.object(vf, "_bybit_klines", bybit):
        rows = vf.spot_klines("BTCUSDT", "1d", 2)
    assert rows and rows[0][0] == 1
    assert order == ["coinbase"]
    assert vf.LAST_VENUE == "coinbase"


def test_coinbase_klines_maps_usdt_to_usd_on_empty():
    calls = []

    def fake_get(url, params=None):
        calls.append(url)
        if "BTC-USDT" in url:
            return None
        if "BTC-USD" in url:
            return [[1700000000, 1.0, 3.0, 2.0, 2.5, 10.0]]
        return None

    with patch.object(vf, "_get", fake_get):
        rows = vf._coinbase_klines("BTC", "USDT", "1d", 5)
    assert rows and len(rows) == 1
    assert "BTC-USDT" in calls[0] and "BTC-USD" in calls[1]
