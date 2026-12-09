"""FU_MULTI_TREND engine: the pooled 50/200 SMA rule must reproduce its ledger.

These tests are offline: they exercise the pure functions on synthetic series so
a break in the crossing/cost/window contract fails here rather than silently
changing a published statistic.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from alpha_engine.fu_multi_trend import (  # noqa: E402
    COST_BPS_RT, WINDOW_START, compute_stats, pooled_trades, sma)


def _series(prices, start="2020-01-01"):
    from datetime import date, timedelta
    d0 = date(*(int(x) for x in start.split("-")))
    dates = [(d0 + timedelta(days=i)).isoformat() for i in range(len(prices))]
    return {"dates": dates, "closes": [float(p) for p in prices], "source": "test"}


def _sma_series(n, fast, slow, up_after, length=400):
    """Closes engineered so SMA(fast) crosses above SMA(slow) at index `up_after`."""
    px = [100.0] * length
    for i in range(length):
        px[i] = 100.0 if i < up_after else 100.0 + (i - up_after) * 2.0
    return px


def test_sma_matches_rolling_mean():
    xs = [float(i) for i in range(10)]
    out = sma(xs, 3)
    assert out[:2] == [None, None]
    assert out[2] == pytest.approx(1.0)   # 0+1+2 / 3
    assert out[-1] == pytest.approx(8.0)  # 7+8+9 / 3


def test_entry_at_golden_cross_exit_at_death_cross():
    # Rise then fall so SMA50 crosses above SMA200 and later below it.
    px = [100.0] * 260 + [100.0 + i for i in range(1, 61)] + [160.0 - 2 * i for i in range(1, 61)]
    trades = pooled_trades({"X": _series(px, start="2010-01-04")})
    assert len(trades) == 1
    t = trades[0]
    assert t["instrument"] == "X" and t["direction"] == "BUY"
    # entry is the first bar where the fast mean is above the slow one
    assert t["entry_ts"] < t["exit_ts"]
    assert t["net_pct"] == pytest.approx(t["gross_pct"] - COST_BPS_RT / 100.0, abs=1e-6)


def test_cost_is_applied_at_the_measured_ten_bps():
    px = [100.0] * 260 + [100.0 + i for i in range(1, 61)] + [160.0 - 2 * i for i in range(1, 61)]
    t = pooled_trades({"X": _series(px, start="2010-01-04")})[0]
    assert pytest.approx(10.0) == COST_BPS_RT
    assert t["net_pct"] == pytest.approx(t["gross_pct"] - 0.10, abs=1e-9)
    assert t["cost_bps_rt"] == 10.0


def test_window_drops_earlier_crosses():
    px = [100.0] * 260 + [100.0 + i for i in range(1, 61)] + [160.0 - 2 * i for i in range(1, 61)]
    blob = {"X": _series(px, start="2010-01-04")}
    allt = pooled_trades(blob, window_start="1900-01-01")
    kept = pooled_trades(blob, window_start="2010-01-01")
    dropped = pooled_trades(blob, window_start="2011-01-01")
    # the single trade enters 2010-09-21: a 2010 cut keeps it, a 2011 cut removes it
    assert len(allt) == 1 and len(kept) == 1 and dropped == []


def test_window_constant_is_the_published_common_start():
    assert WINDOW_START == "2004-09-30"


def test_open_position_is_marked_and_excluded_from_stats():
    # Rise and never cross back: one open position, no closed fills.
    px = [100.0] * 260 + [100.0 + i for i in range(1, 200)]
    trades = pooled_trades({"X": _series(px, start="2010-01-04")})
    assert len(trades) == 1
    assert trades[0]["status"] == "OPEN"
    assert compute_stats(trades)["n"] == 0


def test_stats_reproduce_mean_t_and_pf():
    trades = [{"net_pct": v} for v in (10.0, -5.0, 5.0, 0.0)]
    s = compute_stats(trades)
    assert s["n"] == 4
    assert s["mean_net_pct"] == pytest.approx(2.5)
    # sample sd = 6.4549722..., t = 2.5 / (sd/2) = 0.7745966...
    assert s["t_stat"] == pytest.approx(0.7745966, abs=1e-6)
    assert s["pf"] == pytest.approx(15.0 / 5.0)
    assert s["win_rate_pct"] == pytest.approx(50.0)


def test_one_leg_per_market_no_cross_market_pooling_of_positions():
    px = [100.0] * 260 + [100.0 + i for i in range(1, 61)]
    trades = pooled_trades({"A": _series(px, start="2010-01-04"),
                            "B": _series(px, start="2010-01-04")})
    assert len(trades) == 2
    assert {t["instrument"] for t in trades} == {"A", "B"}
    assert all(t["status"] == "OPEN" for t in trades)
