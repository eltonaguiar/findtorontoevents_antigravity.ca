"""Offline tests for tools/ml_models/keyless_crypto_bars.py.

Every network path is exercised through the injectable ``getter`` so the
suite makes zero HTTP calls.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools.ml_models import keyless_crypto_bars as kcb  # noqa: E402


HOUR = 3_600_000
BASE = 1_700_000_000_000 - (1_700_000_000_000 % HOUR)


def _binance_row(ts, close=100.0):
    return [ts, str(close), str(close + 1), str(close - 1), str(close + 0.5),
            "10.0", ts + HOUR - 1, "1000", 10, "5", "500", "0"]


def _binance_page(n, end_ts):
    """Rows ascending like the real API, n bars ending at end_ts."""
    return [_binance_row(end_ts - (n - 1 - i) * HOUR) for i in range(n)]


class FakeBinance:
    """Serves a fixed series of ascending bars from a list, paging backward."""

    def __init__(self, rows, fail_hosts=None, fail_payload=None):
        self.rows = rows  # ascending
        self.fail_hosts = set(fail_hosts or [])
        self.fail_payload = fail_payload
        self.calls = []

    def __call__(self, url, params):
        self.calls.append((url, dict(params)))
        for host in self.fail_hosts:
            if url.startswith(host):
                raise ConnectionError(f"geo-blocked: {host}")
        if self.fail_payload is not None and url.startswith(
                tuple(h for h in self.fail_payload)):
            return self.fail_payload[url.split('/')[2]]
        limit = int(params.get("limit", 1000))
        end = int(params["endTime"]) if "endTime" in params else self.rows[-1][0]
        eligible = [r for r in self.rows if int(r[0]) <= end]
        return eligible[-limit:]


def test_parse_binance_klines_schema_and_index():
    rows = [
        _binance_row(BASE + HOUR, close=101.0),
        _binance_row(BASE, close=100.0),
        _binance_row(BASE, close=99.0),  # duplicate timestamp - first wins
    ]
    df = kcb.parse_binance_klines(rows)
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert df.index.name == "timestamp"
    assert str(df.index.tz) == "UTC"
    assert len(df) == 2
    assert df.index[0] < df.index[1]
    assert df["close"].iloc[0] == 100.5  # first occurrence retained


def test_parse_binance_klines_empty_and_short_rows():
    assert kcb.parse_binance_klines([]).empty
    # rows shorter than 6 fields are skipped rather than raising
    assert kcb.parse_binance_klines([["1", "2", "3"]]).empty


def test_parse_okx_candles_maps_newest_first_payload():
    okx = [
        [str(BASE + HOUR), "101", "102", "100", "100.5", "12", "0", "0", "1"],
        [str(BASE), "100", "101", "99", "100", "11", "0", "0", "1"],
    ]
    df = kcb.parse_okx_candles(okx)
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert len(df) == 2
    assert df.index[0] < df.index[1]
    assert df["close"].iloc[-1] == 100.5


def test_fetch_binance_klines_paginates_and_dedupes():
    rows = _binance_page(2500, BASE + 2500 * HOUR)
    getter = FakeBinance(rows)
    df = kcb.fetch_binance_klines("BTCUSDT", "1h", 2500, getter=getter, sleep=lambda s: None)
    assert len(df) == 2500
    assert df.index.is_monotonic_increasing
    assert not df.index.duplicated().any()
    assert len(getter.calls) == 3  # 1000 + 1000 + 500
    assert getter.calls[0][0].endswith("/api/v3/klines")


def test_fetch_binance_klines_rotates_mirrors_on_failure():
    rows = _binance_page(1200, BASE + 1200 * HOUR)
    getter = FakeBinance(rows, fail_hosts={"https://api.binance.com"})
    df = kcb.fetch_binance_klines("BTCUSDT", "1h", 1200, getter=getter, sleep=lambda s: None)
    assert len(df) == 1200
    hosts = {c[0].split("/")[2] for c in getter.calls}
    assert "api1.binance.com" in hosts
    assert hosts - {"api.binance.com", "api1.binance.com", "api2.binance.com",
                    "api3.binance.com", "api4.binance.com"} == set()


def test_fetch_binance_klines_futures_market_uses_fapi_path():
    rows = _binance_page(50, BASE + 50 * HOUR)
    getter = FakeBinance(rows)
    df = kcb.fetch_binance_klines(
        "BTCUSDT", "1h", 50, market="futures", getter=getter, sleep=lambda s: None
    )
    assert len(df) == 50
    assert getter.calls[0][0].endswith("/fapi/v1/klines")


def test_fetch_binance_klines_respects_end_time():
    rows = _binance_page(500, BASE + 500 * HOUR)
    getter = FakeBinance(rows)
    df = kcb.fetch_binance_klines(
        "BTCUSDT", "1h", 100, end_time_ms=BASE + 100 * HOUR,
        getter=getter, sleep=lambda s: None,
    )
    assert len(df) == 100
    assert df.index.max().value // 1_000_000 == BASE + 100 * HOUR


def test_fetch_okx_klines_paginates_backward_with_after():
    # OKX history API returns newest first, max 100 rows per page, takes `after`.
    # 450 bars forces > 300 (the /candles cap) so the history endpoint is used.
    total = 450
    all_rows = [
        [str(BASE + (i + 1) * HOUR), "100", "101", "99", "100.5", "1", "0", "0", "1"]
        for i in range(total)
    ]
    newest_first = sorted(all_rows, key=lambda r: int(r[0]), reverse=True)

    calls = []

    def getter(url, params):
        calls.append((url, dict(params)))
        limit = int(params["limit"])
        after = int(params["after"]) if "after" in params else None
        pool = [r for r in newest_first if after is None or int(r[0]) < after]
        return {"code": "0", "msg": "", "data": pool[:limit]}

    df = kcb.fetch_okx_klines("BTCUSDT", "1h", total, getter=getter, sleep=lambda s: None)
    assert len(df) == total
    assert df.index.is_monotonic_increasing
    assert calls[0][0].endswith("/api/v5/market/candles")
    assert any(c[0].endswith("/api/v5/market/history-candles") for c in calls)


def test_fetch_okx_klines_raises_on_nonzero_code():
    def getter(url, params):
        return {"code": "51001", "msg": "Instrument ID does not exist", "data": []}

    with pytest.raises(kcb.KlineError):
        kcb.fetch_okx_klines("NOPEUSDT", "1h", 10, getter=getter, sleep=lambda s: None)


def test_fetch_klines_keyless_falls_back_to_futures_then_okx():
    # Spot and futures answer 451/error via bad payload -> OKX supplies data.
    okx_rows = [
        [str(BASE + (i + 1) * HOUR), "100", "101", "99", "100.5", "1", "0", "0", "1"]
        for i in range(30)
    ]
    okx_newest = sorted(okx_rows, key=lambda r: int(r[0]), reverse=True)

    def getter(url, params):
        if "/api/v3/klines" in url or "/fapi/v1/klines" in url:
            raise ConnectionError("451 geo-blocked")
        return {"code": "0", "msg": "", "data": okx_newest[: int(params["limit"])]}

    df = kcb.fetch_klines_keyless("BTCUSDT", "1h", 30, getter=getter, sleep=lambda s: None)
    assert len(df) == 30
    assert df.index.is_monotonic_increasing


def test_fetch_klines_keyless_raises_when_every_provider_errors():
    def getter(url, params):
        raise ConnectionError("offline")

    with pytest.raises(kcb.KlineError) as exc:
        kcb.fetch_klines_keyless("BTCUSDT", "1h", 10, getter=getter, sleep=lambda s: None)
    assert "all keyless providers failed" in str(exc.value)


def test_fetch_klines_keyless_uses_futures_when_spot_empty():
    fut_rows = _binance_page(40, BASE + 40 * HOUR)

    def getter(url, params):
        if "/api/v3/klines" in url:
            return []  # spot knows nothing
        if "/fapi/v1/klines" in url:
            return fut_rows
        raise AssertionError("OKX should not be tried when futures answered")

    df = kcb.fetch_klines_keyless("BTCUSDT", "1h", 40, getter=getter, sleep=lambda s: None)
    assert len(df) == 40


def test_cache_roundtrip_uses_trainer_layout(tmp_path):
    df = kcb.parse_binance_klines(_binance_page(20, BASE + 20 * HOUR))
    path = kcb.write_cache(df, tmp_path, "BTCUSDT", "1h", 20)
    assert path.name == "BTCUSDT_1h_20.parquet"
    back = kcb.read_cache(tmp_path, "BTCUSDT", "1h", 20)
    assert back is not None and len(back) == 20
    assert kcb.read_cache(tmp_path, "BTCUSDT", "1h", 999) is None


def test_trainer_cache_dir_points_at_data_fetcher_location():
    assert kcb.trainer_cache_dir(REPO_ROOT).as_posix().endswith(
        "ml_crypto_predictor/enhanced_models/data/klines"
    )
