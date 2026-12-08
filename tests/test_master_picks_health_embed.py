"""Regression tests: master-picks health embed must degrade, not raise.

`MasterPick.pnl_percent` is `Optional[float]`: an active pick is `None` until it
closes. `dict.get("pnl_percent", 0)` returns that `None`, so the health-score
metrics died on

    TypeError: '>' not supported between instances of 'NoneType' and 'int'

`picks_router.send_master_picks_health_score()` caught it, logged
"Error sending master-picks health score" and returned False, so
master-picks-health.yml stayed green while #master-picks never got a score.

These tests pin the honest-degradation behaviour: an unscored tracker produces
a valid embed saying "n/a", never a fabricated 50/100 and never an exception.
"""

from datetime import datetime, timedelta

import pytest

from signal_aggregator import master_picks_tracker as mpt


@pytest.fixture
def tracker(tmp_path, monkeypatch):
    """A tracker backed by temp files, so tests never touch repo data."""
    monkeypatch.setattr(mpt, "TRACKER_FILE", tmp_path / "master_picks_tracker.json")
    monkeypatch.setattr(mpt, "HISTORY_FILE", tmp_path / "master_picks_history.json")
    return mpt.MasterPicksTracker()


def _pick(symbol="BTCUSDT", pnl=None, hours_old=3, status="active"):
    """Build a tracked pick dict. `pnl=None` mirrors an unclosed pick."""
    ts = (datetime.utcnow() - timedelta(hours=hours_old)).isoformat()
    return {
        "id": f"{symbol}_{hours_old}h",
        "timestamp": ts,
        "symbol": symbol,
        "direction": "LONG",
        "entry_price": 50000.0,
        "tp_price": 55000.0,
        "sl_price": 48000.0,
        "confidence": 80.0,
        "systems": ["alpha_engine"],
        "status": status,
        "exit_price": None,
        "exit_time": None,
        "pnl_percent": pnl,
        "notes": "",
    }


def test_format_health_embed_empty_tracker_returns_embed(tracker):
    """Zero-row tracker: an embed comes back, no exception."""
    embed = tracker.format_health_embed()

    assert isinstance(embed, dict)
    assert "Master-Picks Health Score" in embed["title"]
    assert "n/a" in embed["description"]
    assert "no tracked picks yet" in embed["description"]
    assert embed["color"] == 0x95a5a6
    assert embed["fields"]  # active + component sections still render


def test_health_score_is_not_fabricated_without_pnl(tracker):
    """No scored picks => overall_score is None, never a made-up neutral 50."""
    health = tracker.calculate_health_score(days=7)

    assert health["overall_score"] is None
    assert health["total_trades"] == 0
    assert health["components"]["win_rate_score"] is None


def test_format_health_embed_active_picks_without_pnl(tracker):
    """The exact CI failure: active picks exist, all carry pnl_percent=None."""
    tracker.tracker_data["active_picks"] = [
        _pick("BTCUSDT", pnl=None, hours_old=3),
        _pick("ETHUSDT", pnl=None, hours_old=5),
    ]

    embed = tracker.format_health_embed()  # used to raise TypeError

    assert isinstance(embed, dict)
    assert embed["color"] == 0x95a5a6
    assert "n/a" in embed["description"]
    assert "2 tracked pick(s)" in embed["description"]
    # The active-picks field still reports the picks themselves
    assert any("Active Picks" in f["name"] for f in embed["fields"])


def test_format_health_embed_mixes_scored_and_unscored(tracker):
    """Scored picks drive the score; unscored ones are reported, not scored."""
    tracker.tracker_data["active_picks"] = [
        _pick("BTCUSDT", pnl=4.0, hours_old=3),
        _pick("ETHUSDT", pnl=-2.0, hours_old=4),
        _pick("SOLUSDT", pnl=None, hours_old=5),
    ]

    health = tracker.calculate_health_score(days=7)
    assert health["overall_score"] is not None
    assert health["total_trades"] == 2
    assert health["tracked_picks"] == 3
    assert health["unscored_picks"] == 1
    assert health["win_rate"] == 50.0

    embed = tracker.format_health_embed()
    assert isinstance(embed, dict)
    assert "1 of 3 tracked pick(s) have no realized P/L yet" in embed["description"]


def test_closed_picks_summary_handles_unknown_pnl(tracker):
    """Closed picks with pnl_percent=None are counted but never compared."""
    tracker.history_data = [
        _pick("BTCUSDT", pnl=None, hours_old=2, status="expired"),
        _pick("ETHUSDT", pnl=None, hours_old=4, status="hit_sl"),
    ]

    summary = tracker.get_closed_picks_summary(days=7)

    assert summary["total_closed"] == 2
    assert summary["scored_closed"] == 0
    assert summary["unscored_closed"] == 2
    assert summary["win_rate"] is None
    assert summary["profit_factor"] is None

    # And the embed built from it must still render
    embed = tracker.format_health_embed()
    assert isinstance(embed, dict)
    assert any("Closed Picks Summary" in f["name"] for f in embed["fields"])
    assert "no recorded P/L" in embed["fields"][-2]["value"] or any(
        "no recorded P/L" in f["value"] for f in embed["fields"]
    )


def test_get_pnl_percent_rejects_non_numbers():
    """Coercion helper: None, NaN/inf and junk all mean "unscored"."""
    assert mpt.get_pnl_percent({"pnl_percent": None}) is None
    assert mpt.get_pnl_percent({}) is None
    assert mpt.get_pnl_percent({"pnl_percent": "abc"}) is None
    assert mpt.get_pnl_percent({"pnl_percent": float("nan")}) is None
    assert mpt.get_pnl_percent({"pnl_percent": float("inf")}) is None
    assert mpt.get_pnl_percent({"pnl_percent": "2.5"}) == 2.5
    assert mpt.get_pnl_percent({"pnl_percent": 0}) == 0.0
