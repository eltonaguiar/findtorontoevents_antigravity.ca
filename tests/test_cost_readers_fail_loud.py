"""Every cost reader must fail loud on an undeclared cost, never assume zero.

The cost *gate* already rejects a null ``cost_bps_rt`` (tools/cost_gate_validation
plus tests/test_cost_gate_validation.py). These tests cover the five readers that
sit outside the gate and used to write ``row.get("cost_bps_rt") or 0``:

  * tools/forward_tracker.py             (unrealized net marks, cost sensitivity)
  * tools/hub_forward_progress.py        (the "cost N bps" line on the page)
  * tools/hub_row_reconcile.py           (the per-trade ledger read from the CSV)
  * tools/theory_lab_paper_mark.py       (the paper close's net_pct)
  * tools/theory_lab_sync_hub_submission.py (the closed leg appended to a ledger)

Each section has a null-cost fixture (the number must not become 0.0 -- the reader
either marks the record COST_UNDECLARED or raises) and a positive control with a
real numeric cost (the number is still computed exactly).
"""
from __future__ import annotations

import csv
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import cost_readers as cr                    # noqa: E402
from tools import forward_tracker as ft                # noqa: E402
from tools import hub_forward_progress as fp           # noqa: E402
from tools import hub_row_reconcile as rr              # noqa: E402
from tools import strategy_hub as sh                   # noqa: E402
from tools import theory_lab_paper_mark as pm          # noqa: E402
from tools import theory_lab_sync_hub_submission as sy  # noqa: E402

READERS = [
    ROOT / "tools" / "forward_tracker.py",
    ROOT / "tools" / "hub_forward_progress.py",
    ROOT / "tools" / "hub_row_reconcile.py",
    ROOT / "tools" / "theory_lab_paper_mark.py",
    ROOT / "tools" / "theory_lab_sync_hub_submission.py",
]


# --- shared helper ---------------------------------------------------------

def test_net_after_cost_raises_instead_of_subtracting_zero():
    with pytest.raises(cr.MissingCostError):
        cr.net_after_cost(10.0, None, row_id="HERMES-N01", source="hermes.json")
    assert cr.net_after_cost(10.0, 20.0, row_id="X", source="s") == pytest.approx(9.8)


def test_cost_display_says_unavailable_like_audit_js():
    assert cr.cost_display(None) == "Unavailable"
    assert cr.cost_display(float("nan")) == "Unavailable"
    assert cr.cost_display(20.0) == "20.0 bps"


@pytest.mark.parametrize("path", READERS, ids=lambda p: p.name)
def test_no_reader_contains_a_zero_default_for_the_cost(path):
    """A regression guard: the literal ``or 0`` may not come back on this field."""
    hits = cr.zero_coercion_sites(path.read_text(encoding="utf-8"))
    assert hits == [], "%s still default cost_bps_rt to 0 on line(s) %s" % (path.name, hits)


# --- tools/forward_tracker.py ---------------------------------------------

def _hermes_row(**evidence):
    return {"id": "HERMES-N01", "evidence": dict(evidence)}


def test_forward_tracker_null_cost_does_not_become_a_free_mark():
    with pytest.raises(cr.MissingCostError) as ei:
        ft.row_cost_bps(_hermes_row(cost_bps_rt=None))
    assert ei.value.reason == "null"
    assert ei.value.row_id == "HERMES-N01"


def test_forward_tracker_absent_cost_raises_rather_than_zero():
    with pytest.raises(cr.MissingCostError):
        ft.row_cost_bps({"id": "HERMES-N02", "evidence": {}})


def test_forward_tracker_positive_control_uses_the_declared_cost():
    cost, prov = ft.row_cost_bps(_hermes_row(cost_bps_rt=20))
    assert cost == 20.0 and prov == "evidence.cost_bps_rt"
    # gross 2.0% minus 20 bps == 1.8%, not 2.0%
    assert cr.net_after_cost(2.0, cost, row_id="HERMES-N01", source="h") == pytest.approx(1.8)


