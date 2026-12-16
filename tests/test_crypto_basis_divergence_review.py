"""Offline tests for tools/crypto_basis_divergence_review.py (#2396)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

from crypto_basis_divergence_review import classify_divergences  # noqa: E402

T0 = 1609459200000  # 2021-01-01 00:00:00 UTC


def _bar(open_px: float, close_px: float):
    return {"open_time": T0, "open": open_px, "close": close_px}


def test_no_divergence_returns_zero_flags():
    perp = {T0: _bar(100.0, 100.1)}
    mark = {T0: _bar(100.0, 100.0)}
    res = classify_divergences(perp, mark, {})
    assert res["flagged_count"] == 0
    assert res["verdict"] == "NO_DIVERGENCE_GT_THRESHOLD"


def test_fast_market_wick_is_classified_real_dislocation():
    perp = {T0: _bar(100.0, 101.2)}   # +1.2% 1m move
    mark = {T0: _bar(100.0, 100.3)}   # mark dampens wick -> >0.5% gap
    spot = {T0: _bar(100.0, 100.25)}
    res = classify_divergences(perp, mark, spot)
    assert res["flagged_count"] == 1
    assert res["fast_market_count"] == 1
    assert res["isolated_unexplained_count"] == 0
    assert res["verdict"] == "REAL_FAST_MARKET_DISLOCATION"
    assert res["examples"][0]["perp_vs_mark_pct"] > 0.5


def test_spot_perp_basis_spike_tagged_when_spot_mark_calm():
    perp = {T0: _bar(101.0, 101.1)}   # flat 1m move, but perp close 1% above spot/mark
    mark = {T0: _bar(100.0, 100.0)}
    spot = {T0: _bar(100.0, 100.01)}
    res = classify_divergences(perp, mark, spot)
    assert res["flagged_count"] == 1
    assert res["spot_perp_basis_spike_count"] == 1
    assert res["fast_market_count"] == 0
    assert res["verdict"] == "REAL_FAST_MARKET_DISLOCATION"


def test_volatility_cluster_carryover_tagged_after_big_move():
    perp = {
        T0: _bar(100.0, 101.0),
        T0 + 60_000: _bar(101.0, 100.95),
    }
    mark = {
        T0: _bar(100.0, 100.2),
        T0 + 60_000: _bar(100.2, 100.3),
    }
    spot = {
        T0: _bar(100.0, 100.2),
        T0 + 60_000: _bar(100.2, 100.3),
    }
    res = classify_divergences(perp, mark, spot)
    assert res["flagged_count"] == 2
    assert res["fast_market_count"] == 2
    assert res["isolated_unexplained_count"] == 0
    assert "volatility_cluster_carryover" in res["examples"][1]["tags"]


def test_flat_market_isolated_gap_is_data_quality_suspect():
    perp = {T0: _bar(101.0, 101.0)}
    mark = {T0: _bar(100.0, 100.0)}
    spot = {T0: _bar(100.0, 101.0)}
    res = classify_divergences(perp, mark, spot)
    assert res["flagged_count"] == 1
    assert res["isolated_unexplained_count"] == 1
    assert res["verdict"] == "DATA_QUALITY_SUSPECT"


def test_mostly_fast_market_with_one_isolated_outlier():
    perp = {T0: _bar(101.0, 101.0)}
    mark = {T0: _bar(100.0, 100.0)}
    spot = {T0: _bar(100.0, 101.0)}
    for i in range(1, 21):
        ts = T0 + i * 600_000
        perp[ts] = _bar(100.0, 101.0)
        mark[ts] = _bar(100.0, 100.1)
        spot[ts] = _bar(100.0, 100.2)
    res = classify_divergences(perp, mark, spot)
    assert res["flagged_count"] == 21
    assert res["fast_market_count"] == 20
    assert res["isolated_unexplained_count"] == 1
    assert res["verdict"] == "MOSTLY_FAST_MARKET_WITH_ISOLATED_OUTLIERS"
