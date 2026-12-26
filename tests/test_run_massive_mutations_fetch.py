"""Market-data fetch contract for alpha_engine/run_massive_mutations.py.

Why these tests exist: run 51887016019 (Overnight Mutations, 2026-12-26)
failed with HTTP 451 from every api*.binance.com mirror (GitHub US runners are
geo-blocked), CoinGecko 400/429, 0 symbols ready, and the fail-closed exit.
`fetch_candles()` now tries data-api.binance.vision first, then the mirrors,
then Coinbase Exchange, then CoinGecko.

These tests drive the real `fetch_candles()` / URL construction with a fake
`urllib.request.urlopen` (no network) and pin:
  * the exact host order and first URL;
  * backwards paging past Binance's 1000-row cap (the 2000-candle tier);
  * Coinbase Exchange fallback shape + paging (300 rows/request);
  * CoinGecko as last resort with volume 0;
  * fail-closed `[]` when every source fails (no fabricated candles).
"""
from __future__ import annotations

import json
import urllib.error
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import pytest

from alpha_engine import run_massive_mutations as rmm


BINANCE_HOSTS = [
    "data-api.binance.vision",
    "api1.binance.com",
    "api2.binance.com",
    "api3.binance.com",
    "api4.binance.com",
    "api.binance.com",
]


class _FakeResp:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode()

    def read(self):
        return self._body


def _http_451(url):
    return urllib.error.HTTPError(url, 451, "Unavailable For Legal Reasons", {}, None)


def _http_400(url):
    return urllib.error.HTTPError(url, 400, "Bad Request", {}, None)


def _kline(ts, close=100.0):
    return [ts, close, close + 1, close - 1, close, 5.0, ts + 3599999,
            "0", 1, "0", "0", "0"]


def _coinbase_row(ts_s, close=100.0):
    # Coinbase: [time_s, low, high, open, close, volume]
    return [ts_s, close - 1, close + 1, close - 0.5, close, 7.0]


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    rmm._market_cache.clear()
    monkeypatch.setattr(rmm.time, "sleep", lambda *_: None)
    yield
    rmm._market_cache.clear()


@pytest.fixture
def calls(monkeypatch):
    recorded: list = []

    def install(handler):
        def fake_urlopen(req, timeout=None, context=None):
            url = req.full_url if hasattr(req, "full_url") else req
            recorded.append(url)
            return handler(url)
        monkeypatch.setattr(rmm.urllib.request, "urlopen", fake_urlopen)

    install.calls = recorded
    return install


def test_first_source_is_binance_vision_and_url_shape(calls):
    calls(lambda url: _FakeResp([_kline(3600000, 42.0)]))

    candles = rmm.fetch_candles("BTCUSDT", "1h", 100)

    assert len(calls.calls) == 1
    parsed = urlparse(calls.calls[0])
    assert parsed.netloc == "data-api.binance.vision"
    assert parsed.path == "/api/v3/klines"
    qs = parse_qs(parsed.query)
    assert qs["symbol"] == ["BTCUSDT"]
    assert qs["interval"] == ["1h"]
    assert qs["limit"] == ["100"]
    assert candles == [{
        "ts": 3600000, "open": 42.0, "high": 43.0, "low": 41.0,
        "close": 42.0, "volume": 5.0,
    }]


def test_2000_tier_pages_backwards_with_endtime(calls):
    # Binance caps at 1000 rows/request: page 1 is 1000..1999, page 2 ends
    # strictly before page 1's oldest open time.
    first_page = [_kline(3600000 * i) for i in range(1000, 2000)]

    def handler(url):
        qs = parse_qs(urlparse(url).query)
        if "endTime" not in qs:
            return _FakeResp(first_page)
        end_ms = int(qs["endTime"][0])
        second_page = [_kline(3600000 * i) for i in range(0, 1000)]
        assert end_ms <= first_page[0][0]
        return _FakeResp(second_page)

    calls(handler)
    candles = rmm.fetch_candles("ETHUSDT", "1h", 2000)

    assert len(calls.calls) == 2
    assert all("data-api.binance.vision" in u for u in calls.calls)
    qs2 = parse_qs(urlparse(calls.calls[1]).query)
    assert qs2["limit"] == ["1000"]
    assert int(qs2["endTime"][0]) == first_page[0][0] - 1
    assert len(candles) == 2000
    ts = [c["ts"] for c in candles]
    assert ts == sorted(ts) and len(set(ts)) == 2000