def test_hub_page_does_not_render_gross_as_net_for_an_undeclared_cost(tmp_path, monkeypatch):
    lab = tmp_path / "research" / "hermes_edge_lab"
    lab.mkdir(parents=True)
    (lab / "forward_state.json").write_text(json.dumps({"state": {"N01": {
        "name": "N01", "open_positions": [{
            "symbol": "SPY", "side": "LONG", "entry_px": 100.0, "last_close": 105.0,
            "unrealized_pct_gross": 5.0, "unrealized_pct_net": None,
            "cost_status": "COST_UNDECLARED",
        }], "closed_forward_trades": []}}}) + "\n")
    monkeypatch.setattr(sh, "ROOT", str(tmp_path))
    html = sh.live_signals_panel()
    assert "Unavailable" in html and "cost undeclared" in html
    assert "+5.00%" not in html          # the gross move must not stand in for net


def test_hub_page_positive_control_renders_the_net_mark(tmp_path, monkeypatch):
    lab = tmp_path / "research" / "hermes_edge_lab"
    lab.mkdir(parents=True)
    (lab / "forward_state.json").write_text(json.dumps({"state": {"N01": {
        "name": "N01", "open_positions": [{
            "symbol": "SPY", "side": "LONG", "entry_px": 100.0, "last_close": 105.0,
            "unrealized_pct_gross": 5.0, "unrealized_pct_net": 4.8,
        }], "closed_forward_trades": []}}}) + "\n")
    monkeypatch.setattr(sh, "ROOT", str(tmp_path))
    assert "+4.80%" in sh.live_signals_panel()


