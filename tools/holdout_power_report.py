#!/usr/bin/env python3
"""Worked artifact for the holdout gate's three states - PASS, FAIL, UNDERPOWERED.

The gate's holdout clause is |t| >= min_t on the last 30% of round trips. Before HG-1
that clause had two outcomes, so "the holdout was too thin to resolve the bar" and "the
edge is measurably absent" both came out as FAIL. This script is the proof that the
three-state reading is reachable and does what the registry says:

  * one case that PASSES a cleared bar,
  * one case that FAILS at adequate power (the effect is really below the bar),
  * one case that is UNDERPOWERED (C3's own holdout: 67 trades, t 1.400, power 0.518),
  * one case that fails on the feasibility ceiling rather than becoming "unknown for
    ever" (an effect too small for any attainable sample to certify),
  * one PASS on a small sample, to pin that a cleared bar is not blocked by the n floor.

The cases are synthetic and deterministic on purpose: two-point trade lists whose mean
and sd are exact, so the arithmetic in the artifact can be checked by hand. The three
real 2026-12-08 candidates are appended from tools/hub_trade_unit_rescore.py, so the
worked example and the re-score cannot diverge.

Run:
  python3 tools/holdout_power_report.py            # write docs/review_2026-12-08/holdout_power_gate.{json,md}
  python3 tools/holdout_power_report.py --check    # rebuild, compare to the committed files
"""
from __future__ import annotations

import argparse
<<<<<<< HEAD
=======
import hashlib
>>>>>>> origin/main
import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import holdout_power as hp  # noqa: E402
import hub_trade_unit_rescore as rescore  # noqa: E402

OUT = os.path.join(ROOT, "docs", "review_2026-12-08", "holdout_power_gate.json")


def two_point_sample(n, mean, offset):
    """n trades with an exact mean and a controlled sd.

    Half the trades sit at mean-offset, half at mean+offset (the odd one at mean), so
    mean is exact and sd = offset*sqrt(n/(n-1)) (or a hair less when n is odd). No RNG:
    the worked example has to be reproducible by hand.
    """
    pairs = n // 2
    nets = []
    for _ in range(pairs):
        nets.append(mean - offset)
        nets.append(mean + offset)
    if n % 2:
        nets.append(mean)
    return nets


def held_out_case(title, expectation, n_holdout, holdout_mean, holdout_sd_offset,
                  n_ref, ref_mean, ref_sd_offset, gate):
    """Score one synthetic candidate's holdout and keep the arithmetic visible."""
    ref = rescore.metrics_of(two_point_sample(n_ref, ref_mean, ref_sd_offset))
    hold_nets = two_point_sample(n_holdout, holdout_mean, holdout_sd_offset)
    hold = rescore.metrics_of(hold_nets)
    block = hp.evaluate_holdout(
        t_holdout=hold.get("t"), n_holdout=hold.get("n", 0),
        ref_mean_pct=ref.get("mean_net_pct"), ref_sd_pct=ref.get("sd_pct"),
        obs_mean_pct=hold.get("mean_net_pct"), obs_sd_pct=hold.get("sd_pct"),
        min_t=float(gate["min_t"]), gate=gate["holdout_gate"])
    return {
        "case": title,
        "expected_verdict": expectation,
        "observed_verdict": block["verdict"],
        "in_sample": {"n": ref["n"], "mean_net_pct": ref["mean_net_pct"],
                      "sd_pct": ref["sd_pct"], "t": ref["t"]},
        "holdout": {"n": hold["n"], "mean_net_pct": hold["mean_net_pct"],
                    "sd_pct": hold["sd_pct"], "t": hold["t"]},
        "holdout_power": block,
    }


