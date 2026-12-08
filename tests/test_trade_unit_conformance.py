#!/usr/bin/env python3
"""TD-1 conformance: a pinned trade count, so two implementations cannot diverge silently.

Why this exists. The hub gate fixed `min_closed_trades: 100` but never said what one
trade is. Two implementations of the same rule text then produced 56 and 224 trades on
the same SPY bars, and the difference decided whether the candidate failed
min_closed_trades (docs/review_2026-12-08/strategy_candidates.json -> corroboration).
A threshold that moves with an undeclared convention is not a threshold.

So docs/strategy_hub/kyt_preregistrations.json now files TD-1 (trade_definition) and
pins, for a fixed sample and two fully written rule texts (tools/trade_unit_fixture.py),
the count a conformant implementation must produce - plus the counts the misreadings
produce, so a test can prove it would catch them:

  * a signal that fires while the rule already holds the position is IGNORED;
  * a TIMEOUT exit is a closed trade;
  * an episode open at the sample end is CENSORED, counted nowhere;
  * a multi-leg rule counts ONE round trip, with legs reported as n_legs.

If someone "fixes" the counter to a different reading, the pinned n fails here instead
of on a page nobody re-derives.
"""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (os.path.join(ROOT, "tools"), ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

import trade_unit as tu          # noqa: E402
import trade_unit_fixture as fx  # noqa: E402

REGISTRY = os.path.join(ROOT, "docs", "strategy_hub", "kyt_preregistrations.json")


def _registry():
    with open(REGISTRY, encoding="utf-8") as fh:
        return json.load(fh)


def _case(case_id):
    td = _registry()["trade_definition"]
    for c in td["conformance"]["cases"]:
        if c["id"] == case_id:
            return c
    raise AssertionError("conformance case %s is not filed in the registry" % case_id)


# --------------------------------------------------------------- the registry's own text
def test_registry_is_td1_conformant():
    assert tu.validate_registry(_registry()) == []


def test_promotion_rule_names_the_unit_and_the_three_edge_cases():
    """Acceptance: the promotion rule itself must read as the definition, not point at it."""
    promo = _registry()["promotion_rule"]
    assert "TD-1" in promo
    assert "round trip" in promo           # the unit
    assert "timeout exit is a closed trade" in promo    # clause 2
    assert "censored" in promo             # clause 3
    assert "n_legs" in promo               # clause 4
    assert "ignored" in promo              # clause 1


def test_every_registered_test_carries_the_unit():
    d = _registry()
    ids = [t["id"] for t in d["tests"]]
    assert ids, "no registered tests"
    for t in d["tests"]:
        assert t.get("trade_definition") == d["trade_definition"]["id"], t["id"]


# --------------------------------------------------------------------- clause 1 and 3
def test_dip_timeout_pins_round_trips():
    case = _case("DIP-TIMEOUT")
    legs, ignored = fx.dip_timeout_legs()
    s = tu.summarize(legs)
    assert s["n_round_trips"] == case["n_round_trips"]
    assert s["n_legs"] == case["n_legs"]
    assert s["n_open_censored"] == case["n_open_censored"]
    assert ignored == case["in_position_signals_ignored"]
    assert s["violations"] == []


def test_open_tail_episode_is_censored_not_counted():
    """The last episode is still open: it is reported, and it is in no trip."""
    case = _case("DIP-TIMEOUT")
    legs, _ = fx.dip_timeout_legs()
    assert tu.summarize(legs)["n_open_censored"] == case["n_open_censored"] == 1
    open_legs = [leg for leg in legs if tu.is_open(leg)]
    assert len(open_legs) == 1, "the fixture must exercise the censoring clause"
    trips = tu.round_trips(legs)
    entered = {t["entry_ts"] for t in trips}
    assert open_legs[0]["entry_ts"] not in entered, "an open episode was counted as a trade"


def test_signal_while_in_position_is_ignored():
    """A second reading takes every in-position signal, and the count moves: pinned."""
    case = _case("DIP-TIMEOUT")
    naive, _ = fx.dip_timeout_legs(ignore_in_position=False)
    assert tu.summarize(naive)["n_round_trips"] == \
        case["false_counts"]["take_in_position_signals"] != case["n_round_trips"]


def test_overlapping_episodes_are_reported_not_counted():
    """The worst reading opens a second position on top of the first: TD-1 flags it."""
    case = _case("DIP-TIMEOUT")
    pinned = case["false_counts"]["overlap_in_position"]
    legs, _ = fx.dip_timeout_legs(overlap_in_position=True)
    s = tu.summarize(legs)
    assert s["n_violations"] == pinned["violations"] > 0
    assert len(s["violations"]) <= tu.MAX_VIOLATIONS, "the payload is capped, the count is not"
    assert s["n_round_trips"] == pinned["n_round_trips"] != case["n_round_trips"]


# ----------------------------------------------------------------------------- clause 2
def test_timeout_exit_is_a_closed_trade():
    """Dropping timeout exits is a real reading (and the one that turned 224 into 56)."""
    case = _case("DIP-TIMEOUT")
    legs, _ = fx.dip_timeout_legs()
    reasons = {leg.get("exit_reason") for leg in legs if not tu.is_open(leg)}
    assert "TIMEOUT" in reasons, "the fixture must produce timeout exits"
    no_timeouts, _ = fx.dip_timeout_legs(drop_timeouts=True)
    assert tu.summarize(no_timeouts)["n_round_trips"] == \
        case["false_counts"]["signal_exit_only_drops_timeouts"]
    assert tu.summarize(no_timeouts)["n_round_trips"] < case["n_round_trips"]


# ----------------------------------------------------------------------------- clause 4
def test_multi_leg_rule_is_one_trade_per_round_trip():
    case = _case("FOUR-LEG-REBAL")
    legs = fx.four_leg_rebalance_legs()
    s = tu.summarize(legs)
    assert s["n_round_trips"] == case["n_round_trips"]
    assert s["n_legs"] == case["n_legs"] == 4 * case["n_round_trips"]
    assert s["legs_per_trip"] == 4.0
    assert s["n_open_censored"] == case["n_open_censored"]


def test_second_implementation_that_counts_legs_fails_the_pin():
    """A leg-counter is the second implementation: it must not reproduce the pinned n."""
    case = _case("FOUR-LEG-REBAL")
    legs = fx.four_leg_rebalance_legs(episode_ids=False)   # one episode per leg
    assert tu.summarize(legs)["n_round_trips"] == \
        case["false_counts"]["counts_legs_as_trades"] == case["n_legs"]
    assert case["false_counts"]["counts_legs_as_trades"] != case["n_round_trips"]


# ----------------------------------------------------------------------------- clause 5
def test_simultaneous_legs_sum_not_compound():
    """A 4-leg rebalance's trade return is the SUM of its weighted legs."""
    case = _case("FOUR-LEG-REBAL")
    legs = fx.four_leg_rebalance_legs()
    trips = tu.round_trips(legs)
    assert all(t["combine"] == "sum_of_legs" for t in trips), \
        "simultaneous legs on different symbols must add, not compound"
    assert round(sum(t["net_pct"] for t in trips), 4) == case["sum_net_pct"]
    assert trips[0]["episode_id"] == case["first_trip"]["episode_id"]
    assert trips[0]["net_pct"] == case["first_trip"]["net_pct"]


def test_compounding_simultaneous_legs_is_a_different_number():
    """The other reading of the same legs must not reproduce the pinned return."""
    case = _case("FOUR-LEG-REBAL")
    legs = fx.four_leg_rebalance_legs()
    eq_all = 1.0
    for t in tu.round_trips(legs):
        grp = [l for l in legs if l.get("episode_id") == t["episode_id"] and not tu.is_open(l)]
        eq = 1.0
        for l in grp:
            eq *= 1.0 + float(l["net_pct"]) / 100.0
        eq_all *= eq
    wrong = round((eq_all - 1.0) * 100.0, 4)
    assert wrong == case["false_returns"]["compounded_instead_of_summed"]
    assert wrong != case["sum_net_pct"]


def test_held_position_legs_compound():
    """Legs of ONE position on one symbol are marks, not additive trades."""
    legs = [{"entry_ts": "2020-01-01", "exit_ts": "2020-02-01", "symbol": "X",
             "net_pct": 10.0, "episode_id": "E"},
            {"entry_ts": "2020-02-01", "exit_ts": "2020-03-01", "symbol": "X",
             "net_pct": -5.0, "episode_id": "E"}]
    s = tu.summarize(legs)
    assert s["n_round_trips"] == 1 and s["n_legs"] == 2
    trip = s["trips"][0]
    assert trip["combine"] == "compounded"
    assert trip["net_pct"] == 4.5, "10% then -5% compounds to 4.5%, it does not add to 5%"
    assert trip["net_pct"] != 5.0


# ------------------------------------------------------------ the runtime, end to end
def test_forward_runner_pins_its_n(tmp_path, monkeypatch):
    """Pins hub_prereg_forward.measure(), not just trade_unit: the number the gate reads."""
    import hub_prereg_forward as hpf
    case = _registry()["trade_definition"]["conformance"]["runner_case"]
    monkeypatch.setattr(hpf, "fetch", lambda sym, start, cache, volume=False: fx.bars())
    r = hpf.measure(fx.dip_timeout_row(), cache=str(tmp_path), trials=1)
    assert r["trade_definition"] == tu.TRADE_DEFINITION_ID
    assert r["n_round_trips"] == case["n_round_trips"]
    assert r["n_legs"] == case["n_legs"]
    assert r["n"] == r["n_round_trips"], "the gate must read round trips"
    assert r["trade_unit_violations"] == []


def test_forward_runner_counts_round_trips_when_a_generator_emits_legs(tmp_path, monkeypatch):
    """A generator with 4 legs per decision: the runner must read 11, not 44."""
    import hub_prereg_forward as hpf
    case = _registry()["trade_definition"]["conformance"]["multi_leg_runner_case"]
    monkeypatch.setattr(hpf, "fetch", lambda sym, start, cache, volume=False: fx.bars())
    monkeypatch.setattr(hpf, "z_fade",
                        lambda df, lb, th, cost, after=None: fx.four_leg_rebalance_legs())
    r = hpf.measure(fx.four_leg_rebalance_row(), cache=str(tmp_path), trials=1)
    assert r["n_round_trips"] == case["n_round_trips"]
    assert r["n_legs"] == case["n_legs"] == 4 * case["n_round_trips"]
    assert r["n"] == r["n_round_trips"], \
        "the runner read legs as trades: a gate would compare 44 to min_closed_trades"


def test_forward_runner_refuses_a_registry_without_the_unit(tmp_path, monkeypatch):
    """An undeclared unit is the defect: the runner must refuse, not measure anyway."""
    import hub_prereg_forward as hpf
    d = _registry()
    d.pop("trade_definition")
    bad = tmp_path / "registry.json"
    bad.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        hpf.load_defs(str(bad))
    assert "trade_definition" in str(exc.value)


# ------------------------------------------------------------------ forward tables
def test_forward_progress_carries_both_counts(tmp_path, monkeypatch):
    """Acceptance: every forward table shows n_round_trips beside n_legs."""
    import hub_forward_progress as hfp
    d = _registry()
    row = dict(d["tests"][0])
    # This row stands in for the runner's measured output, so it must carry the
    # same `gate` block the runner stamps. tools/hub_forward_progress.build()
    # refuses a measurement whose gate disagrees with the registry (the
    # 2026-12-08 coupling gate), and a fixture without the stamp is exactly the
    # stale shape that gate exists to catch.
    expected, problems = hfp.expected_gates(d)
    assert problems == []
    exp = expected[row["id"]]
    assert exp["t_min"] is not None
    gate = dict(row.get("gate") or {})
    gate.update({"trials": exp["trials"], "t_min": exp["t_min"]})
    row.update({"n": 11, "n_round_trips": 11, "n_legs": 44, "n_open_censored": 2,
                "gate": gate,
                "trade_definition": "TD-1", "trade_unit_violations": [],
                "mean_net_pct": 1.0, "t": 3.0, "pf": 1.5, "win_pct": 55.0,
                "first": "2026-12-04", "last": "2026-12-08", "max_dd_pct": -3.0,
                "open_positions": [], "verdict": "INSUFFICIENT_N (11/100)",
                "cost_status": None, "cost_undeclared_reason": None})
    # The measured row must publish the gate it was verified against: `trials`
    # (the family denominator) and `t_min` (max of the filed bar and bonferroni_t).
    # build() refuses a measured gate that omits either, because a bar nobody can
    # recompute is not evidence. The registry files the bar as `min_t`; the runner
    # stamps the enforced one.
    _fam = row.get("family")
    _trials = hfp.family_denominators(d).get(_fam)
    _filed = float((row.get("gate") or {}).get("min_t") or 0.0)
    row["gate"] = dict(row.get("gate") or {}, trials=_trials,
                       t_min=max(_filed, hfp.bonferroni_t(_trials)))

    fwd = tmp_path / "prereg_forward.json"
    fwd.write_text(json.dumps({"registered_at": d["registered_at"],
                               "tests": [row], "caveats": []}), encoding="utf-8")
    monkeypatch.setattr(hfp, "FWD", str(fwd))
    doc = hfp.build(__import__("pandas").Timestamp("2026-12-08"))
    t = doc["tests"][0]
    assert t["realized"]["n_round_trips"] == 11
    assert t["realized"]["n_legs"] == 44
    assert t["progress"]["n"] == t["progress"]["n_legs"] * 0 + 11
    assert t["progress"]["n_legs"] == 44
    assert t["gates"]["n"] is False, "11 round trips must not satisfy a 100-round-trip gate"
    # Regression: the published table carries the registry's enforced bar, not a
    # weaker default - the count test above must not hide a stale gate.
    assert t["gate"]["trials"] == exp["trials"]
    assert t["gate"]["t_min"] == pytest.approx(exp["t_min"])


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
