"""The forward-only falsifier scope: a forward gate may not be read on a backtest.

EQ-09 declares required_n=72 forward monthly rebalance bars and a forward-only
falsifier. tools/strategy_hub.py evaluated every falsifier against the row's
in-sample ledger, which stamped "excess +6.4%/yr > 0" - an in-sample PASS - on a
row whose forward clock stands at n=0. A regen therefore overwrote the honest
"forward n=0 < 72, not yet evaluable" state with a pass the forward test had not
earned. These tests pin the scope so a regen cannot quietly re-earn it.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import strategy_hub as hub  # noqa: E402

FALS = ("forward mean net excess vs SPY <= 0, or t < 2, at n>=72 forward monthly "
        "rebalance bars (n=24/48 diagnostic only)")
NOT_YET = ("evaluated - forward mean clause not yet evaluable (forward n=0 < 72); "
           "forward t clause not yet evaluable (forward n=0 < 72)")


def _row(forward_nets=(), scoped=True):
    """EQ-09's registration with a backtest ledger and an optional forward one."""
    trades = [{"tier": "BACKTEST", "net_pct": 1.44} for _ in range(12)]
    trades += [{"tier": "PAPER_FORWARD", "net_pct": v} for v in forward_nets]
    row = {
        "id": "EQ-09", "name": "low_vol_anomaly", "asset_class": "EQUITY",
        "falsifier": FALS, "required_n": 72,
        "evidence": {"n": 12, "mean_net_pct": 1.441, "t": 3.95, "trades": trades},
        "benchmark": {"excess_ann_pct": 6.4},
    }
    if scoped:
        row["falsifier_scope"] = "forward_only"
    return row


def _check(row):
    """Call falsifier_check the way apply_falsifiers does (in-sample stats)."""
    ev = row["evidence"]
    return hub.falsifier_check(row, ev.get("n") or 0, ev.get("mean_net_pct"),
                               ev.get("t"), ev.get("pf"), 6.4)


def test_forward_only_row_is_not_evaluated_on_the_in_sample_ledger():
    trig, why, note = _check(_row())
    assert trig is False and why is None
    assert note == NOT_YET
    assert "excess" not in note, "an in-sample excess must not be reported as a read"


def test_unscoped_row_keeps_the_in_sample_convention():
    """No scope declared -> today's behaviour, unchanged."""
    trig, why, note = _check(_row(scoped=False))
    assert trig is False and why is None
    assert note.startswith("evaluated") and "+6.4%/yr" in note


def test_forward_clock_advances_without_clearing_the_gate():
    """n=24 and n=48 are diagnostic: the clock moves, the gate does not clear."""
    for n in (24, 48):
        trig, _why, note = _check(_row([1.0] * n))
        assert trig is False
        assert "forward n=%d < 72" % n in note
        assert "forward mean net" not in note


def test_forward_pass_at_required_n_is_evaluated():
    trig, _why, note = _check(_row([1.0, 1.5, 0.5, 2.0] * 18))  # 72 bars, mean +1.25
    assert trig is False
    assert "forward mean net +1.250% > 0 at forward n=72" in note


def test_forward_failure_at_required_n_fires_the_clause():
    trig, why, _note = _check(_row([-1.0, 1.0] * 36))  # 72 bars, mean 0.0
    assert trig is True
    assert why.startswith("forward mean net") and "<= 0" in why


def test_apply_falsifiers_records_the_forward_state_and_keeps_status():
    rows = [_row()]
    rows[0]["status"] = "OBSERVE"
    fired = hub.apply_falsifiers(rows)
    assert fired == []
    assert rows[0]["falsifier_state"] == NOT_YET
    assert rows[0]["status"] != "ELIMINATED"


def test_apply_falsifiers_eliminates_on_a_forward_failure():
    rows = [_row([-1.0, 1.0] * 36)]
    rows[0]["status"] = "OBSERVE"
    fired = hub.apply_falsifiers(rows)
    assert fired and rows[0]["status"] == "ELIMINATED"
    assert rows[0]["falsifier_state"] == "TRIGGERED"


def test_the_shipped_eq09_registration_declares_a_forward_only_gate():
    """The source row itself: 72 forward bars, the forward falsifier, the scope."""
    path = os.path.join(ROOT, "docs", "strategy_hub", "submissions", "buffy.json")
    doc = json.load(open(path, encoding="utf-8"))
    row = [r for r in doc["strategies"] if r["id"] == "EQ-09"][0]
    assert row["required_n"] == 72
    assert row["falsifier_scope"] == "forward_only"
    assert row["required_n_unit"].startswith("forward monthly rebalance bars")
    assert "prereg_eq09_required_n_power.json" in row["required_n_note"]
    assert row["falsifier"] == FALS
    # Cost and evidence are untouched by the registration change.
    assert row["cost_bps_rt"] == 10