def build(registry_path=None):
    reg = rescore.load_registry(registry_path)
    gate, hgate = rescore.load_gates(reg)
    gates = {"min_t": float(gate["min_t"]), "holdout_gate": hgate}

    examples = [
        held_out_case(
            "PASS: bar cleared on a full-size holdout", hp.PASS,
            n_holdout=200, holdout_mean=1.2, holdout_sd_offset=4.0,
            n_ref=200, ref_mean=1.2, ref_sd_offset=4.0, gate=gates),
        held_out_case(
            "PASS: bar cleared on a holdout below holdout_min_n", hp.PASS,
            n_holdout=40, holdout_mean=3.0, holdout_sd_offset=4.0,
            n_ref=120, ref_mean=3.0, ref_sd_offset=4.0, gate=gates),
        held_out_case(
            "FAIL: adequate power, effect below the bar", hp.FAIL,
            n_holdout=400, holdout_mean=0.2, holdout_sd_offset=4.0,
            n_ref=280, ref_mean=1.0, ref_sd_offset=4.0, gate=gates),
        held_out_case(
            "FAIL: effect below resolution even at max_holdout_n", hp.FAIL,
            n_holdout=400, holdout_mean=0.02, holdout_sd_offset=5.0,
            n_ref=400, ref_mean=0.02, ref_sd_offset=5.0, gate=gates),
        held_out_case(
            "UNDERPOWERED: C3 SPY-DIP-5D's own holdout", hp.UNDERPOWERED,
            n_holdout=67, holdout_mean=0.6785, holdout_sd_offset=3.9662,
            n_ref=157, ref_mean=0.9021, ref_sd_offset=3.2405, gate=gates),
    ]

    observed = [e["observed_verdict"] for e in examples]
    checks = [
        {"check": "every worked case returns the verdict it was built to show",
         "pass": all(e["observed_verdict"] == e["expected_verdict"] for e in examples)},
        {"check": "all three states are reachable in one run",
         "pass": sorted(set(observed)) == sorted(hp.VERDICTS)},
        {"check": "no UNDERPOWERED or FAIL case allows sizing",
         "pass": all(not e["holdout_power"]["sizing_allowed"] for e in examples
                     if e["observed_verdict"] != hp.PASS)},
        {"check": "the PASS cases do allow sizing",
         "pass": all(e["holdout_power"]["sizing_allowed"] for e in examples
                     if e["observed_verdict"] == hp.PASS)},
        {"check": "min_t is the registry's bar for every case",
         "pass": all(e["holdout_power"]["min_t"] == float(gate["min_t"]) for e in examples)},
    ]
    if not all(c["pass"] for c in checks):
        raise SystemExit("worked example failed its own checks: %s"
                         % [c["check"] for c in checks if not c["pass"]])

    cands = rescore.build_candidates((gate, hgate), cost_bps_rt=gate["cost_bps_rt"])
    real = {
        k: {
            "name": c["name"],
            "n_round_trips": c["td1"]["n_round_trips"],
            "holdout": {kk: c["holdout"].get(kk) for kk in ("n", "mean_net_pct", "sd_pct", "t")},
            "holdout_verdict": c["holdout_verdict"],
            "power_at_reference_effect": c["holdout_power"]["power_at_reference_effect"],
            "required_n": c["holdout_power"]["required_n"],
            "failed_requirements": c["failed_requirements"],
            "blocked_requirements": c["blocked_requirements"],
            "ceiling": c["holdout_ceiling"],
            "verdict": c["verdict"],
            "sizing_allowed": c["sizing_allowed"],
        }
        for k, c in cands.items()
    }

