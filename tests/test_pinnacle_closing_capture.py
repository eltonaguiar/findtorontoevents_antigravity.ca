"""Offline tests for live-monitor/pinnacle_closing_capture.py.

Network and DB are stubbed. The point of these tests is the *decisions* the
capture makes: what counts as in-window, what counts as both legs, when a
credit is spent, and when Pinnacle absence is reported instead of papered over.
"""

import datetime as dt
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
_LM = os.path.join(_REPO, "live-monitor")
if _LM not in sys.path:
    sys.path.insert(0, _LM)

import pinnacle_closing_capture as cap  # noqa: E402
import sports_clv_writer as w  # noqa: E402

NOW = dt.datetime(2026, 12, 13, 19, 0, tzinfo=dt.timezone.utc)


def ev(eid, minutes_from_now, sport="basketball_nba"):
    return {
        "id": eid,
        "sport": sport,
        "home_team": "Home",
        "away_team": "Away",
        "commence_time": (NOW + dt.timedelta(minutes=minutes_from_now))
        .strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def odds_event(eid, bookmakers):
    e = ev(eid, 10)
    e["bookmakers"] = bookmakers
    return e


def pinnacle(price_home=1.91, price_away=1.91):
    return {"key": "pinnacle", "title": "Pinnacle", "markets": [{
        "key": "h2h",
        "outcomes": [
            {"name": "Home", "price": price_home},
            {"name": "Away", "price": price_away},
        ],
    }]}


# ------------------------------------------------------------------ window

@pytest.mark.parametrize("minutes,expected", [
    (-1, False),   # kicked off a minute ago
    (0, True),     # kickoff right now
    (15, True),    # exactly kickoff-15min
    (15.5, False),  # outside the close window
    (600, False),
])
def test_in_window_is_exactly_kickoff_minus_15(minutes, expected):
    assert cap.in_window(ev("e", minutes), NOW, 15) is expected


def test_in_window_ignores_an_unparseable_kickoff():
    assert cap.in_window({"id": "e", "commence_time": "not-a-date"}, NOW, 15) is False


# ------------------------------------------------------------- market shape

def test_pinnacle_absent_is_none_not_empty():
    assert cap.pinnacle_h2h([{"key": "draftkings", "markets": []}]) is None


def test_pinnacle_present_without_h2h_is_an_empty_dict():
    bms = [{"key": "pinnacle", "markets": [{"key": "spreads", "outcomes": []}]}]
    assert cap.pinnacle_h2h(bms) == {}


def test_pinnacle_h2h_found():
    mkt = cap.pinnacle_h2h([pinnacle()])
    assert mkt and mkt["key"] == "h2h"


def test_both_legs_required():
    three_way = {"key": "h2h", "outcomes": [
        {"name": "Home", "price": 2.0},
        {"name": "Draw", "price": 3.4},
        {"name": "Away", "price": 3.6},
    ]}
    assert cap.main_line(three_way) is None

    one_leg = {"key": "h2h", "outcomes": [{"name": "Home", "price": 2.0}]}
    assert cap.main_line(one_leg) is None


def test_main_line_rejects_bad_prices():
    assert cap.main_line({"outcomes": [{"name": "H", "price": 1.0},
                                       {"name": "A", "price": 2.0}]}) is None
    assert cap.main_line({"outcomes": [{"name": "H", "price": "x"},
                                       {"name": "A", "price": 2.0}]}) is None


def test_main_line_rejects_an_absurd_overround():
    # 1.01 / 1.01 implies 198% — not a two-way price pair
    assert cap.main_line({"outcomes": [{"name": "H", "price": 1.01},
                                       {"name": "A", "price": 1.01}]}) is None


def test_analyse_event_reports_why_it_failed():
    assert cap.analyse_event({"bookmakers": []})["status"] == "pinnacle_missing"
    assert cap.analyse_event(
        {"bookmakers": [{"key": "pinnacle", "markets": []}]})["status"] == "pinnacle_no_h2h"
    ok = cap.analyse_event({"bookmakers": [pinnacle()]})
    assert ok["status"] == "ok" and len(ok["legs"]) == 2


# ---------------------------------------------------------------- capture

def _patch(monkeypatch, events, odds):
    calls = {"events": [], "odds": []}

    def fake_events(sport, api_key, timeout=30):
        calls["events"].append(sport)
        return events.get(sport, [])

    def fake_odds(sport, api_key, timeout=30):
        calls["odds"].append(sport)
        return odds.get(sport, []), {}

    monkeypatch.setattr(cap, "fetch_events", fake_events)
    monkeypatch.setattr(cap, "fetch_pinnacle_odds", fake_odds)
    return calls


def test_no_in_window_event_spends_no_credit(monkeypatch):
    calls = _patch(monkeypatch,
                   {"basketball_nba": [ev("far", 600)], "icehockey_nhl": [ev("nhl", 900)]},
                   {})
    rep = cap.capture(["basketball_nba", "icehockey_nhl"], "k", now=NOW,
                      look_ahead_minutes=15, writer_module=w)
    assert rep["totals"]["odds_api_credits"] == 0
    assert calls["odds"] == []
    assert rep["totals"]["events_in_window"] == 0


def test_in_window_event_lands_both_legs(monkeypatch):
    _patch(monkeypatch,
           {"basketball_nba": [ev("e1", 5)]},
           {"basketball_nba": [odds_event("e1", [pinnacle(1.91, 1.91)])]})
    rep = cap.capture(["basketball_nba"], "k", now=NOW, look_ahead_minutes=15,
                      writer_module=w)
    rows = rep["clv_rows"]
    assert rep["totals"]["odds_api_credits"] == 1
    assert len(rows) == 2, "both legs of the main line"
    assert {r["outcome_name"] for r in rows} == {"Home", "Away"}
    assert all(r["closing_true_prob"] == pytest.approx(0.5) for r in rows)
    assert all(r["outcome_point"] is None for r in rows)
    assert all(r["bookmaker_key"] == "pinnacle" for r in rows)


def test_pinnacle_absent_is_counted_not_substituted(monkeypatch):
    _patch(monkeypatch,
           {"basketball_nba": [ev("e1", 5)]},
           {"basketball_nba": [odds_event("e1", [{"key": "draftkings",
                                                 "markets": [{"key": "h2h",
                                                              "outcomes": []}]}])]})
    rep = cap.capture(["basketball_nba"], "k", now=NOW, look_ahead_minutes=15,
                      writer_module=w)
    assert rep["totals"]["pinnacle_missing"] == 1
    assert rep["totals"]["events_captured"] == 0
    # The soft book must not appear anywhere in the output.
    assert rep["clv_rows"] == []


def test_event_listed_but_absent_from_odds_payload_counts_as_missing(monkeypatch):
    _patch(monkeypatch,
           {"basketball_nba": [ev("e1", 5)]},
           {"basketball_nba": []})
    rep = cap.capture(["basketball_nba"], "k", now=NOW, look_ahead_minutes=15,
                      writer_module=w)
    assert rep["totals"]["pinnacle_missing"] == 1


def test_three_way_market_is_not_captured(monkeypatch):
    _patch(monkeypatch,
           {"soccer_epl": [ev("s1", 5, sport="soccer_epl")]},
           {"soccer_epl": [odds_event("s1", [{"key": "pinnacle", "markets": [{
               "key": "h2h", "outcomes": [
                   {"name": "Home", "price": 2.0},
                   {"name": "Draw", "price": 3.4},
                   {"name": "Away", "price": 3.6}]}]}])]})
    rep = cap.capture(["soccer_epl"], "k", now=NOW, look_ahead_minutes=15,
                      writer_module=w)
    assert rep["totals"]["no_two_way_main_line"] == 1
    assert rep["totals"]["events_captured"] == 0


def test_report_carries_both_legs_as_evidence(monkeypatch):
    _patch(monkeypatch,
           {"basketball_nba": [ev("e1", 5)]},
           {"basketball_nba": [odds_event("e1", [pinnacle(1.85, 2.05)])]})
    rep = cap.capture(["basketball_nba"], "k", now=NOW, look_ahead_minutes=15,
                      writer_module=w)
    assert len(rep["captured_events"]) == 1
    ev_out = rep["captured_events"][0]
    assert set(ev_out["legs"]) == {"Home", "Away"}
    assert ev_out["legs"]["Home"]["price"] == 1.85
    assert ev_out["legs"]["Away"]["price"] == 2.05
    assert ev_out["book"] == "pinnacle"
    # fair probabilities must sum to 1 across the two legs
    assert sum(l["p_fair"] for l in ev_out["legs"].values()) == pytest.approx(1.0)


def test_summarise_events_groups_legs_by_event():
    rows = [
        {"event_id": "a", "outcome_name": "H", "closing_price": 1.9, "closing_true_prob": 0.52},
        {"event_id": "a", "outcome_name": "A", "closing_price": 2.0, "closing_true_prob": 0.48},
        {"event_id": "b", "outcome_name": "H", "closing_price": 1.5, "closing_true_prob": 0.6},
    ]
    out = cap._summarise_events(rows)
    assert len(out) == 2
    assert set(out[0]["legs"]) == {"H", "A"}


def test_budget_exhausted_skips_the_paid_call(monkeypatch):
    calls = _patch(monkeypatch,
                   {"basketball_nba": [ev("e1", 5)]},
                   {"basketball_nba": [odds_event("e1", [pinnacle()])]})
    rep = cap.capture(["basketball_nba"], "k", now=NOW, look_ahead_minutes=15,
                      writer_module=w, budget={"used": 450, "limit": 450})
    assert calls["odds"] == [], "no credit may be spent past the monthly cap"
    assert rep["sports"][0]["error"] == "monthly_budget_exhausted"
    assert rep["totals"]["odds_api_credits"] == 0


def test_budget_with_headroom_still_spends(monkeypatch):
    calls = _patch(monkeypatch,
                   {"basketball_nba": [ev("e1", 5)]},
                   {"basketball_nba": [odds_event("e1", [pinnacle()])]})
    rep = cap.capture(["basketball_nba"], "k", now=NOW, look_ahead_minutes=15,
                      writer_module=w, budget={"used": 10, "limit": 450})
    assert calls["odds"] == ["basketball_nba"]
    assert rep["totals"]["odds_api_credits"] == 1


def test_credits_by_sport_only_reports_charged_sports():
    rep = {"sports": [{"sport": "basketball_nba", "credits": 1},
                      {"sport": "icehockey_nhl", "credits": 0},
                      {"sport": "americanfootball_nfl"}]}
    assert cap._credits_by_sport(rep) == [("basketball_nba", 1)]


def test_events_endpoint_failure_does_not_abort_the_pass(monkeypatch):
    def boom(sport, api_key, timeout=30):
        raise RuntimeError("network")

    monkeypatch.setattr(cap, "fetch_events", boom)
    rep = cap.capture(["basketball_nba"], "k", now=NOW, writer_module=w)
    assert rep["sports"][0]["error"] == "events_unavailable"
    assert rep["totals"]["events_in_window"] == 0


def test_default_sports_universe_is_pinnacle_covered_only():
    """The pre-registered CLV universe must be restricted to sports where
    Pinnacle has a reliable two-way h2h main line. College basketball
    (wncaab/ncaab) was observed to return no Pinnacle odds, which made an
    in-window event trip the fail-loud guard as a false 'capture failure'.
    """
    assert cap.DEFAULT_SPORTS == ("basketball_nba", "icehockey_nhl")
    # regression guard: do not silently re-add college sports
    banned = {"basketball_wncaab", "basketball_ncaab",
              "americanfootball_ncaaf"}
    assert not (banned & set(cap.DEFAULT_SPORTS))


def test_credit_meter_records_spend_even_when_no_rows_written(monkeypatch):
    """#2303: a run that polls /odds but writes 0 rows still spent credits."""
    class FakeConn:
        def close(self):
            pass

    calls = {"credits": [], "writes": []}

    class FakeWriter:
        def connect(self):
            return FakeConn()

        def month_credits_used(self, conn):
            return 0

        def migrate(self, conn):
            pass

        def write_clv_rows(self, conn, rows):
            calls["writes"].append(rows)
            return len(rows)

        def record_credit_use(self, conn, sport, n):
            calls["credits"].append((sport, n))

    def fake_capture(*args, **kwargs):
        return {
            "sports": [{"sport": "basketball_nba", "credits": 1}],
            "totals": {"odds_api_credits": 1},
            "clv_rows": [],
        }

    monkeypatch.setenv("THE_ODDS_API_KEY", "k")
    monkeypatch.setenv("SPORTS_DB_PASS", "p")
    monkeypatch.setattr(cap, "_load_writer", lambda: FakeWriter())
    monkeypatch.setattr(cap, "capture", fake_capture)
    assert cap.main(["--write", "--sport", "basketball_nba"]) == 0
    assert calls["writes"] == []
    assert calls["credits"] == [("basketball_nba", 1)]


def test_credit_meter_records_spend_with_rows_written(monkeypatch):
    class FakeConn:
        def close(self):
            pass

    calls = {"credits": [], "writes": 0}

    class FakeWriter:
        def connect(self):
            return FakeConn()

        def month_credits_used(self, conn):
            return 0

        def migrate(self, conn):
            pass

        def write_clv_rows(self, conn, rows):
            calls["writes"] += len(rows)
            return len(rows)

        def record_credit_use(self, conn, sport, n):
            calls["credits"].append((sport, n))

    def fake_capture(*args, **kwargs):
        return {
            "sports": [{"sport": "basketball_nba", "credits": 1}],
            "totals": {"odds_api_credits": 1},
            "clv_rows": [{"event_id": "e1"}, {"event_id": "e1"}],
        }

    monkeypatch.setenv("THE_ODDS_API_KEY", "k")
    monkeypatch.setenv("SPORTS_DB_PASS", "p")
    monkeypatch.setattr(cap, "_load_writer", lambda: FakeWriter())
    monkeypatch.setattr(cap, "capture", fake_capture)
    assert cap.main(["--write", "--sport", "basketball_nba"]) == 0
    assert calls["writes"] == 2
    assert calls["credits"] == [("basketball_nba", 1)]
