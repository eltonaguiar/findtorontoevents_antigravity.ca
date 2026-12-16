"""Offline tests for tools/crypto_basis_gate4_proxy.py (#2396 Gate 4)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.crypto_basis_gate4_proxy import (  # noqa: E402
    BASELINE_COLLATERAL_YIELD_BPS,
    PROXY_LABEL,
    apy_pct_to_bps,
    build_report,
    discover_pool,
    monthly_sensitivity,
    parse_chart_points,
    parse_fred_dgs3mo,
)


def _pools_fixture():
    return {
        "status": "success",
        "data": [
            {"project": "aave-v3", "chain": "Ethereum", "symbol": "USDT",
             "pool": "usdt-small", "tvlUsd": 1_000_000, "apy": 2.5},
            {"project": "aave-v3", "chain": "Ethereum", "symbol": "USDT",
             "pool": "usdt-big", "tvlUsd": 300_000_000, "apy": 2.62},
            {"project": "compound-v3", "chain": "Ethereum", "symbol": "USDT",
             "pool": "comp-usdt", "tvlUsd": 900_000_000, "apy": 2.4},
            {"project": "aave-v3", "chain": "Base", "symbol": "USDC",
             "pool": "base-usdc", "tvlUsd": 500_000_000, "apy": 3.5},
            {"project": "aave-v3", "chain": "Ethereum", "symbol": "USDC",
             "pool": "eth-usdc", "tvlUsd": 200_000_000, "apy": 3.53},
        ],
    }


def _daily_points(year: int, month: int, days: int, apy: float):
    return [
        {"timestamp": f"{year:04d}-{month:02d}-{d:02d}T00:00:00Z", "apy": apy}
        for d in range(1, days + 1)
    ]


def test_discover_pool_filters_project_chain_symbol_and_picks_largest_tvl():
    pool = discover_pool(_pools_fixture(), symbol="USDT")
    assert pool["pool"] == "usdt-big"
    assert pool["tvl_usd"] == 300_000_000
    assert discover_pool(_pools_fixture(), symbol="USDC")["pool"] == "eth-usdc"
    assert discover_pool(_pools_fixture(), symbol="DAI") is None
    assert discover_pool({"data": []}, symbol="USDT") is None


def test_parse_chart_points_dedupes_skips_bad_rows_and_falls_back_to_apy_base():
    payload = {
        "data": [
            {"timestamp": "2024-01-02T12:00:00Z", "apy": 3.0, "apyBase": 2.8},
            {"timestamp": "2024-01-01T12:00:00Z", "apy": None, "apyBase": 2.5},
            {"timestamp": "2024-01-02T23:00:00Z", "apy": 3.2},
            {"timestamp": "not-a-date", "apy": 4.0},
            {"timestamp": "2024-01-03T00:00:00Z", "apy": None, "apyBase": None},
            {"timestamp": "2024-01-04T00:00:00Z", "apy": -1.0},
        ]
    }
    pts = parse_chart_points(payload)
    assert [p["date"] for p in pts] == ["2024-01-01", "2024-01-02"]
    assert pts[0]["apy_pct"] == 2.5
    assert pts[1]["apy_pct"] == 3.2
    assert parse_chart_points(None) == []


def test_parse_fred_dgs3mo_skips_header_and_missing_dots():
    text = "DATE,DGS3MO\n2024-01-01,.\n2024-01-02,5.25\n2024-01-03,5.30\nBAD,1.0\n"
    pts = parse_fred_dgs3mo(text)
    assert pts == [
        {"date": "2024-01-02", "apy_pct": 5.25},
        {"date": "2024-01-03", "apy_pct": 5.30},
    ]


def test_apy_to_bps_conversion_exact():
    assert apy_pct_to_bps(3.65, 365) == 365.0
    assert apy_pct_to_bps(3.65, 31) == 31.0
    assert apy_pct_to_bps(0.0, 31) == 0.0


def _parsed(year: int, month: int, days: int, apy: float):
    return [
        {"date": f"{year:04d}-{month:02d}-{d:02d}", "apy_pct": apy}
        for d in range(1, days + 1)
    ]


def test_monthly_sensitivity_flags_partial_months_and_scales_full_months():
    jan = _parsed(2024, 1, 31, 3.65)
    feb_partial = _parsed(2024, 2, 20, 3.65)
    feb_full = _parsed(2024, 2, 29, 3.65)
    months = monthly_sensitivity(jan + feb_partial, "2024-01", "2024-02")
    assert months[0]["complete"] is True
    assert months[0]["full_month_equivalent_bps"] == 31.0
    assert months[1]["complete"] is False
    assert months[1]["full_month_equivalent_bps"] is None
    leap = monthly_sensitivity(feb_full, "2024-02", "2024-02")
    assert leap[0]["complete"] is True
    assert leap[0]["days_in_month"] == 29


def test_build_report_keeps_zero_baseline_and_labels_proxy_sensitivity_only():
    charts = {
        "USDT": {"data": _daily_points(2024, 1, 31, 3.65) + _daily_points(2024, 2, 29, 2.92)},
        "USDC": None,
    }
    rep = build_report(
        _pools_fixture(),
        charts,
        "DATE,DGS3MO\n2024-01-02,5.25\n",
        generated_at="2026-12-16T20:50:00Z",
    )
    assert rep["baseline_collateral_yield_bps"] == 0.0
    assert BASELINE_COLLATERAL_YIELD_BPS == 0.0
    assert rep["gate4_status"] == "PARTIAL_PROXY_ONLY"
    usdt = rep["proxies"]["USDT"]
    assert usdt["label"] == PROXY_LABEL
    assert usdt["summary"]["n_complete_months"] == 2
    assert usdt["summary"]["first_month"] == "2024-01"
    assert usdt["summary"]["last_month"] == "2024-02"
    assert usdt["summary"]["mean_full_month_bps"] == 27.1
    assert rep["proxies"]["USDC"]["status"] == "DATA_UNAVAILABLE"
    assert rep["cash_benchmark"]["series"] == "FRED_DGS3MO"

    empty = build_report({"data": []}, {}, "", generated_at="2026-12-16T20:50:00Z")
    assert empty["gate4_status"] == "DATA_UNAVAILABLE"
    assert empty["baseline_collateral_yield_bps"] == 0.0
