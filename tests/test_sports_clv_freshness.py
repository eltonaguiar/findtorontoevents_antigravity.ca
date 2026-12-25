"""Offline tests for live-monitor/sports_clv_freshness.py.

The gate exists because a green check that cannot go red let the CLV pipeline
die silently for 86 days. These tests pin the SQL window and the verdict.
"""

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_LM = os.path.join(os.path.dirname(_HERE), "live-monitor")
if _LM not in sys.path:
    sys.path.insert(0, _LM)

import sports_clv_freshness as f  # noqa: E402


def test_query_defaults_match_the_2026_05_09_report():
    sql, params = f.build_query(25, None)
    assert "INTERVAL %s HOUR" in sql
    assert params == (25,)
    assert "bookmaker_key" not in sql


def test_query_narrowed_to_the_sharp_book():
    sql, params = f.build_query(25, "pinnacle")
    assert "AND bookmaker_key = %s" in sql
    assert params == (25, "pinnacle")


def test_query_rejects_a_non_positive_window():
    with pytest.raises(ValueError):
        f.build_query(0, None)


def test_verdict_fresh():
    r = f.evaluate({"n": 4, "oldest": "2026-12-13 18:00:00",
                    "newest": "2026-12-13 18:55:00"}, 1, 25, "pinnacle")
    assert r["ok"] is True and r["verdict"] == "fresh"
    assert "4 row(s)" in r["message"]


def test_verdict_stale_is_loud():
    r = f.evaluate({"n": 0}, 1, 25, "pinnacle")
    assert r["ok"] is False and r["verdict"] == "stale"
    assert "silent failure" in r["message"]


def test_verdict_honours_min_rows():
    assert f.evaluate({"n": 2}, 3, 25, None)["ok"] is False
    assert f.evaluate({"n": 3}, 3, 25, None)["ok"] is True


def test_missing_count_is_treated_as_zero():
    assert f.evaluate({}, 1, 25, None)["rows"] == 0
    assert f.evaluate({"n": None}, 1, 25, None)["rows"] == 0

# A real capture report shape (pinnacle_closing_capture.capture): per-sport
# counts in ``sports``; ``totals`` carries events_in_window but historically not
# events_listed. Reading a top-level events_listed would always be 0.
REAL_REPORT_NO_WINDOW = {
    "captured_at_utc": "2026-12-25 05:57:05",
    "look_ahead_minutes": 15,
    "sports": [
        {"sport": "icehockey_nhl", "events_listed": 11, "events_in_window": 0,
         "next_event_utc": "2026-12-25 17:00:00 UTC", "events_with_pinnacle": 0},
        {"sport": "basketball_nba", "events_listed": 5, "events_in_window": 0,
         "next_event_utc": "2026-12-25 17:30:00 UTC", "events_with_pinnacle": 0},
    ],
    "captured_events": [],
    "totals": {"sports_polled": 2, "events_in_window": 0, "events_captured": 0},
}


def test_report_events_sums_per_sport_and_finds_next():
    """Regression: the real report has no top-level events_listed."""
    listed, in_window, next_event = f._report_events(REAL_REPORT_NO_WINDOW)
    assert (listed, in_window) == (16, 0)
    assert next_event == "2026-12-25 17:00:00 UTC"


def test_freshness_from_report_dead_feed():
    """When capture report has 0 events listed, the odds feed is dead."""
    counts = {"n": 0, "oldest": None, "newest": None}
    report = {"sports": [{"sport": "icehockey_nhl", "events_listed": 0,
                          "events_in_window": 0}],
              "totals": {"events_in_window": 0}}
    result = f.freshness_from_report(counts, report)
    assert result["ok"] is False
    assert "odds feed / event universe appears dead" in result["message"]


def test_freshness_from_report_no_closable_events():
    """Real report: events listed, none in window -> warn + pass."""
    counts = {"n": 0, "oldest": None, "newest": None}
    result = f.freshness_from_report(counts, REAL_REPORT_NO_WINDOW)
    assert result["ok"] is True
    assert result["warning"] is True
    assert "16 events listed with 0 in-window" in result["message"]
    assert "next event available at 2026-12-25 17:00:00 UTC" in result["message"]


def test_freshness_from_report_no_closable_events_no_next():
    """Same, but a report with no kickoff times still warns without 'next'."""
    counts = {"n": 0, "oldest": None, "newest": None}
    report = {"sports": [{"sport": "icehockey_nhl", "events_listed": 5,
                          "events_in_window": 0}],
              "totals": {"events_in_window": 0}}
    result = f.freshness_from_report(counts, report)
    assert result["ok"] is True
    assert result["warning"] is True
    assert "no closable events available at this time" in result["message"]
    assert "next event available" not in result["message"]


def test_freshness_from_report_dead_writer():
    """When events_in_window > 0 but rows == 0, writer is dead."""
    counts = {"n": 0, "oldest": None, "newest": None}
    report = {"sports": [{"sport": "icehockey_nhl", "events_listed": 3,
                          "events_in_window": 2}],
              "totals": {"events_in_window": 2}}
    result = f.freshness_from_report(counts, report)
    assert result["ok"] is False
    assert "writer appears dead" in result["message"]


def test_freshness_from_report_already_fresh():
    """When DB count is already fresh, report upgrade is a no-op."""
    counts = {"n": 4, "oldest": "2026-12-13 18:00:00", "newest": "2026-12-13 18:55:00"}
    report = {"sports": [], "totals": {"events_listed": 0, "events_in_window": 0}}
    result = f.freshness_from_report(counts, report)
    assert result["ok"] is True
    assert result["verdict"] == "fresh"
