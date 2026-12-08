#!/usr/bin/env python3
"""Pre-register lb21 sweep survivors - and only ones with a distinct claim.

The sweep enumerated 64 cells on the point-in-time membership universe and 11
cleared the 2.69 gate. That is a SEARCH, so no cell in it is a pre-registration.
What this tool files is the honest residue of a search: the exact rule, universe,
cost, gate, clock and kill criteria frozen BEFORE the first forward observation,
labelled POST_HOC_SURVIVOR so it can never be cited as ex-ante.

Two variants, because they answer two different questions:

  breadth     (H-323) signal=ret, top_k=10, hold=63, no gate.
              The 21-bar rank was never wrong about direction - it was one or two
              concentrated names wide. Clustered t rises with breadth (1.80 ->
              2.21 -> 4.09 -> 5.02 for k=1/2/5/10) while mean per trade FALLS
              (7.22% -> 4.16%), so this pre-registers a PORTFOLIO CONSTRUCTION,
              not a better predictor.

  resid_gate  (H-324) signal=resid, top_k=10, hold=63, SPY>200-bar gate.
              The best cell in the grid (t 6.03). Decomposed honestly against
              H-323, the market-neutral residual carries the mean and the regime
              gate carries the t-stat at a small cost in mean - which is why it is
              filed as a DIFFERENTIAL test against H-323, not a standalone claim.

Both are keyed by `evaluation_key`, so re-running cannot mint a second id, and the
numbers are read from the sweep artefact rather than retyped. The append is
textual: re-serialising the registry rewrites unrelated lines other agents edit.

    python3 tools/preregister_pit_breadth.py --check
    python3 tools/preregister_pit_breadth.py --variant resid_gate

Forward clock (same code that produced the evidence, untouched sample):

    python3 tools/lb21_rule_sweep.py --forward-since 2026-12-08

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

GATE_T = 2.69
FORWARD_START = "2026-12-08"
FORWARD_MONTHS = 24
HOLD = 63
COST_BPS = 10
MIN_FORWARD_TRADES = 10 * FORWARD_MONTHS        # one month of entries = k trades

BREADTH_KEY = "lb21_top10_h63_forward"
RESID_GATE_KEY = "lb21_top10_h63_resid_gate_forward"

VARIANTS = {
    "breadth": {
        "signal": "ret", "top_k": 10, "trend_gate": False, "variant": "breadth",
        "eval_key": BREADTH_KEY,
        "family": "equity_pit_membership_xs_momentum_lb21_top10_h63",
        "sibling": None,
        "rule": (
            "At the last trading bar of each calendar month, take the constituents "
            "in force at that month-end that have 23 bars of history and traded "
            "within the last 21 bars, rank them by return over the prior 21 bars, go "
            "LONG the top 10 at the NEXT bar's open, and exit at the close 63 bars "
            "later (TIME exit). Equal weight, no stop, no target, no signal-flip exit."),
        "prior": (
            "Cross-sectional momentum (Jegadeesh & Titman 1993; Moskowitz-Ooi-Pedersen "
            "2012) plus a concentration argument: a 21-bar ranking is a noisy estimate "
            "of relative strength, so a top-1 or top-2 book is dominated by whichever "
            "name had the noisiest 21 bars. Spreading the same signal over ten names "
            "averages that estimation error instead of betting the book on it. "
            "HONESTY ABOUT THE SELECTION: k=10 was chosen after seeing the sweep grid, "
            "and it is NOT the highest-mean cell - the per-trade mean FALLS as breadth "
            "rises. What is claimed is that the t-stat rises because the variance "
            "falls, i.e. a portfolio-construction fix, not a better predictor."),
        "statistic": (
            "forward only: per-trade mean net return after round-trip cost, with the "
            "t-stat computed over ENTRY-MONTH clusters as well as over raw trades; "
            "both legs must clear t>=2.69"),
        "m107_extra": "",
    },
    "resid_gate": {
        "signal": "resid", "top_k": 10, "trend_gate": True, "variant": "resid_gate",
        "eval_key": RESID_GATE_KEY,
        "family": "equity_pit_membership_xs_momentum_lb21_top10_h63_resid_gate",
        "sibling": BREADTH_KEY,
        "rule": (
            "At the last trading bar of each calendar month, IF SPY's close is above "
            "its own 200-bar average, take the constituents in force at that "
            "month-end with 23 bars of history, score each by its 21-bar return MINUS "
            "beta times the market's 21-bar return (beta is an OLS slope on the same "
            "21-bar window), go LONG the top 10 at the NEXT bar's open, exit at the "
            "close 63 bars later (TIME exit). Equal weight, no stop, no target."),
        "prior": (
            "Two separable mechanisms. (1) Residualization: ranking on the part of the "
            "return the market does not explain ranks idiosyncratic strength rather "
            "than leverage on the index. (2) Regime gate: momentum reverses hardest "
            "out of market troughs (Daniel & Moskowitz 2016, 'Momentum crashes'), so "
            "entering only above SPY's 200-bar average is a pre-specified "
            "crash-avoidance rule. HONEST DECOMPOSITION against the ungated breadth "
            "rule on the same search window: the residual carries the MEAN "
            "(4.16% -> 4.55%, t 5.02 -> 5.55) and the gate carries the T-STAT at a "
            "cost in mean (4.55% -> 4.27%, t 5.55 -> 6.03, 3710 -> 2790 trades). So "
            "the gate is claimed as RISK CONTROL, never as extra return per trade - "
            "which is exactly what the differential criterion below tests."),
        "statistic": (
            "forward only: per-trade mean net return after round-trip cost, clustered "
            "t over entry months (both legs >= 2.69), AND a paired comparison against "
            "the ungated breadth rule on the SAME forward month-ends - a gate that "
            "does not beat ungated forward is not licensed by a higher backtest t"),
        "m107_extra": (
            " DIFFERENTIAL, NOT STANDALONE: this cell is the maximum of the 64-cell "
            "grid and every one of its trades is also an H-323 trade (same signal "
            "family, same hold, fewer month-ends), so it cannot add independent "
            "evidence. It is filed to test the gate, and must be scored against "
            "H-323 forward, not against zero."),
    },
}


def _cell(doc, v):
    for r in doc.get("results") or []:
        if (r.get("signal") == v["signal"] and r.get("top_k") == v["top_k"]
                and r.get("hold") == HOLD and r.get("trend_gate") is v["trend_gate"]):
            return r
    raise SystemExit("sweep artefact has no %s/top_k=%d/hold=%d/gate=%s cell - "
                     "re-run tools/lb21_rule_sweep.py first"
                     % (v["signal"], v["top_k"], HOLD, v["trend_gate"]))


def _sibling(doc, v):
    if not v["sibling"]:
        return None
    for r in doc.get("results") or []:
        if (r.get("signal") == "ret" and r.get("top_k") == v["top_k"]
                and r.get("hold") == HOLD and r.get("trend_gate") is False):
            return r
    return None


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


def _entry(sweep_doc, hid, v):
    cell = _cell(sweep_doc, v)
    sib = _sibling(sweep_doc, v)
    curve = _breadth_curve(sweep_doc)
    curve_txt = ", ".join("k=%d: t %s / mean %s%%" % (k, t, m) for k, t, m in curve)
    acceptance = {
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
    }
    if v["sibling"]:
        acceptance["beats_sibling"] = {
            "evaluation_key": v["sibling"],
            "rule": ("on the SAME forward month-ends, this rule's mean net must "
                     "exceed the sibling's mean net, at >= %d paired entry-month "
                     "clusters; a higher backtest t is not a substitute"
                     % FORWARD_MONTHS),
        }

    entry = {
        "id": hid,
        "asset_class": "EQUITY",
        "family": v["family"],
        "description": v["rule"] + (
            " Round-trip cost 10 bps (EQUITY). Consecutive months overlap by design."),
        "test_statistic": v["statistic"],
        "acceptance_criteria": acceptance,
        "economic_prior": v["prior"],
        "rule_detail": (
            "sweep cell: signal=%s, lookback=21, top_k=%d, hold=%d, trend_gate=%s, "
            "side=LONG, cost_bps_rt=%d, universe=PIT membership; artefact %s"
            % (v["signal"], v["top_k"], HOLD, str(v["trend_gate"]).lower(), COST_BPS,
               "reports/forward/lb21_rule_sweep.json")),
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
            "and hold, not independent trials - the pass count is ONE structural "
            "signal. INDEPENDENCE: this is a nested variant of the registered lb21 "
            "family (H-317/H-318), same signal and hold, wider book, so it adds a "
            "portfolio construction, not a new effect; score the family once."
            % (sweep_doc.get("candidates") or 0, sweep_doc.get("scored") or 0,
               sweep_doc.get("passing") or 0,
               sweep_doc.get("expected_false_positives"))
            if v["variant"] == "breadth" else
            "POST_HOC_SURVIVOR and DELIBERATELY NON-INDEPENDENT. This is the maximum "
            "cell of a %d-cell grid, selected on the data it is scored on. It is "
            "nested inside H-323 (%s): every trade here is a trade H-323 would have "
            "taken on the same month-ends, a subset, not a new sample. It is filed "
            "ONLY to test whether the regime gate and the market residual add anything "
            "forward, judged by the differential criterion, and it must never be "
            "counted as separate evidence for the lb21 family."
            % (sweep_doc.get("candidates") or 0, BREADTH_KEY)) + v["m107_extra"],
        "evaluation": {
            "key": v["eval_key"],
            "clock": "tools/lb21_rule_sweep.py --forward-since %s" % FORWARD_START,
            "artefact": "reports/forward/lb21_rule_sweep_forward.json",
            "not_in_frontier_clock": (
                "tools/forward_clock_frontier.py resolves specs over a fixed "
                "AAPL/MSFT/NVDA universe, which cannot rank a top-%d book; filing a "
                "spec id there would have produced a MISSING_SPEC row, not a test"
                % v["top_k"]),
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
            "under %d forward trades in 36 months." % (GATE_T, GATE_T, MIN_FORWARD_TRADES)),
        "result": {
            "verdict": "UNTESTED",
            "reason": ("Registered %s. No forward month-end has closed since the lock, "
                       "so there are 0 forward trades - and a %d-bar hold means the first "
                       "one cannot resolve before roughly 2027-03."
                       % (FORWARD_START, HOLD)),
        },
        "evaluation_key": v["eval_key"],
    }
    if sib:
        entry["nested_variant_of"] = {
            "evaluation_key": v["sibling"],
            "why_not_independent": (
                "same month-ends, same hold, same 21-bar rank; the gated book holds a "
                "subset of the ungated book's positions, so the two share trades"),
            "sibling_at_registration": {
                "n": sib.get("n"), "mean_net_pct": sib.get("mean_net_pct"),
                "t_clustered": sib.get("t_clustered")},
        }
        entry["falsification"] += (
            " (f) forward mean net fails to exceed the ungated breadth rule (%s) on "
            "the same forward month-ends at >=%d paired clusters - a regime gate that "
            "does not pay forward is noise." % (v["sibling"], FORWARD_MONTHS))
        entry["kill_criteria"] += (
            " Also: does not beat the ungated rule forward on identical month-ends.")
    return entry


def _registered(doc, key):
    for e in doc.get("hypotheses") or []:
        if e.get("evaluation_key") == key:
            return e
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--variant", choices=sorted(VARIANTS), default=None,
                    help="which sweep survivor to file (default: every unfiled one)")
    a = ap.parse_args()

    with open(SWEEP) as fh:
        sweep_doc = json.load(fh)
    with open(REGISTRY) as fh:
        text = fh.read()
    doc = json.loads(text)

    wanted = [a.variant] if a.variant else list(VARIANTS)
    todo = []
    for name in wanted:
        v = VARIANTS[name]
        hit = _registered(doc, v["eval_key"])
        if hit:
            print("already registered as %s (%s) - nothing to do for %s"
                  % (hit["id"], hit.get("status"), name))
        else:
            todo.append(v)
    if not todo or a.check:
        if todo and a.check:
            for v in todo:
                c = _cell(sweep_doc, v)
                print("would file %s <- %s  n=%s t_clustered=%s mean=%s"
                      % (v["eval_key"], v["family"], c.get("n"),
                         c.get("t_clustered"), c.get("mean_net_pct")))
        return 0

    marker = '\n    ],\n    "fork2_new_signals"'
    if text.count(marker) != 1:
        print("REFUSING: hypotheses array boundary not found exactly once")
        return 2
    blocks = []
    for v in todo:
        hid = "H-%03d" % (_max_id(json.loads(text)) + 1 + len(blocks))
        entry = _entry(sweep_doc, hid, v)
        print("%s <- %s  %s  n=%s t_clustered=%s" % (
            hid, v["eval_key"], entry["family"],
            entry["evidence_at_registration"]["n"],
            entry["evidence_at_registration"]["t_clustered"]))
        blocks.append("\n".join("    " + ln for ln in
                                json.dumps(entry, indent=4, ensure_ascii=False).splitlines()))
    text = text.replace(marker, ",\n" + ",\n".join(blocks) + marker, 1)
    with open(REGISTRY, "w") as fh:
        fh.write(text)
    check = json.loads(text)
    for v in todo:
        got = [h for h in check["hypotheses"] if h.get("evaluation_key") == v["eval_key"]]
        if len(got) != 1:
            print("REFUSING: write did not land exactly one entry for %s" % v["eval_key"])
            return 2
    print("wrote %s (+%d entries, %d hypotheses)"
          % (REGISTRY, len(todo), len(check["hypotheses"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
