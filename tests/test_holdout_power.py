#!/usr/bin/env python3
"""The holdout gate's third verdict: PASS / FAIL / UNDERPOWERED, and no soft pass.

Why this exists. The hub gate fixes |t| >= min_t on the last 30% of round trips and
never said how many holdout trades that needs. A 70/30 split of a 224-trade rule yields
67, and at C3 SPY-DIP-5D's in-sample effect a 67-trade holdout has 0.518 power against
the 2.24 bar - a coin flip. The gate reported FAIL and the reader inferred "no edge".

These tests pin:
  * the numbers the defect report quoted (power 0.518 at n=67, n-at-bar 171.5), so the
    claim cannot drift;
  * that all three states are reachable and each is reachable for the right reason;
  * that UNDERPOWERED never sets sizing_allowed, and a zero-effect holdout at adequate
    power is FAIL rather than "unknown";
  * that the bar is READ from the registry (changing the filed min_t changes the verdict
    without touching this code) and that a registry without the holdout_gate block is
    refused rather than silently treated as two-state.
"""
<<<<<<< HEAD
=======
import hashlib
import math
from datetime import datetime, timezone
>>>>>>> origin/main
import json
import os
import sys
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
<<<<<<< HEAD
=======
ROT_DAYS = 7  # the live ledger moves daily; a week of drift means nobody re-ran it
>>>>>>> origin/main
ROOT = os.path.dirname(HERE)
for p in (os.path.join(ROOT, "tools"), ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

import holdout_power as hp          # noqa: E402
import holdout_power_report as rep  # noqa: E402
import hub_trade_unit_rescore as rescore  # noqa: E402

REGISTRY = os.path.join(ROOT, "docs", "strategy_hub", "kyt_preregistrations.json")


def _registry():
    with open(REGISTRY, encoding="utf-8") as fh:
        return json.load(fh)


def _tmp_registry(mutate):
    """Copy the committed registry, apply `mutate`, return the temp path."""
    reg = _registry()
    mutate(reg)
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(reg, fh)
    return path


# ------------------------------------------------------------------ the defect's numbers
def test_c3_power_is_a_coin_flip_at_the_holdout_n():
    """C3: in-sample mean 0.9021%, sd 3.2405%, holdout n 67, bar 2.24 -> power 0.518."""
    p = hp.power_at_n(67, 0.9021, 3.2405, 2.24)
    assert p == pytest.approx(0.5185, abs=2e-3)
    # The normal approximation the defect report quoted (0.515); the exact value is higher.
    assert hp.power_normal_approx(67, 0.9021, 3.2405, 2.24) == pytest.approx(0.515, abs=2e-3)
    # Power at the observed holdout effect: 0.207 parametrically. (The 0.285 in the
    # defect report is the BOOTSTRAP P(t >= 2.24) over resampled trades - a different
    # estimator of the same quantity, and the one that is not a closed form. The
    # classifier uses the parametric value; both agree the holdout is far from powered.)
    assert hp.power_at_n(67, 0.6785, 3.9662, 2.24) == pytest.approx(0.207, abs=3e-3)


def test_required_n_for_the_bar_is_the_171_figure():
    """n at which the observed holdout effect is expected to land on the bar, power ~0.5."""
    assert hp.n_at_bar(0.6785, 3.9662, 2.24) == pytest.approx(171.5, abs=1.0)
    assert hp.required_n(0.9021, 3.2405, 2.24, 0.80, 5000) == 123


def test_power_is_monotone_in_n_and_required_n_falls_with_the_effect():
    ps = [hp.power_at_n(n, 0.25, 4.0, 2.24) for n in (50, 100, 200, 400)]
    assert all(b > a for a, b in zip(ps, ps[1:]))
    assert (hp.required_n(0.30, 4.0, 2.24, 0.80, 5000)
            < hp.required_n(0.20, 4.0, 2.24, 0.80, 5000))


# ------------------------------------------------------------------- the three verdicts
def _nets(n, mean, offset):
    nets = []
    for _ in range(n // 2):
        nets.extend([mean - offset, mean + offset])
    if n % 2:
        nets.append(mean)
    return nets


def _classify(hold_nets, ref_mean, ref_offset, n_ref, gate):
    ref = rescore.metrics_of(_nets(n_ref, ref_mean, ref_offset))
    hold = rescore.metrics_of(hold_nets)
    return hp.evaluate_holdout(
        t_holdout=hold.get("t"), n_holdout=hold.get("n", 0),
        ref_mean_pct=ref.get("mean_net_pct"), ref_sd_pct=ref.get("sd_pct"),
        obs_mean_pct=hold.get("mean_net_pct"), obs_sd_pct=hold.get("sd_pct"),
        min_t=2.24, gate=gate)


def _gate():
    return _registry()["holdout_gate"]


def test_pass_when_the_bar_is_cleared_and_sizing_is_open():
    block = _classify(_nets(200, 1.2, 4.0), 1.2, 4.0, 200, _gate())
    assert block["verdict"] == hp.PASS
    assert block["sizing_allowed"] is True


def test_fail_when_powered_and_the_effect_is_below_the_bar():
    block = _classify(_nets(400, 0.2, 4.0), 1.0, 4.0, 280, _gate())
    assert block["verdict"] == hp.FAIL
    assert block["reason_code"] == hp.REASON_MEASURED_ABSENT
    assert block["power_at_reference_effect"] >= block["power_floor"]
    assert block["sizing_allowed"] is False


def test_zero_effect_holdout_at_adequate_power_is_fail_not_unknown():
    """A dead holdout must not be handed 'UNDERPOWERED': that would hide a real absence."""
    block = _classify(_nets(400, 0.0, 4.0), 1.0, 4.0, 280, _gate())
    assert block["verdict"] == hp.FAIL
    assert block["sizing_allowed"] is False


def test_a_powered_miss_below_the_n_floor_is_still_fail():
    """The floor must not manufacture an 'unknown': power decides, and it is adequate here."""
    block = _classify(_nets(40, 0.6, 4.0), 3.0, 4.0, 120, _gate())
    assert block["n_holdout"] < block["holdout_min_n"]
    assert block["power_at_reference_effect"] >= block["power_floor"]
    assert block["verdict"] == hp.FAIL
    assert block["reason_code"] == hp.REASON_MEASURED_ABSENT
    assert block["sizing_allowed"] is False


def test_underpowered_carries_required_n_and_never_sizes():
    block = _classify(_nets(67, 0.6785, 3.9662), 0.9021, 3.2405, 157, _gate())
    assert block["verdict"] == hp.UNDERPOWERED
    assert block["sizing_allowed"] is False
    assert block["required_n"]["for_power_floor_at_reference_effect"] == 123
    assert block["required_n"]["for_expected_t_at_bar_observed_effect"] == pytest.approx(171.5, abs=1.0)
    assert "123" in block["reason"]
    assert "re-split" in block["remedy"]


def test_effect_too_small_to_ever_certify_fails_on_the_ceiling():
    block = _classify(_nets(400, 0.02, 5.0), 0.02, 5.0, 400, _gate())
    assert block["verdict"] == hp.FAIL
    assert block["reason_code"] == hp.REASON_BELOW_RESOLUTION
    assert block["required_n"]["for_power_floor_at_reference_effect"] is None


def test_a_cleared_bar_passes_even_below_holdout_min_n():
    """The n floor exists so a FAILURE is not read as an absence - not to refuse a rejection."""
    block = _classify(_nets(40, 3.0, 4.0), 3.0, 4.0, 120, _gate())
    assert block["n_holdout"] < block["holdout_min_n"]
    assert block["verdict"] == hp.PASS
    assert "below holdout_min_n" in block["reason"]


def test_all_three_states_are_reachable_in_one_run():
    doc = rep.build()
    verdicts = {e["observed_verdict"] for e in doc["worked_examples"]}
    assert verdicts == set(hp.VERDICTS)
    assert all(c["pass"] for c in doc["checks"]), doc["checks"]


# ---------------------------------------------------------------- registry is the source
def test_registry_declares_the_holdout_block():
    reg = _registry()
    assert hp.validate_holdout_gate(reg) == []
    hg = reg["holdout_gate"]
    assert hg["holdout_min_n"] == 100
    assert hg["power_floor"] == pytest.approx(0.80)
    assert hg["power_reference"] == "in_sample_effect"
    assert hg["max_holdout_n"] > hg["holdout_min_n"]
    assert len(hg["reasoning"]) >= 3


def test_min_t_is_read_from_the_registry_not_restated():
    gate, hgate = rescore.load_gates(_registry())
    assert gate["min_t"] == 2.24
    assert "PR-2026-12-03-01" in gate["source"]
    # Move the filed bar in a temp registry: the verdict for the same t must move with it.
    path = _tmp_registry(lambda r: r["tests"][0]["gate"].__setitem__("min_t", 3.0))
    try:
        gate2, _ = rescore.load_gates(rescore.load_registry(path))
    finally:
        os.unlink(path)
    assert gate2["min_t"] == 3.0
    # Same measurement (t 2.5, n 400, a strong in-sample effect so the test is powered):
    # PASS against the filed 2.24 and FAIL against a registry that files 3.0.
    args = dict(t_holdout=2.5, n_holdout=400, ref_mean_pct=0.5, ref_sd_pct=1.0,
                obs_mean_pct=0.5, obs_sd_pct=1.0, gate=_gate())
    assert hp.evaluate_holdout(min_t=2.24, **args)["verdict"] == hp.PASS
    assert hp.evaluate_holdout(min_t=gate2["min_t"], **args)["verdict"] == hp.FAIL


def test_registry_without_the_block_is_refused():
    path = _tmp_registry(lambda r: r.pop("holdout_gate", None))
    try:
        with pytest.raises(SystemExit) as exc:
            rescore.load_registry(path)
        assert "holdout_gate" in str(exc.value)
    finally:
        os.unlink(path)


def test_unregistered_screen_gate_id_is_refused():
    def mutate(r):
        r["holdout_gate"]["screen_gate_test_id"] = "NO-SUCH-TEST"
    path = _tmp_registry(mutate)
    try:
        with pytest.raises(SystemExit) as exc:
            rescore.load_gates(rescore.load_registry(path))
        assert "NO-SUCH-TEST" in str(exc.value)
    finally:
        os.unlink(path)


# ------------------------------------------------------------------- the real candidates
def test_c3_is_underpowered_and_stays_unsized():
    reg = rescore.load_registry()
    gate, hgate = rescore.load_gates(reg)
    cands = rescore.build_candidates((gate, hgate), cost_bps_rt=gate["cost_bps_rt"])
    c3 = cands["C3"]
    assert c3["td1"]["n_round_trips"] == 224
    assert c3["holdout"]["n"] == 67
    assert c3["holdout"]["t"] == pytest.approx(1.400, abs=2e-3)
    assert c3["holdout_verdict"] == hp.UNDERPOWERED
    assert c3["verdict"] == hp.UNDERPOWERED
    assert c3["sizing_allowed"] is False
    assert c3["holdout_power"]["power_at_reference_effect"] == pytest.approx(0.5185, abs=5e-3)
    assert c3["holdout_power"]["required_n"]["for_expected_t_at_bar_observed_effect"] == pytest.approx(171.5, abs=1.0)
    # The honest complication, recorded on the row: even at the in-sample n this effect
    # projects below the bar, so UNDERPOWERED is not a route to PASS.
    assert c3["holdout_ceiling"]["t_projected"] == pytest.approx(2.144, abs=5e-3)
    assert c3["holdout_ceiling"]["clears_bar"] is False


def test_c1_and_c2_still_fail_on_measured_lines():
    reg = rescore.load_registry()
    gate, hgate = rescore.load_gates(reg)
    cands = rescore.build_candidates((gate, hgate), cost_bps_rt=gate["cost_bps_rt"])
    assert cands["C1"]["verdict"] == "FAIL" and cands["C1"]["sizing_allowed"] is False
    assert cands["C2"]["verdict"] == "FAIL" and cands["C2"]["sizing_allowed"] is False
    assert any("full sample" in f for f in cands["C2"]["failed_requirements"])
    # Every candidate publishes required-n, so no reader sees a bare t again.
    for c in cands.values():
        req = c["holdout_power"]["required_n"]
        assert "for_power_floor_at_reference_effect" in req
        assert "for_expected_t_at_bar_observed_effect" in req


def test_committed_holdout_power_artifact_is_current():
<<<<<<< HEAD
    doc = rep.build()
    with open(os.path.join(ROOT, "docs", "review_2026-12-08", "holdout_power_gate.json"),
              encoding="utf-8") as fh:
        committed = json.load(fh)
    mine, theirs = dict(doc), dict(committed)
    mine.pop("generated_utc"), theirs.pop("generated_utc")
    assert mine == theirs
=======
    """The committed artifact must still describe the gate the code enforces.

    It cannot be a byte-equal snapshot of `real_candidates`: those numbers come from
    docs/strategy_hub/kyt_preregistrations.json, which scheduled workflows append to
    at any moment, so exact equality turned this test into a coin flip that failed on
    an unchanged generator. So the test splits the artifact the way it is built:

    * the gate contract (gate blocks, worked examples, checks, what this proves) is
      reproducible and must match byte for byte;
    * the live block must have the same candidate set, the same verdict vocabulary,
      a holdout t that its own n/mean/sd reproduce, and a digest that matches its own
      numbers, so hand-edited figures still fail;
    * the artifact may not be older than ROT_DAYS, which catches a generator change
      that was never re-run.
    """
    doc = rep.build()
    path = os.path.join(ROOT, "docs", "review_2026-12-08", "holdout_power_gate.json")
    with open(path, encoding="utf-8") as fh:
        committed = json.load(fh)

    stable = ("schema", "generator", "gate_read_from", "screen_gate", "holdout_gate",
              "worked_examples", "checks", "what_this_proves")
    for key in stable:
        assert doc[key] == committed[key], "artifact is stale in %r" % key

    assert set(doc["real_candidates"]) == set(committed["real_candidates"]), (
        "candidate set changed; regenerate the artifact")
    allowed = {"PASS", "FAIL", "UNDERPOWERED"}
    for key, row in committed["real_candidates"].items():
        assert row["holdout_verdict"] in allowed and row["verdict"] in allowed, key
        h = row["holdout"]
        if h.get("n") and h.get("sd_pct"):
            recomputed = h["mean_net_pct"] / (h["sd_pct"] / math.sqrt(h["n"]))
            assert abs(recomputed - h["t"]) < 5e-4, (
                "%s: holdout t %.6f is not mean/(sd/sqrt(n)) = %.6f - the numbers were "
                "edited, not measured" % (key, h["t"], recomputed))

    blob = json.dumps(committed["real_candidates"], sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    assert hashlib.sha256(blob).hexdigest() == committed["ledger_digest"], (
        "ledger_digest does not describe the numbers it sits beside")

    as_of = datetime.strptime(committed["generated_utc"], "%Y-%m-%dT%H:%M:%SZ")
    age = (datetime.now(timezone.utc).replace(tzinfo=None) - as_of).days
    assert age <= ROT_DAYS, (
        "artifact is %d days old (limit %d); run `python3 tools/holdout_power_report.py`"
        % (age, ROT_DAYS))
>>>>>>> origin/main
