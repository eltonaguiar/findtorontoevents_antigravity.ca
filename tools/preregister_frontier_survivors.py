#!/usr/bin/env python3
"""Pre-register the frontier loop's surviving specs under M-107.

These specs were *found* by a search, so they cannot be ex-ante pre-registrations:
the historical window is already consumed. What this tool does is the strongest
honest version of M-107 available after a search -- it freezes the exact rule,
universe, cost, gate and kill criteria in `reports/hypothesis_registry.json`
BEFORE any forward observation exists, and labels the entry POST_HOC_SURVIVOR so
nobody can later cite it as a clean pre-registration.

Entries are built from `reports/frontier/survivors.json` (the loop's own state),
so a spec cannot drift from what was actually tested. Idempotent: a spec already
registered by `surviving_spec_id` is skipped, and ids are never reused.

    python3 tools/preregister_frontier_survivors.py --check   # report only
    python3 tools/preregister_frontier_survivors.py           # append entries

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
SURVIVORS = os.path.join(ROOT, "reports", "frontier", "survivors.json")

# Two-sided alpha 0.05 spread over the 7 registrations, normal approximation.
GATE_T = 2.69
FORWARD_MONTHS = 24

UNIVERSES = {
    "equity_us": ["AAPL", "MSFT", "NVDA"],
    "single_gld": ["GLD"],
}


def _registry():
    with open(REGISTRY) as fh:
        return json.load(fh)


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


def _family_name(spec):
    if spec["family"] == "xs_momentum":
        return "frontier_xs_momentum_%s_lb%s_top%s_h%s" % (
            spec["universe"], spec["lookback"], spec["top_k"], spec["max_bars"])
    return "frontier_%s_%s_dd%s_h%s" % (
        spec["family"], spec["universe"], spec["dd_pct"], spec["max_bars"])


def _description(spec):
    uni = ", ".join(UNIVERSES.get(spec["universe"], [spec["universe"]]))
    if spec["family"] == "xs_momentum":
        return (
            "Cross-sectional momentum on %s. At the last trading bar of each calendar "
            "month, rank the universe by return over the prior %d bars; go LONG the top "
            "%d name(s) at the NEXT bar's open; exit at the close %d bars later "
            "(TIME exit). Round-trip cost 10 bps (EQUITY). No stop, no target, no "
            "signal-flip exit. Positions from consecutive months overlap by design."
            % (uni, spec["lookback"], spec["top_k"], spec["max_bars"]))
    return (
        "Drawdown recovery on %s. Signal on bar i close: close <= 20-bar high * "
        "(1 - %d/100) AND close > SMA200. Enter the NEXT bar's open, exit at the "
        "close %d bars later (TIME exit), flat until then. Round-trip cost 8 bps "
        "(ETF). No stop and no target, so a gap through either would never have "
        "been simulated away."
        % (uni, spec["dd_pct"], spec["max_bars"]))


def _prior(spec):
    if spec["family"] == "xs_momentum":
        return (
            "Cross-sectional momentum (Jegadeesh & Titman 1993; Moskowitz-Ooi-Pedersen "
            "2012): recent relative strength persists because information diffuses "
            "slowly and flows chase performance. CAVEAT AT REGISTRATION: the universe "
            "(AAPL, MSFT, NVDA) was chosen in 2026, so it is a current-mega-cap "
            "survivor set, not a point-in-time universe. That biases every backtest "
            "number in this entry UPWARD and is why a forward pass alone may not "
            "promote the rule.")
    return (
        "Mean reversion after a shallow drawdown while the long-term trend is intact "
        "(buy-the-dip with a trend filter): forced selling and overreaction push price "
        "below its recent high, and the SMA200 filter keeps the trade out of genuine "
        "downtrends. GLD is a single instrument with 20+ years of history, so the "
        "prior is testable without a survivorship-selected universe.")


def _entry(spec, rec, hid):
    oos = rec.get("oos") or {}
    ci = rec.get("ci95_clustered") or [None, None]
    asset_class = "ETF" if spec["universe"].startswith("single_") else "EQUITY"
    return {
        "id": hid,
        "asset_class": asset_class,
        "family": _family_name(spec),
        "description": _description(spec),
        "test_statistic": (
            "forward only: per-trade mean net return after round-trip cost, with the "
            "t-stat computed over ENTRY-MONTH clusters (>=6 clusters) as well as over "
            "raw trades; both legs must clear t>=%.2f" % GATE_T),
        "acceptance_criteria": {
            "forward_only": True,
            "min_entry_month_clusters": FORWARD_MONTHS,
            "min_forward_trades": FORWARD_MONTHS,
            "forward_mean_net_pct": "> 0",
            "forward_t_clustered": ">= %.2f" % GATE_T,
            "forward_t_raw": ">= %.2f" % GATE_T,
            "cost_bps_rt": 8 if asset_class == "ETF" else 10,
            "verdict_rule": (
                "PASS only on forward data accumulated after 2026-12-07; the historical "
                "window is already consumed and may only be used to REJECT."),
        },
        "economic_prior": _prior(spec),
        "rule_detail": "spec %s: %s" % (
            rec["id"], json.dumps(spec, sort_keys=True, separators=(",", ":"))),
        "status": "PREREGISTERED_FORWARD",
        "registered_at": "2026-12-07",
        "data_sample_lock": (
            "historical cached daily panel (registry_measure.frame) through 2026-12-07 "
            "was already used to find this spec; forward observations must have "
            "entry_ts > 2026-12-07"),
        "paper_only": True,
        "m107_status": (
            "POST_HOC_SURVIVOR. This spec was found by a search over 1,069 enumerated "
            "frontier specs, so it is NOT an ex-ante pre-registration and must never be "
            "cited as one. What is pre-registered here is the FORWARD test: rule, "
            "universe, cost, gate and kill criteria are frozen before the first forward "
            "observation. Backtest numbers below are search evidence only. "
            "INDEPENDENCE: this is one of 7 entries filed together, and 6 of them are "
            "nested variants of a single cross-sectional momentum family (top_k=2 holds "
            "the top-1 name plus the second, at the same lookback), so the effective "
            "number of independent trials is 2, not 7 -- score the family once, never "
            "average the seven p-values."),
        "surviving_spec_id": rec["id"],
        "evidence_at_registration": {
            "tier": "BACKTEST_SEARCH_ARTEFACT",
            "pooled_n": rec.get("n"),
            "oos_n": oos.get("n"),
            "oos_mean_net_pct": oos.get("mean_net_pct"),
            "oos_t_raw": oos.get("t"),
            "oos_t_clustered": rec.get("oos_t_clustered"),
            "entry_month_clusters": rec.get("oos_clusters"),
            "clustered_ci95": ci,
            "bonferroni_gate_at_search_time": rec.get("t_threshold"),
            "note": ("Not evidence for promotion. Registered so the forward clock can "
                     "start at zero."),
        },
        "falsification": (
            "KILL if, on forward entry months after 2026-12-07: (a) mean net per trade "
            "<= 0 at >=%d trades, or (b) forward clustered t < %.2f at >=%d clusters, or "
            "(c) PF < 0.8 at >=%d trades, or (d) fewer than %d forward entry months "
            "within 36 months (data-gap -> UNTESTED, never a pass)."
            % (FORWARD_MONTHS, GATE_T, FORWARD_MONTHS, FORWARD_MONTHS, FORWARD_MONTHS)),
        "kill_criteria": (
            "Any of: forward mean net <= 0; forward clustered t < %.2f; PF < 0.8; "
            "under %d forward trades in 36 months." % (GATE_T, FORWARD_MONTHS)),
        "result": {
            "verdict": "UNTESTED",
            "reason": ("Registered 2026-12-07 for a forward test. No forward "
                       "observations exist yet."),
        },
    }


def build(doc):
    with open(SURVIVORS) as fh:
        survivors = json.load(fh)
    live = [s for s in survivors if not s.get("stale")]
    # Group by family, then the parameters, so consecutive ids read as one family.
    live.sort(key=lambda s: (s["spec"]["family"], s["spec"].get("universe", ""),
                             s["spec"].get("lookback", 0), s["spec"].get("top_k", 0),
                             s["spec"].get("dd_pct", 0)))
    existing = {}
    for e in doc.get("hypotheses") or []:
        sid = e.get("surviving_spec_id")
        if sid:
            existing[sid] = e["id"]
    nxt = _max_id(doc) + 1
    added = []
    for rec in live:
        if rec["id"] in existing:
            continue
        added.append(_entry(rec["spec"], rec, "H-%03d" % nxt))
        existing[rec["id"]] = "H-%03d" % nxt
        nxt += 1
    return live, added, existing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    doc = _registry()
    live, added, existing = build(doc)
    print("%d live frontier survivors; %d already registered; %d to add"
          % (len(live), len(live) - len(added), len(added)))
    for e in added:
        print("  %s <- %s %s" % (e["id"], e["surviving_spec_id"], e["family"]))
    if a.check:
        return 0
    if not added:
        print("nothing to do")
        return 0
    # Textual append, not a json round-trip: re-serialising the registry rewrote
    # 162 unrelated lines, which buries the entry diff and risks churn on a file
    # other agents append to. The insertion point is the close of "hypotheses".
    with open(REGISTRY) as fh:
        text = fh.read()
    marker = '\n    ],\n    "fork2_new_signals"'
    if text.count(marker) != 1:
        print("REFUSING: hypotheses array boundary not found exactly once")
        return 2
    block = ",\n".join(
        "\n".join("    " + ln for ln in json.dumps(e, indent=4, ensure_ascii=False).splitlines())
        for e in added)
    text = text.replace(marker, ",\n" + block + marker, 1)
    with open(REGISTRY, "w") as fh:
        fh.write(text)
    # Verify by parsing the structure the M-107 gate actually reads.
    check = json.loads(text)
    written = [h for h in check["hypotheses"] if h.get("surviving_spec_id")]
    print("wrote %s (+%d entries, %d frontier entries now registered)"
          % (REGISTRY, len(added), len(written)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