<<<<<<< HEAD
    doc = {
        "schema": "holdout-power-gate/v1",
=======
    # The live block is a snapshot of a ledger other workflows append to, so the
    # artifact carries the digest of the state it was built from. That is what lets
    # a reader (and the test) tell "the numbers moved because the ledger grew" apart
    # from "somebody edited the numbers".
    ledger_blob = json.dumps(real, sort_keys=True, separators=(",", ":")).encode("utf-8")
    doc = {
        "schema": "holdout-power-gate/v1",
        "ledger_digest": hashlib.sha256(ledger_blob).hexdigest(),
>>>>>>> origin/main
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "tools/holdout_power_report.py",
        "gate_read_from": "docs/strategy_hub/kyt_preregistrations.json -> holdout_gate (HG-1)",
        "screen_gate": dict(gate),
        "holdout_gate": dict(hgate),
        "worked_examples": examples,
        "checks": checks,
        "real_candidates": real,
        "what_this_proves": [
            "The holdout clause has three reachable states in one run: a cleared bar "
            "(PASS), a bar missed with the power to resolve it (FAIL), and a bar the "
            "sample cannot resolve (UNDERPOWERED).",
            "UNDERPOWERED carries the required-n figure and never sets sizing_allowed: "
            "it is UNKNOWN, not a soft pass.",
            "A cleared bar is not blocked by holdout_min_n: the floor exists so that a "
            "FAILURE cannot be read as an absence, not to refuse a rejection.",
            "An effect too small for any attainable sample is FAIL (effect_below_"
            "resolution), not UNDERPOWERED for ever: the feasibility ceiling stops "
            "'unknown' becoming a permanent maybe.",
        ],
        "what_this_does_not_prove": [
            "It does not make C3 pass. The observed holdout effect projects to t 2.143 at "
            "the in-sample n, still below the 2.24 bar, and C3 stays unsized.",
            "It does not relax min_t for anyone: every case is scored against the "
            "registry's filed bar, read at run time.",
            "Synthetic cases exercise the classifier, not an edge: they show the arithmetic "
            "and the state machine, not that any strategy works.",
        ],
    }
    return doc


def markdown(doc):
    rows = "".join(
        "| %s | %s | %d | %s | %s | %s | %s | %s | %s |\n"
        % (i + 1, e["case"], e["holdout"]["n"], e["holdout"]["t"],
           e["holdout_power"]["power_at_reference_effect"],
           e["holdout_power"]["required_n"]["for_power_floor_at_reference_effect"],
           e["holdout_power"]["required_n"]["for_expected_t_at_bar_observed_effect"],
           e["observed_verdict"], str(e["holdout_power"]["sizing_allowed"]).lower())
        for i, e in enumerate(doc["worked_examples"]))
    out = ["# The holdout gate has three states - and all three are reachable", "",
           "Generated by `tools/holdout_power_report.py` from the gate in "
           "`docs/strategy_hub/kyt_preregistrations.json` (`holdout_gate`, HG-1). Every "
           "case is scored against the filed bar (min_t %.2f) by `tools/holdout_power.py`."
           % doc["screen_gate"]["min_t"], "",
           "| # | case | n_holdout | t_holdout | power | n for 0.80 power | n for the bar "
           "(observed effect) | verdict | sizing |",
           "|---|---|---|---|---|---|---|---|---|", rows, ""]
    for i, e in enumerate(doc["worked_examples"], 1):
        b = e["holdout_power"]
        out += ["## %d. %s" % (i, e["case"]), "",
                "In-sample: n=%d, mean %+.4f%%, sd %.4f%% (per-trade effect %.5f). "
                "Holdout: n=%d, mean %+.4f%%, sd %.4f%%, t %.3f."
                % (e["in_sample"]["n"], e["in_sample"]["mean_net_pct"],
                   e["in_sample"]["sd_pct"], e["in_sample"]["mean_net_pct"] / e["in_sample"]["sd_pct"],
                   e["holdout"]["n"], e["holdout"]["mean_net_pct"], e["holdout"]["sd_pct"],
                   e["holdout"]["t"]), "",
                "Verdict: **%s** - %s" % (b["verdict"], b["reason"]), ""]
        if b.get("remedy"):
            out += ["Remedy: " + b["remedy"], ""]
        if b.get("projection"):
            out += ["Projection: " + b["projection"]["meaning"] + ".", ""]
    out += ["## The three 2026-12-08 candidates under the same block", "",
            "| candidate | n_round_trips | holdout n | t_holdout | power (in-sample effect) "
            "| n for 0.80 power | holdout verdict | overall verdict | sizing |",
            "|---|---|---|---|---|---|---|---|---|"]
    for k, c in doc["real_candidates"].items():
        out.append("| %s %s | %d | %s | %s | %s | %s | %s | %s | %s |"
                   % (k, c["name"], c["n_round_trips"], c["holdout"]["n"], c["holdout"]["t"],
                      c["power_at_reference_effect"],
                      c["required_n"]["for_power_floor_at_reference_effect"],
                      c["holdout_verdict"], c["verdict"],
                      str(c["sizing_allowed"]).lower()))
    out.append("")
    for k, c in doc["real_candidates"].items():
        out += ["### %s %s" % (k, c["name"]), ""]
        if c["failed_requirements"]:
            failed = "; ".join(c["failed_requirements"])
            out += ["Failed (measured and missed): "
                    + (failed if failed.endswith(".") else failed + ".")]
        else:
            out += ["Failed (measured and missed): none."]
        if c["blocked_requirements"]:
            blocked = "; ".join(c["blocked_requirements"])
            out += ["Blocked (cannot be measured at this n): "
                    + (blocked if blocked.endswith(".") else blocked + ".")]
        if c.get("ceiling"):
            out += [c["ceiling"]["meaning"] + "."]
        out += ["Verdict: **%s** (sizing_allowed: %s)" % (c["verdict"], str(c["sizing_allowed"]).lower()), ""]
    out += ["## What this proves", ""] + ["- %s" % s for s in doc["what_this_proves"]]
    out += ["", "## What this does not prove", ""] + ["- %s" % s for s in doc["what_this_does_not_prove"]]
    out += ["", "## Checks run by the generator", ""]
    out += ["- %s: **%s**" % (c["check"], "pass" if c["pass"] else "FAIL") for c in doc["checks"]]
    out += [""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--registry", default=None)
    args = ap.parse_args()

    doc = build(args.registry)
    text = json.dumps(doc, indent=1)
    md = markdown(doc)
    if args.check:
        if not os.path.exists(OUT):
            raise SystemExit("%s does not exist - run without --check" % OUT)
        with open(OUT, encoding="utf-8") as fh:
            committed = json.load(fh)
        mine, theirs = dict(doc), dict(committed)
        mine.pop("generated_utc"), theirs.pop("generated_utc")
        if mine != theirs:
            raise SystemExit("%s is stale: rebuild it with "
                             "`python3 tools/holdout_power_report.py`" % OUT)
        md_path = OUT.replace(".json", ".md")
        with open(md_path, encoding="utf-8") as fh:
            if fh.read() != md:
                raise SystemExit("%s is stale against the generator" % md_path)
        print("holdout power artifact is current:", OUT)
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")
    md_path = OUT.replace(".json", ".md")
    with open(md_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(md)
    print("wrote", OUT)
    print("wrote", md_path)
    for e in doc["worked_examples"]:
        print("%-55s %-13s power=%.3f required_n=%s"
              % (e["case"], e["observed_verdict"],
                 e["holdout_power"]["power_at_reference_effect"] or 0.0,
                 e["holdout_power"]["required_n"]["for_power_floor_at_reference_effect"]))
    for k, c in doc["real_candidates"].items():
        print("%s %-12s holdout %-13s overall %-13s sizing=%s"
              % (k, c["name"], c["holdout_verdict"], c["verdict"], c["sizing_allowed"]))


if __name__ == "__main__":
    main()
