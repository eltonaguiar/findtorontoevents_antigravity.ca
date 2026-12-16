"""Offline tests for tools/defillama_basis_snapshot.py (issue #2396)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import defillama_basis_snapshot as D  # noqa: E402


def test_summarise_pool_chart_basic():
    chart = {"status": "success", "data": [
        {"timestamp": "2026-12-14T23:01:00.000Z", "apy": 2.0, "apyBase": 2.0},
        {"timestamp": "2026-12-15T23:01:00.000Z", "apy": 4.0, "apyBase": 4.0},
        {"timestamp": "2026-12-16T13:01:00.000Z", "apy": float("nan"), "apyBase": None},
    ]}
    s = D.summarise_pool_chart("pid", chart)
    assert s["rows"] == 3
    assert s["first"].startswith("2026-12-14")
    assert s["last"].startswith("2026-12-16")
    assert s["apy_last"] is None
    assert s["apy_mean"] == 3.0
    assert s["apy_min"] == 2.0 and s["apy_max"] == 4.0


def test_summarise_pool_chart_empty():
    s = D.summarise_pool_chart("pid", {"status": "success", "data": []})
    assert s["rows"] == 0
    assert s["apy_mean"] is None


def test_binance_premium_uses_mark_price():
    prem = [
        {"symbol": "BTCUSDT", "markPrice": "100000", "indexPrice": "99990"},
        {"symbol": "ETHUSDT", "markPrice": "3000", "indexPrice": "2999"},
        {"symbol": "BNBUSDT", "markPrice": "600", "indexPrice": "599"},
    ]
    out = D._binance_premium(prem)
    assert out["BTC"] == 100000.0
    assert out["ETH"] == 3000.0
    assert "BNB" in out


def test_emit_live_basis_bp():
    v = D._emit_live({"BTC": 100000.0}, {"BTC": 99950.0}, "test")
    assert abs(v["BTC"]["basis_bp"] + 5.0) < 1e-6  # 99950/100000 - 1 = -5 bp


def test_fetch_live_basis_survives_venue_failure():
    def fake(url):
        if url == D.LIVE_ENDPOINTS["binance"]:
            raise RuntimeError("spot down")
        if url == D.LIVE_ENDPOINTS["binance_futures_premium"]:
            return [{"symbol": "BTCUSDT", "markPrice": "99990"}]
        if url == D.LIVE_ENDPOINTS["bybit"]:
            return {"result": {"list": [{"symbol": "BTCUSDT", "lastPrice": "99980"}]}}
        if url == D.LIVE_ENDPOINTS["okx_btc_swap"]:
            return {"data": [{"instId": "BTC-USDT-SWAP", "last": "99970"}]}
        raise RuntimeError("unexpected " + url)

    live = D.fetch_live_basis(get_json=fake)
    assert "binance_spot" in live["errors"]
    # No spot price means no basis can be computed for any venue.
    assert all(not rows for rows in live["venues"].values())
    assert "bybit" not in live["errors"] and "okx" not in live["errors"]


def test_fetch_live_basis_keeps_good_venues():
    def fake(url):
        if url == D.LIVE_ENDPOINTS["binance"]:
            return [{"symbol": "BTCUSDT", "price": "100000"}]
        if url == D.LIVE_ENDPOINTS["binance_futures_premium"]:
            return [{"symbol": "BTCUSDT", "markPrice": "99990"}]
        if url == D.LIVE_ENDPOINTS["bybit"]:
            return {"result": {"list": [{"symbol": "BTCUSDT", "lastPrice": "99980"}]}}
        if url == D.LIVE_ENDPOINTS["okx_btc_swap"]:
            raise RuntimeError("okx down")
        raise RuntimeError("unexpected " + url)

    live = D.fetch_live_basis(get_json=fake)
    assert live["venues"]["binance"]["BTC"]["basis_bp"] == -1.0
    assert live["venues"]["bybit"]["BTC"]["basis_bp"] == -2.0
    assert "okx" in live["errors"]


def test_build_snapshot_records_pool_errors():
    def fake(url):
        if "chart/pid1" in url:
            return {"status": "success", "data": [
                {"timestamp": "2026-12-16T00:00:00Z", "apy": 3.5},
            ]}
        if "chart/pid2" in url:
            raise RuntimeError("404")
        raise RuntimeError("offline")

    snap = D.build_snapshot(get_json=fake, pool_ids=["pid1", "pid2"])
    assert snap["defillama"]["pools"]["pid1"]["apy_last"] == 3.5
    assert "pid2" in snap["defillama"]["errors"]
    assert "note" in snap and "collateral" in snap["note"]