def _window_s(url):
    qs = parse_qs(urlparse(url).query)
    start = int(datetime.strptime(qs["start"][0], "%Y-%m-%dT%H:%M:%SZ")
                .replace(tzinfo=timezone.utc).timestamp())
    end = int(datetime.strptime(qs["end"][0], "%Y-%m-%dT%H:%M:%SZ")
              .replace(tzinfo=timezone.utc).timestamp())
    return start, end


def _coinbase_rows_for(url, price=10.0):
    start, end = _window_s(url)
    ts_list = list(range(start, end, 3600))
    # newest-first, as Coinbase sends it
    return _FakeResp([_coinbase_row(t, price) for t in reversed(ts_list)])


def test_all_binance_451_then_coinbase_fallback(calls):
    def handler(url):
        host = urlparse(url).netloc
        if host.endswith("binance.com") or host == "data-api.binance.vision":
            raise _http_451(url)
        if host == "api.exchange.coinbase.com":
            start, end = _window_s(url)
            ts_list = list(range(start, end, 3600))
            # newest-first, as Coinbase sends it; ascending price by time
            return _FakeResp([_coinbase_row(t, 10.0 + i)
                               for i, t in reversed(list(enumerate(ts_list)))])
        raise _http_400(url)

    calls(handler)
    candles = rmm.fetch_candles("AVAXUSDT", "1h", 5)

    hosts = [urlparse(u).netloc for u in calls.calls]
    assert hosts == BINANCE_HOSTS + ["api.exchange.coinbase.com"]
    assert "/products/AVAX-USD/candles" in calls.calls[-1]
    assert "granularity=3600" in calls.calls[-1]
    # sorted oldest-first, with Coinbase columns mapped low/high/open/close
    assert len(candles) == 5
    ts = [c["ts"] for c in candles]
    assert ts == sorted(ts)
    assert candles == [
        {"ts": ts[i], "open": 10.0 + i - 0.5, "high": 10.0 + i + 1,
         "low": 10.0 + i - 1, "close": 10.0 + i, "volume": 7.0}
        for i in range(5)
    ]


def test_coinbase_fallback_pages_300_at_a_time(calls):
    # 500 hourly candles => 300 + 200. Timestamps span the requested windows.
    def handler(url):
        host = urlparse(url).netloc
        if host != "api.exchange.coinbase.com":
            raise _http_451(url)
        return _coinbase_rows_for(url)

    calls(handler)
    candles = rmm.fetch_candles("SOLUSDT", "1h", 500)

    coinbase_calls = [u for u in calls.calls if "coinbase" in u]
    assert len(coinbase_calls) == 2
    assert len(candles) == 500
    ts = [c["ts"] for c in candles]
    assert ts == sorted(ts) and len(set(ts)) == 500


def test_coingecko_is_last_resort_with_zero_volume(calls):
    cg_rows = [[1700000000000, 1, 2, 0.5, 1.5], [1700003600000, 1.5, 3, 1, 2.5]]

    def handler(url):
        host = urlparse(url).netloc
        if host == "api.coingecko.com":
            return _FakeResp(cg_rows)
        if host == "api.exchange.coinbase.com":
            raise _http_400(url)
        raise _http_451(url)

    calls(handler)
    candles = rmm.fetch_candles("BTCUSDT", "1h", 100)

    hosts = [urlparse(u).netloc for u in calls.calls]
    assert hosts[-1] == "api.coingecko.com"
    assert "api.exchange.coinbase.com" in hosts
    assert hosts.index("api.exchange.coinbase.com") < hosts.index("api.coingecko.com")
    assert len(candles) == 2
    assert candles[0] == {
        "ts": 1700000000000, "open": 1.0, "high": 2.0, "low": 0.5,
        "close": 1.5, "volume": 0.0,
    }


def test_all_sources_fail_returns_empty_and_caches_nothing(calls):
    def handler(url):
        raise _http_451(url)

    calls(handler)
    candles = rmm.fetch_candles("DOGEUSDT", "1h", 2000)

    assert candles == []
    assert "DOGEUSDT_1h_2000" not in rmm._market_cache
    hosts = [urlparse(u).netloc for u in calls.calls]
    assert hosts[:6] == BINANCE_HOSTS
    assert hosts[-1] == "api.coingecko.com"


def test_run_evolution_fails_closed_when_no_source_returns_data(monkeypatch):
    monkeypatch.setattr(rmm, "fetch_candles", lambda *a, **k: [])
    assert rmm.run_evolution() is None