# --- tools/hub_forward_progress.py ----------------------------------------

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def _prereg(test_id, cost, gate=None):
    t = {"id": test_id, "family": "FUTURES", "asset_class": "FUTURES",
         "rule": "r", "forward_start": "2026-12-01", "registered_at": "2026-12-01T00:00:00Z",
         "n": 0, "gate": gate or {"min_n": 30}, "in_sample": {"n": 0},
<<<<<<< HEAD
=======
def _prereg(test_id, cost):
    t = {"id": test_id, "family": "FUTURES", "asset_class": "FUTURES",
         "rule": "r", "forward_start": "2026-12-01", "registered_at": "2026-12-01T00:00:00Z",
         "n": 0, "gate": {"min_n": 30}, "in_sample": {"n": 0},
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
         "verdict": "PENDING", "params": {"lookback": 20, "threshold": 1}}
    if cost is not ...:
        t["cost_bps_rt"] = cost
    return t


def test_forward_progress_prints_unavailable_for_a_null_cost():
    assert fp.cost_label(_prereg("KYT-01", None)) == "Unavailable"
    assert fp.cost_block(_prereg("KYT-01", None))["cost_status"] == "COST_UNDECLARED"


def test_forward_progress_positive_control_prints_the_declared_cost():
    assert fp.cost_label(_prereg("KYT-01", 20.0)) == "20.0 bps"
    block = fp.cost_block(_prereg("KYT-01", 20.0))
    assert block == {"cost_bps_rt": 20.0}


def test_forward_progress_page_never_says_zero_bps_for_a_null_cost(tmp_path, monkeypatch):
    defs = tmp_path / "kyt_preregistrations.json"
    fwd = tmp_path / "prereg_forward.json"
<<<<<<< HEAD
<<<<<<< HEAD
    # The registry must be gate-consistent: hub_forward_progress.build() now refuses a
    # measured gate that disagrees with the declared family denominator.
    gate = {"min_n": 30, "min_t": 2.0}
    defs.write_text(json.dumps({
        "tests": [{"id": "KYT-01", "family": "FUTURES", "rule": "r", "gate": gate},
                  {"id": "KYT-02", "family": "FUTURES", "rule": "r", "gate": gate}],
        "multiple_testing": {"family_trials": {"FUTURES": 2},
                             "retired_trials_counted": {}}}) + "\n")
    measured = dict(gate, trials=2, t_min=2.24)   # max(filed 2.0, bonferroni_t(2))
    fwd.write_text(json.dumps({"registered_at": "2026-12-01T00:00:00Z", "tests": [
        _prereg("KYT-01", None, measured), _prereg("KYT-02", 20.0, measured)]}) + "\n")
=======
    defs.write_text(json.dumps({"tests": [{"id": "KYT-01", "rule": "r"}]}) + "\n")
    fwd.write_text(json.dumps({"registered_at": "2026-12-01T00:00:00Z", "tests": [
        _prereg("KYT-01", None), _prereg("KYT-02", 20.0)]}) + "\n")
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    # The registry must be gate-consistent: hub_forward_progress.build() now refuses a
    # measured gate that disagrees with the declared family denominator.
    gate = {"min_n": 30, "min_t": 2.0}
    # Every entry the page publishes needs a FROZEN horizon: build() refuses a
    # registry whose tests have no date at which the evidence kill can fire
    # (tools/forward_horizon.check). Stamp the fixture the same way the real
    # registry is stamped, so the fixture is gate-consistent instead of exempt.
    defs_doc = {
        "tests": [{"id": "KYT-01", "family": "FUTURES", "rule": "r", "gate": gate,
                   "forward_start": "2026-12-01",
                   "in_sample": {"n": 0, "t_min": 2.0, "span_days": 30}},
                  {"id": "KYT-02", "family": "FUTURES", "rule": "r", "gate": gate,
                   "forward_start": "2026-12-01",
                   "in_sample": {"n": 0, "t_min": 2.0, "span_days": 30}}],
        "multiple_testing": {"family_trials": {"FUTURES": 2},
                             "retired_trials_counted": {}}}
    from tools.forward_horizon import stamp as _stamp_horizons
    defs.write_text(json.dumps(
        _stamp_horizons(defs_doc, declared_at="2026-12-01T00:00:00Z")) + "\n")
    measured = dict(gate, trials=2, t_min=2.24)   # max(filed 2.0, bonferroni_t(2))
    fwd.write_text(json.dumps({"registered_at": "2026-12-01T00:00:00Z", "tests": [
        _prereg("KYT-01", None, measured), _prereg("KYT-02", 20.0, measured)]}) + "\n")
>>>>>>> origin/main
    monkeypatch.setattr(fp, "DEFS", str(defs))
    monkeypatch.setattr(fp, "FWD", str(fwd))
    doc = fp.build(fp.today())
    page = fp.render(doc)
    assert doc["tests"][0]["cost_status"] == "COST_UNDECLARED"
    assert doc["tests"][0]["cost_bps_rt"] is None
    assert "cost Unavailable" in page
    assert "cost 0.0 bps" not in page
    assert "cost 20.0 bps" in page       # positive control on the same page


# --- tools/hub_row_reconcile.py -------------------------------------------

TRADE_FIELDS = ["row", "row_id", "symbol", "side", "entry_utc", "exit_utc",
                "hold_days", "exit_reason", "cost_bps_rt", "net_pct", "tier"]


def _trade_csv(tmp_path, costs):
    path = tmp_path / "trade_log.csv"
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=TRADE_FIELDS)
        w.writeheader()
        for i, cost in enumerate(costs):
            w.writerow({"row": "FU-06", "row_id": "FU-06", "symbol": "ES=F", "side": "LONG",
                        "entry_utc": "2026-01-0%dT00:00:00Z" % (i + 1),
                        "exit_utc": "2026-01-1%dT00:00:00Z" % (i + 1),
                        "hold_days": "3", "exit_reason": "TIME", "cost_bps_rt": cost,
                        "net_pct": "1.5", "tier": "BACKTEST"})
    return path


def test_row_reconcile_blank_csv_cost_is_undeclared_not_zero(tmp_path):
    led = rr.ledger("FU-06", path=str(_trade_csv(tmp_path, ["", ""])))
    assert [t["cost_bps_rt"] for t in led] == [None, None]
    assert all(t["cost_status"] == cr.COST_UNDECLARED for t in led)
    assert all("cost_bps_rt" in t["cost_undeclared_reason"] for t in led)


def test_row_reconcile_one_blank_cell_poisons_the_row_not_just_that_trade(tmp_path):
    led = rr.ledger("FU-06", path=str(_trade_csv(tmp_path, ["6", ""])))
    assert [t["cost_bps_rt"] for t in led] == [None, None]


