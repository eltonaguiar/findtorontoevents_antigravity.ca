"""Auto-expired zero-PnL rows must be published as FLAT, not silently dropped.

Regression guard for updates/2026-11-27-flat-rows-published.md: the dashboard
comment claimed expired rows were "kept in the payload for transparency" while
`_build_recent_closed_picks()` only ever received `resolved_closed`.
"""
import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from audit_trail.dashboard_generator import (  # noqa: E402
    _as_flat_expired_row,
    _build_recent_closed_picks,
    _is_auto_expired_pick,
    _is_valid_resolved_pick,
)


def _time_exit_zero_pick():
    return {
        "id": "flat-1",
        "symbol": "EURUSD=X",
        "strategy": "forex_zscore_200d_fade",
        "asset_class": "FOREX",
        "direction": "LONG",
        "entry_price": 1.09,
        "take_profit": 1.10,
        "stop_loss": 1.08,
        "exit_price": 1.09,
        "pnl_pct": 0,
        "status": "TIME_EXIT",
        "exit_reason": "time_exit",
        "closed_at": "2026-11-27T00:00:00Z",
        "timestamp": "2026-11-27T00:00:00Z",
    }


def _real_win():
    return {
        "id": "win-1",
        "symbol": "SPY",
        "strategy": "cta_golden_cross",
        "asset_class": "ETF",
        "direction": "LONG",
        "entry_price": 700.0,
        "take_profit": 720.0,
        "stop_loss": 690.0,
        "exit_price": 715.0,
        "pnl_pct": 2.14,
        "status": "WON",
        "exit_reason": "TP_HIT",
        "closed_at": "2026-11-26T00:00:00Z",
        "timestamp": "2026-11-26T00:00:00Z",
    }


def test_zero_pnl_time_exit_is_auto_expired():
    assert _is_auto_expired_pick(_time_exit_zero_pick()) is True


def test_flat_relabel():
    row = _time_exit_zero_pick()
    flat = _as_flat_expired_row(row)
    assert flat["status"] == "FLAT"
    assert flat["exit_reason"] == "EXPIRED"
    assert flat["pnl_pct"] == 0.0
    assert flat["_flat"] is True


def test_flat_row_does_not_mutate_input():
    row = _time_exit_zero_pick()
    before = copy.deepcopy(row)
    _as_flat_expired_row(row)
    assert row == before


def test_flat_row_stays_out_of_scoring():
    flat = _as_flat_expired_row(_time_exit_zero_pick())
    assert _is_valid_resolved_pick(flat) is False


def test_flat_row_reaches_the_published_list():
    flat = _as_flat_expired_row(_time_exit_zero_pick())
    published = _build_recent_closed_picks(
        [flat, _real_win()], max_picks=10, reserved_slots=0
    )
    statuses = {p.get("status") for p in published}
    assert "FLAT" in statuses, f"FLAT row was dropped: {statuses}"
    assert "WON" in statuses
    flat_ids = [p["id"] for p in published if p.get("status") == "FLAT"]
    assert flat_ids == ["flat-1"]
