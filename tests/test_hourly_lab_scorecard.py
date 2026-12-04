"""Performance scorecard: stats, verdicts, drawdown, and the no-result case (offline)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import hourly_multi_edge_lab as lab  # noqa: E402


def _wire(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(lab, "PICKS", tmp_path / "picks.jsonl")
    monkeypatch.setattr(lab, "RESOLVED", tmp_path / "resolved.jsonl")
    monkeypatch.setattr(lab, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(lab, "SCORECARD_JSON", tmp_path / "performance.json")
    monkeypatch.setattr(lab, "SCORECARD_HISTORY", tmp_path / "performance_history.jsonl")
    monkeypatch.setattr(lab, "SCORECARD_MD", tmp_path / "PERFORMANCE.md")
    for p in (lab.PICKS, lab.RESOLVED):
        p.write_text("")


def pick(pid, family="technical", klass="EQUITY", opened="2026-12-02T17:00:00+00:00"):
    return {"pick_id": pid, "family": family, "asset_class": klass,
            "symbol": "X", "side": "LONG", "entry": 100.0, "opened_at": opened}


def closed(pid, net, family="technical", klass="EQUITY", reason="TP",
           at="2026-12-02T18:00:00+00:00"):
    return {**pick(pid, family, klass), "closed": True, "exit": 101.0,
            "exit_reason": reason, "net_pct": net, "hours": 1.0}


def test_no_closed_picks_reports_no_result_not_zero(tmp_path, monkeypatch):
    _wire(tmp_path, monkeypatch)
    lab.PICKS.write_text(json.dumps(pick("a")) + "\n")
    card = lab.scorecard(quiet=True)
    assert card["resolved_total"] == 0 and card["open_total"] == 1
    assert card["overall"]["n"] == 0
    assert card["overall"]["verdict"] == "INSUFFICIENT"
    md = (tmp_path / "PERFORMANCE.md").read_text()
    assert "there is no measured result" in md


def test_verdicts_follow_the_preregistered_rule():
    assert lab._verdict({"n": 29, "mean": 5.0, "t": 9.0}) == "INSUFFICIENT"
    assert lab._verdict({"n": 30, "mean": -0.01, "t": -0.1}) == "RETIRE"
    assert lab._verdict({"n": 30, "mean": 0.2, "t": 2.5}) == "CANDIDATE"
    assert lab._verdict({"n": 30, "mean": 0.2, "t": 0.9}) == "WATCH"


def test_drawdown_is_peak_to_trough_on_the_curve():
    cum, dd = lab._drawdown([10.0, -5.0, -20.0, 8.0])
    assert cum == -7.0
    assert dd == -25.0


def test_snapshot_persists_json_and_history_once(tmp_path, monkeypatch):
    _wire(tmp_path, monkeypatch)
    lab.PICKS.write_text(json.dumps(pick("a")) + "\n" +
                         json.dumps(pick("b")) + "\n")
    lab.RESOLVED.write_text(json.dumps(closed("a", 2.0)) + "\n" +
                            json.dumps(closed("b", -1.0, klass="CRYPTO")) + "\n")
    lab.scorecard(quiet=True)
    lab.scorecard(quiet=True)  # same book, seconds later: must not double-append

    card = json.loads((tmp_path / "performance.json").read_text())
    assert card["resolved_total"] == 2 and card["open_total"] == 0
    assert abs(card["equity"]["cum_pnl"] - 100.0) < 1e-9   # +2% -1% on $10k
    # fixture rows carry no book, so they belong to the locked g1 cohort
    assert card["by_family_class"]["g1|technical|EQUITY"]["n"] == 1
    assert card["by_book"]["g1"]["n"] == 2   # EQUITY + CRYPTO, both unbook-tagged
    assert "CRYPTO" in card["by_class"]
    curve = card["equity"]["curve"]
    assert [row["net_pct"] for row in curve] == [2.0, -1.0]
    assert curve[-1]["cum_pnl"] == 100.0
    hist = (tmp_path / "performance_history.jsonl").read_text().splitlines()
    assert len(hist) == 1
    assert json.loads(hist[0])["cum_pnl"] == 100.0


def test_books_are_never_pooled_and_geometry_is_preregistered(tmp_path, monkeypatch):
    _wire(tmp_path, monkeypatch)
    lab.PICKS.write_text(json.dumps(pick("a")) + "\n" + json.dumps(pick("b")) + "\n")
    lab.RESOLVED.write_text(json.dumps({**closed("a", 2.0), "book": "g1"}) + "\n" +
                            json.dumps({**closed("b", 1.0), "book": "g2"}) + "\n")
    card = lab.scorecard(quiet=True)
    assert card["by_family_class"]["g1|technical|EQUITY"]["n"] == 1
    assert card["by_family_class"]["g2|technical|EQUITY"]["n"] == 1
    assert card["by_book"]["g1"]["mean"] == 2.0
    assert card["by_book"]["g2"]["mean"] == 1.0
    assert card["books"]["g1"]["breakeven_wr"] == 66.67
    assert card["books"]["g2"]["breakeven_wr"] == 33.33
    assert card["books"]["g2"]["active"] is (lab.ACTIVE_BOOK == "g2")
    # the 2:1 arm can be shown by a hit rate the 1:2 arm cannot
    assert lab.BOOKS["g2"]["tp_atr"] / lab.BOOKS["g2"]["sl_atr"] == 2.0
    assert lab.BOOKS["g1"]["tp_atr"] / lab.BOOKS["g1"]["sl_atr"] == 0.5


def geo_pick(pid, book, klass="EQUITY", opened="2026-12-02T17:00:00+00:00"):
    geo = lab.BOOKS[book]
    entry, atr = 100.0, 1.0
    return {**pick(pid, klass=klass, opened=opened), "book": book,
            "entry": entry, "atr": atr,
            "tp": entry + atr * geo["tp_atr"], "sl": entry - atr * geo["sl_atr"],
            "max_hold_h": geo["hold_h"], "cost_bp": lab.COST_BP[klass]}


def test_gate_states_required_wr_and_mean_including_costs():
    """The CANDIDATE bar must exist before data, and must charge the round trip."""
    g2 = lab._gate_for([geo_pick("a", "g2")], "EQUITY", "g2")
    # TP 2% / SL 1% on equities, 10 bp round trip: WR = (1 + 0.1) / 3 = 36.67%
    assert round(g2["breakeven_wr_pct"], 2) == 36.67
    assert g2["candidate_needs"]["mean_net_pct_above"] == 0.0
    assert g2["candidate_needs"]["mean_net_pct_for_t2"] > 0
    assert g2["candidate_needs"]["min_closes"] == 30
    # the same geometry on crypto pays 20 bp, so it needs a higher hit rate
    g2c = lab._gate_for([geo_pick("b", "g2", klass="CRYPTO")], "CRYPTO", "g2")
    assert g2c["breakeven_wr_pct"] > g2["breakeven_wr_pct"]
    # g1's 1:2 geometry is the dead end the gate is meant to expose early
    g1 = lab._gate_for([geo_pick("c", "g1")], "EQUITY", "g1")
    assert g1["breakeven_wr_pct"] > 50
    assert g1["band"] == "LONG-SHOT" and g2["band"] == "ACCEPT"


def test_time_to_verdict_uses_the_guaranteed_hold_clock(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    _wire(tmp_path, monkeypatch)
    now = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc)
    rows = [geo_pick(f"p{i}", "g2", opened=(now - timedelta(hours=1)).isoformat())
            for i in range(3)]
    lab.PICKS.write_text("".join(json.dumps(r) + "\n" for r in rows))
    card = lab.build_scorecard(now=now)
    e = card["time_to_verdict"]["g2|technical|EQUITY"]
    assert e["closed"] == 0 and e["pending"] == 3
    # all three are guaranteed out at +6 h from entry, i.e. 5 h from now
    assert e["scheduled_closes_next_24h"] == 3
    assert e["hours_to_gate"] is not None and e["hours_to_gate"] > 5
    # 27 more closes can only come from new emissions, filled at the observed rate
    assert e["closes_per_h"] == 3.0     # 3 picks since the bucket's first open hour
    assert abs(e["hours_to_gate"] - (5 + 27 / 3.0)) < 0.05
    md = lab.scorecard_markdown(card)
    assert "Time to verdict" in md and "Gate before data" in md


def test_hold_clock_flags_overruns_against_the_rows_own_limit(tmp_path, monkeypatch):
    _wire(tmp_path, monkeypatch)
    lab.PICKS.write_text(json.dumps(geo_pick("a", "g2")) + "\n" +
                         json.dumps(geo_pick("b", "g2")) + "\n")
    on_time = {**geo_pick("a", "g2"), "net_pct": 1.0, "hours": 5.9,
               "exit_reason": "TP", "closed_at": "2026-12-02T18:00:00+00:00"}
    late = {**geo_pick("b", "g2"), "net_pct": -1.0, "hours": 6.4,
            "exit_reason": "TIME", "closed_at": "2026-12-02T18:30:00+00:00"}
    lab.RESOLVED.write_text(json.dumps(on_time) + "\n" + json.dumps(late) + "\n")
    card = lab.scorecard(quiet=True)
    hc = card["hold_clock"]["g2"]
    assert hc["closed"] == 2 and hc["hold_h"] == 6.0
    assert hc["breaches"] == 1          # only the 6.4 h TIME exit overran
    assert hc["max_hours"] == 6.4 and hc["mean_hours"] == 6.15
    assert hc["reasons"] == {"TP": 1, "TIME": 1}
    md = (tmp_path / "PERFORMANCE.md").read_text()
    assert "Hold clock" in md and "overrun" in md


def test_verdict_timeline_projects_the_gate_time(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    _wire(tmp_path, monkeypatch)
    now = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc)
    rows = [geo_pick(f"p{i}", "g2", opened=(now - timedelta(hours=1)).isoformat())
            for i in range(2)]
    lab.PICKS.write_text("".join(json.dumps(r) + "\n" for r in rows))
    card = lab.build_scorecard(now=now)
    e = card["time_to_verdict"]["g2|technical|EQUITY"]
    expected = (now + timedelta(hours=e["hours_to_gate"])).strftime("%Y-%m-%dT%H:%MZ")
    assert e["projected_gate_utc"] == expected
    md = lab.scorecard_markdown(card)
    assert "Verdict timeline" in md and expected in md


def test_markdown_states_notional_and_breakeven_rate(tmp_path, monkeypatch):
    _wire(tmp_path, monkeypatch)
    lab.PICKS.write_text(json.dumps(pick("a")) + "\n")
    lab.RESOLVED.write_text(json.dumps(closed("a", 1.5)) + "\n")
    lab.scorecard(quiet=True)
    md = (tmp_path / "PERFORMANCE.md").read_text()
    assert "10,000" in md
    assert "66.7%" in md
    assert "money_ready: false" in md
    assert "INSUFFICIENT" in md or "RETIRE" in md or "WATCH" in md or "CANDIDATE" in md
