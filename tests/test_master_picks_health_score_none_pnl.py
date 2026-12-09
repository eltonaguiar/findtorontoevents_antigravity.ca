"""Regression guard: master-picks health score must survive None P/L fields.

Before 2026-12-09 `calculate_health_score` compared `pick.get("pnl_percent", 0)`
with numeric thresholds while iterating active picks, whose `pnl_percent` is
None by design.  `pick.get` returned the stored None (the key exists), so the
comparison raised

    TypeError: '>' not supported between instances of 'NoneType' and 'int'

inside `format_health_embed`, `send_master_picks_health_score` swallowed it as
`Error sending master-picks health score: ...`, `send_health_score.py` logged
a warning and exited 0.  Result: green job, no Discord post, ever.
"""

from pathlib import Path
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from signal_aggregator import master_picks_tracker as mpt


def _pick(pnl="__unset__", **overrides):
    pick = {
        "id": "TEST_1",
        "timestamp": mpt.datetime.utcnow().isoformat(),
        "symbol": "BTCUSDT",
        "direction": "LONG",
        "entry_price": 85000.0,
        "tp_price": 90000.0,
        "sl_price": 82000.0,
        "confidence": 0.8,
        "systems": ["test"],
        "status": "active",
    }
    if pnl != "__unset__":
        pick["pnl_percent"] = pnl
    pick.update(overrides)
    return pick


def _tracker(active=(), history=()):
    tracker = mpt.MasterPicksTracker.__new__(mpt.MasterPicksTracker)
    tracker.tracker_data = {
        "version": "1.0",
        "last_updated": mpt.datetime.utcnow().isoformat(),
        "active_picks": list(active),
        "stats": {"total_picks": 0, "winning_picks": 0, "losing_picks": 0, "total_pnl": 0.0},
    }
    tracker.history_data = list(history)
    return tracker


def test_coerce_pnl_handles_none_and_junk():
    assert mpt.coerce_pnl({"pnl_percent": None}) is None
    assert mpt.coerce_pnl({}) is None
    assert mpt.coerce_pnl({"pnl_percent": "abc"}) is None
    assert mpt.coerce_pnl({"pnl_percent": float("nan")}) is None
    assert mpt.coerce_pnl({"pnl_percent": float("inf")}) is None
    assert mpt.coerce_pnl({"pnl_percent": "1.5"}) == 1.5
    assert mpt.coerce_pnl({"pnl_percent": -2}) == -2.0


def test_health_score_with_only_active_none_pnl_picks():
    """The production shape: 5 long-lived active picks, pnl_percent=None."""
    old = (mpt.datetime.utcnow() - mpt.timedelta(days=3)).isoformat()
    tracker = _tracker(active=[_pick(timestamp=old) for _ in range(5)])
    health = tracker.calculate_health_score(days=7)
    assert health["total_trades"] == 0
    assert health["grade"] == "N/A (No Data)"


def test_health_score_mixed_none_and_numeric_pnl():
    old = (mpt.datetime.utcnow() - mpt.timedelta(days=3)).isoformat()
    tracker = _tracker(
        active=[_pick(timestamp=old, symbol="ETHUSDT")],
        history=[
            _pick(id="A", pnl_percent=4.0, status="hit_tp"),
            _pick(id="B", pnl_percent=-2.0, status="hit_sl"),
            _pick(id="C", pnl_percent=None, status="expired"),
        ],
    )
    health = tracker.calculate_health_score(days=7)
    # only the two realised trades are scored; the None row and the active pick
    # are excluded rather than counted as flat trades
    assert health["total_trades"] == 2
    assert health["win_rate"] == 50.0
    assert health["overall_score"] > 0


def test_format_health_embed_survives_none_fields():
    old = (mpt.datetime.utcnow() - mpt.timedelta(days=3)).isoformat()
    tracker = _tracker(
        active=[_pick(timestamp=old, entry_price=None, pnl_percent=None)],
        history=[_pick(id="X", pnl_percent=None, status="expired")],
    )
    embed = tracker.format_health_embed()
    assert embed["title"]
    assert "description" in embed


def test_closed_summary_ignores_none_pnl():
    tracker = _tracker(
        history=[
            _pick(id="A", pnl_percent=3.0, status="hit_tp"),
            _pick(id="B", pnl_percent=None, status="expired"),
        ]
    )
    summary = tracker.get_closed_picks_summary(days=7)
    assert summary["total_closed"] == 1
    assert summary["winners"] == 1
    assert summary["win_rate"] == 100.0
