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
