#!/usr/bin/env python3
"""Pre-register the lb21 breadth (k=10) mechanism found by `lb21_rule_sweep.py`.

The sweep enumerated 64 cells on the point-in-time membership universe and 11
cleared the 2.69 gate. That is a SEARCH, so no cell in it is a pre-registration.
What this tool files is the only honest thing left after a search: the exact rule,
universe, cost, gate, clock and kill criteria frozen BEFORE the first forward
observation, labelled POST_HOC_SURVIVOR so it can never be cited as ex-ante.

Why k=10 and not the best mean: the sweep showed the clustered t RISES with
breadth (1.79 / 2.30 / 4.10 / 5.04 for k=1/2/5/10) while the mean per trade FALLS
(7.22% -> 4.18%). The 21-bar rule was never wrong about direction; it was one or
two concentrated names wide. k=10 pre-registers the MECHANISM (equal-weight
breadth on the same signal), not a higher-return variant.

The entry is keyed by `evaluation_key`, so re-running cannot mint a second id, and
the numbers are read from the sweep artefact rather than retyped. The appending is
textual: re-serialising the registry rewrites unrelated lines that other agents
edit.

    python3 tools/preregister_pit_breadth.py --check
    python3 tools/preregister_pit_breadth.py

Forward clock (same code that produced the evidence, untouched sample):

    python3 tools/lb21_rule_sweep.py --forward-since 2026-12-08 --reuse   # after a run

PAPER ONLY.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = os.path.join(ROOT, "reports", "hypothesis_registry.json")
SWEEP = os.path.join(ROOT, "reports", "forward", "lb21_rule_sweep.json")

EVAL_KEY = "lb21_top10_h63_forward"
GATE_T = 2.69
FORWARD_START = "2026-12-08"
FORWARD_MONTHS = 24
TOP_K = 10
HOLD = 63
COST_BPS = 10
MIN_FORWARD_TRADES = TOP_K * FORWARD_MONTHS      # one month of entries = k trades


def _cell(doc):
    for r in doc.get("results") or []:
        if (r.get("signal") == "ret" and r.get("top_k") == TOP_K
                and r.get("hold") == HOLD and r.get("trend_gate") is False):
            return r
    raise SystemExit("sweep artefact has no ret/top_k=%d/hold=%d/no-gate cell - "
                     "re-run tools/lb21_rule_sweep.py first" % (TOP_K, HOLD))


def _breadth_curve(doc):
    """clustered t and mean per trade across breadth at the pre-registered hold."""
    out = []
    for r in doc.get("results") or []:
        if r.get("signal") == "ret" and r.get("hold") == HOLD and not r.get("trend_gate"):
            out.append((r["top_k"], r.get("t_clustered"), r.get("mean_net_pct")))
    return sorted(out)


def _max_id(doc):
    ids = []

    def walk(o):
        if isinstance(o, dict):
            i = o.get("id")
            if isinstance(i, str) and re.fullmatch(r"H-\d+", i):
                ids.append(int(i[2:]))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(doc)
    return max(ids) if ids else 0


def _entry(sweep_doc, hid):
    cell = _cell(sweep_doc)
    curve = _breadth_curve(sweep_doc)
    curve_txt = ", ".join("k=%d: t %s / mean %s%%" % (k, t, m) for k, t, m in curve)
    return {
        "id": hid,
        "asset_class": "EQUITY",
        "family": "equity_pit_membership_xs_momentum_lb21_top10_h63",
        "description": (
            "Cross-sectional momentum at breadth k=10 on the point-in-time S&P 500 "
            "membership. At the last trading bar of each calendar month, take the "
            "constituents in force at that month-end that have %d bars of history and "
            "traded within the last 21 bars, rank them by return over the prior 21 "
            "bars, go LONG the top %d at the NEXT bar's open, and exit at the close %d "
            "bars later (TIME exit). Equal weight, no stop, no target, no signal-flip "
            "exit. Round-trip cost 10 bps (EQUITY). Consecutive months overlap by "
            "design." % (21 + 2, TOP_K, HOLD)),
        "test_statistic": (
            "forward only: per-trade mean net return after round-trip cost, with the "
            "t-stat computed over ENTRY-MONTH clusters as well as over raw trades; "
            "both legs must clear t>=%.2f" % GATE_T),
        "acceptance_criteria": {
            "forward_only": True,
            "min_entry_month_clusters": FORWARD_MONTHS,
            "min_forward_trades": MIN_FORWARD_TRADES,
            "forward_mean_net_pct": "> 0",
            "forward_t_clustered": ">= %.2f" % GATE_T,
            "forward_t_raw": ">= %.2f" % GATE_T,
            "pf_floor": 0.8,
            "cost_bps_rt": COST_BPS,
            "universe_rule": (
                "S&P 500 membership in force at each entry month-end, reconstructed "
                "from public change records; removed and delisted constituents are "
                "ranked while they were members, whenever a price history survives"),
            "verdict_rule": (
                "PASS only on trades that OPEN after %s. The historical window that "
                "found this cell is consumed and may only be used to REJECT."
                % FORWARD_START),
        },
        "economic_prior": (
            "Cross-sectional momentum (Jegadeesh & Titman 1993; Moskowitz-Ooi-Pedersen "
            "2012) plus a concentration argument: a 21-bar ranking is a noisy estimate "
            "of relative strength, so a top-1 or top-2 book is dominated by whichever "
            "name had the noisiest 21 bars. Spreading the same signal over ten names "
            "averages that estimation error instead of betting the book on it. "
            "HONESTY ABOUT THE SELECTION: k=10 was chosen after seeing the sweep grid, "
            "and it is NOT the highest-mean cell - the per-trade mean FALLS as breadth "
            "rises (%s). What is claimed is that the t-stat rises because the variance "
            "falls, i.e. a portfolio-construction fix, not a better predictor."
            % curve_txt),
        "rule_detail": (
            "sweep cell: signal=ret, lookback=21, top_k=%d, hold=%d, trend_gate=false, "
            "side=LONG, cost_bps_rt=%d, universe=PIT membership; artefact %s"
            % (TOP_K, HOLD, COST_BPS, "reports/forward/lb21_rule_sweep.json")),
        "status": "PREREGISTERED_FORWARD",
        "registered_at": FORWARD_START,
        "data_sample_lock": (
            "the PIT membership panel through 2026-12-07 was already used to find this "
            "cell; forward observations must OPEN after 2026-12-07"),
        "paper_only": True,
        "m107_status": (
            "POST_HOC_SURVIVOR. Found by a sweep over %d enumerated cells (%d scored), "
            "so it is NOT an ex-ante pre-registration and must never be cited as one. "
            "What is pre-registered is the FORWARD test: rule, universe, cost, gate, "
            "clock and kill criteria are frozen before the first forward observation. "
            "MULTIPLICITY: %d cells cleared the gate against %s expected under an "
            "independence null, but the cells are re-cuts of the same trades by breadth "
            "and hold, not independent trials - the pass count is ONE structural signal. "
            "INDEPENDENCE: this is a nested variant of the registered lb21 family "
            "(H-317/H-318), same signal and hold, wider book, so it adds a portfolio "
            "construction, not a new effect; score the family once."
            % (sweep_doc.get("candidates") or 0, sweep_doc.get("scored") or 0,
               sweep_doc.get("passing") or 0,
               sweep_doc.get("expected_false_positives"))),
        "evaluation": {
            "key": EVAL_KEY,
            "clock": "tools/lb21_rule_sweep.py --forward-since %s" % FORWARD_START,
            "artefact": "reports/forward/lb21_rule_sweep_forward.json",
            "not_in_frontier_clock": (
                "tools/forward_clock_frontier.py resolves specs over a fixed "
                "AAPL/MSFT/NVDA universe, which cannot rank a top-%d book; filing a "
                "spec id there would have produced a MISSING_SPEC row, not a test"
                % TOP_K),
        },
        "evidence_at_registration": {
            "tier": "BACKTEST_SEARCH_ARTEFACT",
            "source": "reports/forward/lb21_rule_sweep.json",
            "universe": "PIT S&P 500 membership, %s priced constituents"
                       % sweep_doc.get("universe_symbols"),
            "n": cell.get("n"),
            "mean_net_pct": cell.get("mean_net_pct"),
            "t_raw": cell.get("t_raw"),
            "t_clustered": cell.get("t_clustered"),
            "entry_month_clusters": cell.get("clusters"),
            "gate_at_search_time": sweep_doc.get("gate_t"),
            "breadth_curve": [
                {"top_k": k, "t_clustered": t, "mean_net_pct": m} for k, t, m in curve],
            "note": ("Not evidence for promotion. Filed so the forward clock starts at "
                     "zero with the rule it will score."),
        },
        "falsification": (
            "KILL if, on forward entries after %s: (a) mean net per trade <= 0 at >=%d "
            "trades, or (b) forward clustered t < %.2f at >=%d clusters, or (c) forward "
            "raw t < %.2f, or (d) PF < 0.8, or (e) fewer than %d forward entry months "
            "within 36 months (data gap -> UNTESTED, never a pass)."
            % (FORWARD_START, MIN_FORWARD_TRADES, GATE_T, FORWARD_MONTHS, GATE_T,
               FORWARD_MONTHS)),
        "kill_criteria": (
            "Any of: forward mean net <= 0; clustered t < %.2f; raw t < %.2f; PF < 0.8; "
            "under %d forward trades in 36 months." % (GATE_T, GATE_T,
                                                       MIN_FORWARD_TRADES)),
        "result": {
            "verdict": "UNTESTED",
            "reason": ("Registered %s. No forward month-end has closed since the lock, "
                       "so there are 0 forward trades - and a %d-bar hold means the first "
                       "one cannot resolve before roughly 2027-03."
                       % (FORWARD_START, HOLD)),
        },
        "evaluation_key": EVAL_KEY,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    with open(SWEEP) as fh:
        sweep_doc = json.load(fh)
    with open(REGISTRY) as fh:
        text = fh.read()
    doc = json.loads(text)

    for e in doc.get("hypotheses") or []:
        if e.get("evaluation_key") == EVAL_KEY:
            print("already registered as %s (%s) - nothing to do"
                  % (e["id"], e.get("status")))
            return 0

    hid = "H-%03d" % (_max_id(doc) + 1)
    entry = _entry(sweep_doc, hid)
    print("%s <- %s  %s  n=%s t_clustered=%s" % (
        hid, EVAL_KEY, entry["family"],
        entry["evidence_at_registration"]["n"],
        entry["evidence_at_registration"]["t_clustered"]))
    if a.check:
        return 0

    marker = '\n    ],\n    "fork2_new_signals"'
    if text.count(marker) != 1:
        print("REFUSING: hypotheses array boundary not found exactly once")
        return 2
    block = "\n".join("    " + ln for ln in
                      json.dumps(entry, indent=4, ensure_ascii=False).splitlines())
    text = text.replace(marker, ",\n" + block + marker, 1)
    with open(REGISTRY, "w") as fh:
        fh.write(text)
    check = json.loads(text)
    got = [h for h in check["hypotheses"] if h.get("evaluation_key") == EVAL_KEY]
    if len(got) != 1:
        print("REFUSING: write did not land exactly one entry")
        return 2
    print("wrote %s (+1 entry, %d hypotheses)" % (REGISTRY, len(check["hypotheses"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