def test_row_reconcile_positive_control_keeps_each_declared_trade_cost(tmp_path):
    led = rr.ledger("FU-06", path=str(_trade_csv(tmp_path, ["6", "10"])))
    assert [t["cost_bps_rt"] for t in led] == [6.0, 10.0]
    assert all("cost_status" not in t for t in led)


# --- tools/theory_lab_paper_mark.py ---------------------------------------

from datetime import datetime, timezone, timedelta  # noqa: E402


def _leg(**over):
    leg = {"theory_id": "T-EQUITY-01", "symbol": "SPY", "status": "OPEN", "side": 1,
           "entry": 100.0, "stop": 90.0, "target": 110.0, "hold_hours": 1.0,
           "notional": 1000.0,
           "entry_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()}
    leg.update(over)
    return leg


def test_paper_mark_refuses_to_close_a_leg_with_no_cost():
    with pytest.raises(cr.MissingCostError):
        pm.maybe_close(_leg(cost_bps_rt=None), 110.0, datetime.now(timezone.utc))
    with pytest.raises(cr.MissingCostError):
        pm.maybe_close(_leg(), 110.0, datetime.now(timezone.utc))


def test_paper_mark_positive_control_books_the_declared_cost():
    row = pm.maybe_close(_leg(cost_bps_rt=20), 110.0, datetime.now(timezone.utc))
    assert row["status"] == "CLOSED" and row["exit_reason"] == "TARGET"
    assert row["gross_pct"] == pytest.approx(10.0)
    assert row["net_pct"] == pytest.approx(9.8)
    assert row["cost"] == pytest.approx(2.0)


# --- tools/theory_lab_sync_hub_submission.py ------------------------------

def _closed_leg(cost):
    leg = {"theory_id": "T-EQUITY-01", "symbol": "SPY", "status": "CLOSED", "side": 1,
           "entry": 100.0, "exit": 110.0, "entry_at": "2026-12-01T00:00:00Z",
           "exit_at": "2026-12-02T00:00:00Z", "exit_reason": "TARGET"}
    if cost is not ...:
        leg["cost_bps_rt"] = cost
    return leg


def _sub():
    return {"strategies": [{"id": "T-EQUITY-01", "status": "OBSERVE", "evidence": {}}]}


def test_sync_skips_a_closed_leg_without_a_cost_and_marks_the_row():
    sub = _sub()
    info = sy.sync({"legs": [_closed_leg(None)]}, sub, now="2026-12-07T00:00:00Z")
    s = sub["strategies"][0]
    trades = s["evidence"].get("trades") or []
    assert info["appended_closed"] == 0 and trades == []
    assert s["cost_status"] == cr.COST_UNDECLARED
    assert s["cost_undeclared_skipped"] == 1
    assert s["evidence"]["n"] == 0


def test_sync_clears_the_marker_once_the_cost_is_declared():
    """A backfilled cost must clear the old marker, not leave the row forever unpriced."""
    sub = _sub()
    sy.sync({"legs": [_closed_leg(None)]}, sub, now="2026-12-07T00:00:00Z")
    assert sub["strategies"][0]["cost_status"] == cr.COST_UNDECLARED
    info = sy.sync({"legs": [_closed_leg(20)]}, sub, now="2026-12-07T01:00:00Z")
    s = sub["strategies"][0]
    assert info["appended_closed"] == 1 and info["cost_undeclared"] == []
    assert "cost_status" not in s and "cost_undeclared_skipped" not in s


def test_sync_positive_control_appends_the_declared_cost():
    sub = _sub()
    info = sy.sync({"legs": [_closed_leg(20)]}, sub, now="2026-12-07T00:00:00Z")
    s = sub["strategies"][0]
    assert info["appended_closed"] == 1
    trade = s["evidence"]["trades"][0]
    assert trade["cost_bps_rt"] == 20.0
    assert trade["gross_pct"] == pytest.approx(10.0)
    assert trade["net_pct"] == pytest.approx(9.8)
    assert "cost_status" not in s
