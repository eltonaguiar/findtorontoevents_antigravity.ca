#!/usr/bin/env python3
"""Realized vs expected: each pre-registered test's forward clock against its gate.

Why this exists. prereg_forward.json says how many forward trades have closed. It does
not say how far that is from the gate, how long the gate will take to say anything, or
how the realized numbers compare with the in-sample expectation each test was filed
against. Without those, an empty row looks like a verdict and a good in-sample mean
looks like a promise. This page prints all three per test.

Two rules keep the page honest:
  1. A projection needs a pace. With zero closed forward trades there is no rate, so the
     page says "no pace yet" instead of inventing a date.
  2. The verdict is the runner's (hub_prereg_forward.py). This page shows the gate
     checklist and the runner's verdict; it never computes a competing one.

Run:
  python3 tools/hub_forward_progress.py                  # write json + page
  python3 tools/hub_forward_progress.py --check          # validate inputs only
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
from datetime import date, datetime, timezone

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.cost_readers import (  # noqa: E402
    COST_UNDECLARED, MissingCostError, UNAVAILABLE, cost_display, resolve_cost,
)
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
from tools.hub_variation_lab import bonferroni_t  # noqa: E402  (the ONE hurdle derivation)
from tools.forward_horizon import (  # noqa: E402  (the ONE horizon derivation)
    check as horizon_check, kill_verdict, state as horizon_state,
)
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

FWD_NAME = "docs/strategy_hub/prereg_forward.json"
HUB = os.path.join(ROOT, "docs", "strategy_hub")
DEFS = os.path.join(HUB, "kyt_preregistrations.json")  # the file tools/hub_prereg_forward.py measures; preregistrations.json is retired
FWD = os.path.join(HUB, "prereg_forward.json")
OUT_JSON = os.path.join(HUB, "forward_progress.json")
OUT_HTML = os.path.join(HUB, "forward_progress.html")

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
#: An open leg marked earlier than this many days before the artifact's own
#: generated_at is presented as "open now" but priced at a close nobody would trade
#: on. Mirrors the review repo's tools/forward_progress_parity.py default.
DEFAULT_MAX_MARK_AGE_DAYS = 3

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

def load(path):
    with open(path) as fh:
        return json.load(fh)


def today():
    return pd.Timestamp(date.today())


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def unit_n(t):
    """Closed ROUND TRIPS (TD-1) for one forward row.

    prereg_forward.json written before TD-1 carried only `n`, which was the leg count of
    a single-leg rule - the same number. Reading `n` as the fallback keeps an older file
    renderable without pretending a multi-leg rule was ever counted as round trips.
    """
    v = t.get("n_round_trips")
    return int(v if v is not None else (t.get("n") or 0))


def unit_legs(t):
    v = t.get("n_legs")
    return int(v if v is not None else (t.get("n") or 0))


<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
def gate_state(t):
    """Which gate components the realized numbers already meet, and which are unknown.

    None means "not decidable yet" (n below the gate): printing False there would read
    as a failure, and printing True would read as a pass. Both would be wrong.
    """
    g = t.get("gate") or {}
<<<<<<< HEAD
<<<<<<< HEAD
    n = unit_n(t)
=======
    n = int(t.get("n") or 0)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    n = unit_n(t)
>>>>>>> origin/main
    min_n = int(g.get("min_n") or g.get("min_closed_trades") or 0)
    if n < min_n:
        return {"n": False, "net": None, "pf": None, "t": None}
    mean, tval, pf = t.get("mean_net_pct"), t.get("t"), t.get("pf")
    return {"n": True,
            "net": (mean or 0) > float(g.get("net_gt") or 0),
            "pf": (pf or 0) >= float(g.get("pf_min") or g.get("min_pf") or 0),
            "t": (tval or 0) >= float(g.get("t_min") or g.get("min_t") or 0)}


def progress(t, now):
    """Closed-trade progress, pace since forward_start, and the projected n-gate date."""
    g = t.get("gate") or {}
<<<<<<< HEAD
<<<<<<< HEAD
    n = unit_n(t)
=======
    n = int(t.get("n") or 0)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    n = unit_n(t)
>>>>>>> origin/main
    min_n = int(g.get("min_n") or g.get("min_closed_trades") or 0)
    fs = pd.Timestamp(str(t.get("forward_start"))[:10])
    last = pd.Timestamp(str(t["last"])[:10]) if t.get("last") else None
    end = last or now
    span = max((end - fs).days, 1)
    rate = n / span
    remaining = max(min_n - n, 0)
    eta_days = int(round(remaining / rate)) if rate > 0 and remaining else (
        0 if remaining == 0 else None)
    eta = (end + pd.Timedelta(days=eta_days)) if eta_days is not None else None
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    return {"min_n": min_n, "n": n, "n_legs": unit_legs(t),
            "n_open_censored": t.get("n_open_censored"),
            "trade_definition": t.get("trade_definition"),
            "n_pct": round(100.0 * n / min_n, 1) if min_n else None,
<<<<<<< HEAD
=======
    return {"min_n": min_n, "n": n, "n_pct": round(100.0 * n / min_n, 1) if min_n else None,
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
            "days_open": max((now - fs).days, 0),
            "span_days": span, "rate_per_day": round(rate, 4),
            "remaining": remaining,
            "eta_days": eta_days,
            "eta_date": eta.strftime("%Y-%m-%d") if eta is not None else None,
            "pace_note": ("no pace yet: 0 closed forward trades since %s"
                          % fs.strftime("%Y-%m-%d")) if n == 0 else None}


def expected_vs_realized(t):
    """In-sample expectation beside the forward one, on the same three measures."""
    ins = t.get("expected") or t.get("in_sample") or {}
    rows = []
    for key, label, form in (("n", "closed trades", "%d"),
                             ("mean_net_pct", "mean net %", "%+.3f%%"),
                             ("pf", "PF", "%.2f"),
                             ("t", "t", "%.2f"),
                             ("win_pct", "win %", "%.1f%%")):
        exp = ins.get(key)
        real = t.get(key)
        exp_s = (form % exp) if isinstance(exp, (int, float)) else "&mdash;"
        real_s = (form % real) if isinstance(real, (int, float)) else "&mdash;"
        delta = ""
        if isinstance(exp, (int, float)) and isinstance(real, (int, float)) and key != "n":
            delta = "%+.2f" % (real - exp)
        rows.append((label, exp_s, real_s, delta))
    return rows


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def _filed_t_min(gate):
    """The t bar a test FILED (either dialect), or None when it filed none."""
    g = gate or {}
    v = g.get("t_min", g.get("min_t"))
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def family_denominators(defs):
    """Computed Bonferroni denominator per family: live tests + retired ones still counted.

    Twin of the loop in tools/hub_prereg_forward.py::main(). A retired trial was still
    a filed hypothesis, so it stays in its family's denominator; dropping it lowers the
    bar for the tests that survived it (z_fade 5 -> 4 moved the bar 2.58 -> 2.50).
    """
    trials = {}
    live = {t.get("id") for t in defs.get("tests") or []}
    for t in defs.get("tests") or []:
        fam = t.get("family")
        if not fam:
            continue
        trials[fam] = trials.get(fam, 0) + 1
    retired = (defs.get("multiple_testing") or {}).get("retired_trials_counted") or {}
    for rid, fam in retired.items():
        if rid in live:
            continue          # still live: already counted above
        trials[fam] = trials.get(fam, 0) + 1
    return trials


def expected_gates(defs):
    """Per live test id: family, trials, enforced hurdle, filed hurdle.

    Three surfaces publish one bar: this writer (the artifact), the review repo's
    `tools/forward_progress_parity.py` (the gate over the artifact) and
    `tools/hub_prereg_forward.py` (the runner that measures t against it). Measured
    2026-12-08, the artifact published z_fade `t_min 2.50 / trials 4` while the runner
    enforced 2.58 over 5 trials -- a forward t in [2.50, 2.58) read PASS on the site
    and FORWARD_FAILED in the runner. The runner was fixed downstream into the mirror;
    this function is the same assertion at the SOURCE, so a stale or edited
    prereg_forward.json cannot republish a weak bar for hours.

    Returns (gates, problems). A missing denominator or filed bar is UNKNOWN, never a
    default: the test is reported and the write refused.
    """
    mt = defs.get("multiple_testing") or {}
    declared = mt.get("family_trials") or {}
    computed = family_denominators(defs)
    problems = []
    for fam in sorted(set(declared) | set(computed)):
        if fam not in declared:
            problems.append("%s: computed %d trial(s), but the registry declares no "
                            "family_trials entry" % (fam, computed.get(fam, 0)))
        elif int(declared[fam]) != computed.get(fam, 0):
            problems.append("%s: family_trials=%s but live tests + retired_trials_counted "
                            "= %d" % (fam, declared[fam], computed.get(fam, 0)))
    superseded = {e.get("id") for e in defs.get("superseded_entries") or []
                  if isinstance(e, dict) and e.get("id")}
    out = {}
    for t in defs.get("tests") or []:
        tid, fam = t.get("id"), t.get("family")
        if not tid or tid in superseded:
            continue
        trials = computed.get(fam)
        filed = _filed_t_min(t.get("gate"))
        if trials is None or filed is None:
            out[tid] = {"family": fam, "trials": trials, "filed_t_min": filed,
                        "t_min": None,
                        "unknown": ("family trials" if trials is None else "filed t_min")}
            continue
        out[tid] = {"family": fam, "trials": trials, "filed_t_min": filed,
                    "t_min": max(filed, bonferroni_t(trials))}
    return out, problems


def audit_measured_gates(fwd, gates, retired_ids=(), tol=1e-6):
    """Problems where prereg_forward.json's own gate disagrees with the registry.

    The measured file carries `gate` forward from the runner, which stamps
    `t_min = max(filed, bonferroni_t(trials))` and `trials`. If it does not, either the
    measurement predates a registry change or it was edited: in both cases its verdict
    was computed against the wrong bar, so re-stamping the number here would publish a
    verdict that contradicts its own gate.
    """
    problems = []
    retired_ids = set(retired_ids or ())
    for t in fwd.get("tests") or []:
        tid = t.get("id")
        if tid in retired_ids:
            continue          # retired trial: counted in the denominator, not published
        exp = gates.get(tid)
        if exp is None:
            problems.append("%s: measured test has no live registry entry (supersede it "
                            "or drop it from prereg_forward.json)" % tid)
            continue
        gate = t.get("gate") or {}
        if exp.get("t_min") is None:
            problems.append("%s: registry cannot derive a hurdle (%s) - publish UNKNOWN "
                            "rather than a default" % (tid, exp.get("unknown")))
            continue
        trials = gate.get("trials")
        if trials is None:
            problems.append("%s: measured gate publishes no trials - the denominator is "
                            "UNKNOWN, the bar cannot be verified" % tid)
        elif int(trials) != exp["trials"]:
            problems.append("%s: measured gate.trials=%r but family %s declares %d "
                            "(live tests + retired_trials_counted)"
                            % (tid, trials, exp["family"], exp["trials"]))
        tmin = _filed_t_min(gate)
        if tmin is None or abs(tmin - float(exp["t_min"])) > tol:
            problems.append("%s: measured gate.t_min=%r but the enforced bar is %.4f "
                            "(max of filed %.4f and bonferroni_t(%d)=%.4f) - re-run "
                            "tools/hub_prereg_forward.py"
                            % (tid, gate.get("t_min"), exp["t_min"], exp["filed_t_min"],
                               exp["trials"], bonferroni_t(exp["trials"])))
    return problems


def audit_marks(tests, gen_day, max_mark_age_days=DEFAULT_MAX_MARK_AGE_DAYS):
    """Problems with the open legs the artifact will publish as "open now".

    An open position is shown as a live mark, so it must carry a mark and a mark date,
    and the date must be recent relative to the artifact's own generated_at. This is
    the source-side twin of the mark clause in the review repo's parity gate: a stale
    measurement used to publish yesterday's prices as today's with no disclosure.
    """
    problems = []
    for t in tests:
        tid = t.get("id")
        legs = ((t.get("realized") or {}).get("open_positions")) or []
        for i, leg in enumerate(legs):
            label = "%s leg %d (%s)" % (tid, i, leg.get("symbol") or "?")
            absent = [k for k in ("mark", "mark_date", "unrealized_pct")
                      if leg.get(k) is None]
            if absent:
                problems.append("%s: open leg publishes no %s" % (label, "/".join(absent)))
                continue
            try:
                md = date.fromisoformat(str(leg.get("mark_date"))[:10])
            except (TypeError, ValueError):
                problems.append("%s: mark_date %r is not a date" % (label, leg.get("mark_date")))
                continue
            if gen_day is None:
                problems.append("%s: artifact has no parsable generated_at - the mark age "
                                "cannot be bounded" % label)
                continue
            age = (gen_day - md).days
            if age > max_mark_age_days:
                problems.append("%s: marked at %s, %d day(s) before the artifact's own "
                                "generated_at %s (max %d) - the 'open now' row would be "
                                "priced at a stale close"
                                % (label, md, age, gen_day, max_mark_age_days))
            elif age < 0:
                problems.append("%s: mark_date %s is after generated_at %s"
                                % (label, md, gen_day))
    return problems


def build(now, defs_path=None, fwd_path=None, max_mark_age_days=DEFAULT_MAX_MARK_AGE_DAYS):
    d = load(defs_path or DEFS)
    f = load(fwd_path or FWD)
    gates, problems = expected_gates(d)
    retired = {e.get("id") for e in d.get("superseded_entries") or []
               if isinstance(e, dict) and e.get("id")}
    retired |= set(((d.get("multiple_testing") or {}).get("retired_trials_counted") or {}))
    problems += audit_measured_gates(f, gates, retired)
<<<<<<< HEAD
=======
def build(now):
    d = load(DEFS)
    f = load(FWD)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    gtests = {x["id"]: x for x in d.get("tests") or []}
    out = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "schema": "strategy-hub-forward-progress/v1",
           "registered_at": f.get("registered_at"),
           "source": "docs/strategy_hub/prereg_forward.json (measured by tools/hub_prereg_forward.py)",
           "tests": []}
    for t in f.get("tests") or []:
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        if t.get("id") in retired:
            continue          # retired trial: it stays in the denominator, not the page
        g = gtests.get(t.get("id")) or {}
        hz = g.get("horizon")
        pr = progress(t, now)
        h_state = horizon_state(hz, now, t.get("n"))
        verdict = t.get("verdict")
        if h_state == "EVIDENCE_KILL":
            # The filed rule: at the fixed horizon an unmet sample minimum is a kill,
            # not a longer wait. The runner has no horizon, so the published verdict is
            # replaced here rather than left reading INSUFFICIENT_N forever.
            verdict = kill_verdict(hz, t.get("n"))
<<<<<<< HEAD
=======
        g = gtests.get(t.get("id")) or {}
        pr = progress(t, now)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
        out["tests"].append({
            "id": t.get("id"), "family": t.get("family"), "params": t.get("params"),
            "asset_class": t.get("asset_class"), "universe": t.get("universe"),
            "rule": g.get("rule") or t.get("rule"),
            "forward_start": t.get("forward_start"), "registered_at": t.get("registered_at"),
            **cost_block(t),
            # Carry the runner's filter so a reader of this JSON does not see None for a
            # test the runner measures with a regime gate (params also carries it).
            "entry_filter": t.get("entry_filter"),
            "gate": t.get("gate"),
            "expected": t.get("in_sample"),
            "realized": {k: t.get(k) for k in
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
                         ("n", "n_round_trips", "n_legs", "n_open_censored",
                          "trade_definition", "trade_unit_violations",
                          "mean_net_pct", "t", "pf", "win_pct", "first", "last",
                          "max_dd_pct", "open_positions")},
            "progress": pr,
            "horizon": hz,
            "horizon_state": h_state,
            "gates": gate_state(t),
            "verdict": verdict,
<<<<<<< HEAD
=======
                         ("n", "mean_net_pct", "t", "pf", "win_pct", "first", "last",
                          "max_dd_pct", "open_positions")},
            "progress": pr,
            "gates": gate_state(t),
            "verdict": t.get("verdict"),
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
            "errors": t.get("errors") or [],
        })
    out["caveats"] = f.get("caveats") or []
    out["note"] = ("The projection is a pace, not a promise: it extrapolates the closed "
                   "trades seen since forward_start. A test with 0 closed trades has no "
                   "pace and gets no date. The verdict is the runner's, not this page's.")
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    # The mark clause needs a calendar day: `now` is the day the artifact is stamped with.
    gen_day = now.date() if hasattr(now, "date") else now
    problems += audit_marks(out["tests"], gen_day, max_mark_age_days)
    # A test with no frozen horizon (or one that no longer reproduces from its filed
    # in-sample block) has no date at which the evidence kill can fire.
    problems += horizon_check(d)
    declared_trials = (d.get("multiple_testing") or {}).get("family_trials") or {}
    computed_trials = family_denominators(d)
    fams = {g.get("family") for g in gates.values() if g.get("family")} | set(computed_trials)
    out["gate_provenance"] = {
        "registry": os.path.relpath(defs_path or DEFS, ROOT).replace(os.sep, "/"),
        "measured": os.path.relpath(fwd_path or FWD, ROOT).replace(os.sep, "/"),
        "max_mark_age_days": max_mark_age_days,
        "family_trials": {
            fam: {"declared": declared_trials.get(fam), "computed": computed_trials.get(fam)}
            for fam in sorted(fams)},
        "tests": {tid: {k: g.get(k) for k in
                        ("family", "trials", "filed_t_min", "t_min")}
                  for tid, g in sorted(gates.items())},
        "horizons": {t["id"]: {"end_date": (t.get("horizon") or {}).get("end_date"),
                               "horizon_days": (t.get("horizon") or {}).get("horizon_days"),
                               "method": (t.get("horizon") or {}).get("method"),
                               "state": t.get("horizon_state")}
                     for t in out["tests"]},
        "checked_by": ("this writer at write time; twin gate "
                       "tools/forward_progress_parity.py in the review repo"),
    }
    if problems:
        raise SystemExit(
            "refusing to publish docs/strategy_hub/forward_progress.json: the measured "
            "gate or its marks disagree with the registry (fix the measurement, not this "
            "page):\n  " + "\n  ".join(problems))
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    return out


def bar(pct, tone):
    w = max(0.0, min(100.0, pct or 0.0))
    return ("<div class='bar'><i class='%s' style='width:%.1f%%'></i></div>" % (tone, w))


def fmt(x, form):
    return (form % x) if isinstance(x, (int, float)) else "&mdash;"


def test_cost(t):
    """(cost_bps, provenance) for one pre-registered test, or MissingCostError.

    A test that has not declared its round-trip cost has no cost to print. It used
    to print "cost 0.0 bps", which reads as a measured free strategy on a page
    whose whole purpose is to compare realized numbers against a costed gate.
    """
    return resolve_cost(t, source=FWD_NAME, row_id=t.get("id"))


def cost_label(t):
    """The string a card prints for the test's cost: the number or Unavailable."""
    try:
        cost, _prov = test_cost(t)
    except MissingCostError:
        return UNAVAILABLE
    return cost_display(cost)


def cost_block(t):
    """The cost fields a downstream reader of forward_progress.json needs.

    A declared cost keeps the exact number the file already carried; an undeclared
    one is null and carries the marker, so the JSON never invents a 0.0 either.
    """
    try:
        cost, _prov = test_cost(t)
    except MissingCostError as exc:
        return {"cost_bps_rt": None, "cost_status": COST_UNDECLARED,
                "cost_undeclared_reason": str(exc)}
    return {"cost_bps_rt": cost}


def badge(t):
    v = str(t.get("verdict") or "?")
    tone = ("beat" if v.startswith("FORWARD_GATE_PASSED") else
            "lag" if v.startswith("FORWARD_FAILED") else "mut")
    return "<span class='%s'>%s</span>" % (tone, html.escape(v))


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def horizon_line(t):
    """The FROZEN deadline for this test, as page text.

    One derivation for every renderer: `rows_html` (the table) and `render()` (the
    cards the published page actually uses) must print the same string, and a test
    with no filed block must say so instead of silently showing only the pace date.
    Measured 2026-12-08: the block was published in the JSON but `render()` printed
    nothing, so the page a reader sees still had only the realized-pace projection.
    """
    hz = t.get("horizon") or {}
    if hz.get("end_date"):
        return ("<span class='sub'>fixed horizon %s (%s d, %s)</span>"
                % (html.escape(str(hz["end_date"])), hz.get("horizon_days"),
                   html.escape(str(hz.get("method")))))
    return "<span class='lag'>fixed horizon UNKNOWN &mdash; no filed horizon block</span>"


<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
def rows_html(tests):
    out = []
    for t in tests:
        pr, gs = t["progress"], t["gates"]
        gr = t.get("gate") or {}
        pct = pr.get("n_pct") or 0.0
        tone = "beat" if gs.get("n") else "mut"
        eta = (pr.get("eta_date") or "&mdash;")
        if pr.get("eta_days") is not None and pr.get("n"):
            eta += "<br><span class='sub'>%d d at %s/day</span>" % (
                pr["eta_days"], pr.get("rate_per_day"))
        if pr.get("pace_note"):
            eta = "<span class='lag'>%s</span>" % html.escape(pr["pace_note"])
<<<<<<< HEAD
<<<<<<< HEAD
        # The pace date above MOVES with realized progress; this one is filed and
        # frozen. Printed together so a reader can tell a projection from a deadline.
        eta += "<br>" + horizon_line(t)
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
        p = t.get("params") or {}
=======
        # The pace date above MOVES with realized progress; this one is filed and
        # frozen. Printed together so a reader can tell a projection from a deadline.
        eta += "<br>" + horizon_line(t)
        p = t.get("params") or {}
        def need(key):
            """A null hurdle is ABSENT, not zero: printing "need 0.00" turns "no bar" into the
            loosest possible bar, the opposite of what a missing gate means."""
            v = gr.get(key)
            return "need %.2f" % float(v) if v is not None else "need UNKNOWN"
>>>>>>> origin/main
        gate_cells = "".join(
            "<span class='%s'>%s</span>" % (
                "beat" if gs.get(k) else "lag" if gs.get(k) is False else "mut",
                label)
            for k, label in (("n", "n"), ("net", "net"), ("pf", "PF"), ("t", "t")))
        out.append(
            "<tr><td><b>%s</b><br><span class='sub'>%s %s/%s</span></td>"
            "<td class='num'>%d / %d%s</td><td>%s</td><td class='num'>%s</td>"
            "<td>%s<br><span class='sub'>%s &rarr; %s</span></td>"
<<<<<<< HEAD
            "<td class='num'>%s<br><span class='sub'>need %.2f</span></td>"
            "<td class='num'>%s<br><span class='sub'>need %.2f</span></td>"
            "<td class='num'>%s<br><span class='sub'>need %.2f</span></td>"
            "<td>%s</td><td>%s</td></tr>"
            % (html.escape(str(t.get("id"))), html.escape(str(t.get("family"))),
               p.get("lookback"), p.get("threshold"),
<<<<<<< HEAD
               pr.get("n"), pr.get("min_n"),
               "<span class='sub'> (%.0f%%) &middot; %d legs</span>" % (pct, pr.get("n_legs") or 0),
=======
               pr.get("n"), pr.get("min_n"), "<span class='sub'> (%.0f%%)</span>" % pct,
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
            "<td class='num'>%s<br><span class='sub'>%s</span></td>"
            "<td class='num'>%s<br><span class='sub'>%s</span></td>"
            "<td class='num'>%s<br><span class='sub'>%s</span></td>"
            "<td>%s</td><td>%s</td></tr>"
            % (html.escape(str(t.get("id"))), html.escape(str(t.get("family"))),
               p.get("lookback"), p.get("threshold"),
               pr.get("n"), pr.get("min_n"),
               "<span class='sub'> (%.0f%%) &middot; %d legs</span>" % (pct, pr.get("n_legs") or 0),
>>>>>>> origin/main
               bar(pct, tone), html.escape(str(t.get("forward_start"))),
               html.escape(str(t.get("registered_at"))[:10]),
               html.escape(str(t.get("realized", {}).get("first") or "&mdash;")),
               html.escape(str(t.get("realized", {}).get("last") or "no trade has closed")),
               fmt(t.get("realized", {}).get("mean_net_pct"), "%+.3f%%"),
<<<<<<< HEAD
               float(gr.get("net_gt") or 0),
               fmt(t.get("realized", {}).get("pf"), "%.2f"),
               float(gr.get("pf_min") or 0),
               fmt(t.get("realized", {}).get("t"), "%.2f"),
               float(gr.get("t_min") or 0),
=======
               need("net_gt"),
               fmt(t.get("realized", {}).get("pf"), "%.2f"),
               need("pf_min"),
               fmt(t.get("realized", {}).get("t"), "%.2f"),
               need("t_min"),
>>>>>>> origin/main
               gate_cells, badge(t)))
    return "".join(out)


def ev_table(t):
    rows = "".join(
        "<tr><td>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td></tr>"
        % (label, exp, real, delta or "&mdash;")
        for label, exp, real, delta in expected_vs_realized(t))
    return ("<table class='mini'><tr><th>measure</th><th>expected (in-sample)</th>"
            "<th>realized (forward)</th><th>delta</th></tr>%s</table>" % rows)


def render(doc):
    tests = doc.get("tests") or []
    n_ready = sum(1 for t in tests if (t["progress"].get("n") or 0) >=
                  (t["progress"].get("min_n") or 0))
    tldr = ("<b>%d of %d tests</b> have reached their n gate; <b>%d</b> still need closed "
            "forward trades before anything can be said." %
            (n_ready, len(tests), len(tests) - n_ready))
    blocks = []
    for t in tests:
        pr = t["progress"]
        blocks.append(
            "<div class='testcard'><b>%s</b> &middot; %s &middot; %s &middot; cost "
            "%s<br><span class='sub'>%s</span>"
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
            "<div style='margin:8px 0 2px'>closed forward round trips (TD-1): "
            "<b>%d of %d</b> (%.0f%%)%s</div>"
            "%s<div class='grid'><div><b>Expected</b> (in-sample, selection-inflated)%s</div>"
            "<div><b>Realized</b> (forward, the only out-of-sample read)</div>"
            "<div><b>Pace</b><br>started %s &middot; open %d d &middot; last closed %s<br>"
            "%s<br>%s</div><div><b>Verdict</b><br>%s</div></div></div>"
<<<<<<< HEAD
=======
            "<div style='margin:8px 0 2px'>closed forward trades: <b>%d of %d</b> (%.0f%%)</div>"
            "%s<div class='grid'><div><b>Expected</b> (in-sample, selection-inflated)%s</div>"
            "<div><b>Realized</b> (forward, the only out-of-sample read)</div>"
            "<div><b>Pace</b><br>started %s &middot; open %d d &middot; last closed %s<br>"
            "%s</div><div><b>Verdict</b><br>%s</div></div></div>"
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
            % (html.escape(str(t.get("id"))), html.escape(str(t.get("family"))),
               html.escape(str(t.get("asset_class"))),
               html.escape(cost_label(t)),
               html.escape(str(t.get("rule"))),
               pr.get("n"), pr.get("min_n"), pr.get("n_pct") or 0,
<<<<<<< HEAD
<<<<<<< HEAD
               " &middot; %d legs &middot; %s censored"
               % (pr.get("n_legs"), pr.get("n_open_censored")),
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
               " &middot; %d legs &middot; %s censored"
               % (pr.get("n_legs"), pr.get("n_open_censored")),
>>>>>>> origin/main
               bar(pr.get("n_pct") or 0, "beat" if pr.get("remaining") == 0 else "mut"),
               ev_table(t), html.escape(str(t.get("forward_start"))),
               pr.get("days_open"),
               html.escape(str(t["realized"].get("last") or "no trade has closed")),
               (("<span class='lag'>%s</span>" % html.escape(pr["pace_note"]))
                if pr.get("pace_note") else
                ("n gate projected <b>%s</b>" % pr.get("eta_date"))
                if pr.get("eta_date") else "&mdash;"),
<<<<<<< HEAD
<<<<<<< HEAD
               horizon_line(t), badge(t)))
=======
               badge(t)))
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
               horizon_line(t), badge(t)))
>>>>>>> origin/main
    caveat = "".join("<li>%s</li>" % html.escape(c) for c in doc.get("caveats") or [])
    page = PAGE.replace("__GEN__", html.escape(str(doc.get("generated_at"))))
    page = page.replace("__REG__", html.escape(str(doc.get("registered_at"))))
    page = page.replace("__TLDR__", tldr)
    page = page.replace("__BLOCKS__", "".join(blocks))
    page = page.replace("__CAVEATS__", caveat)
    page = page.replace("__NOTE__", html.escape(str(doc.get("note"))))
    return page


PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Realized vs expected — pre-registered forward tests</title>
<style>
body{font-family:ui-sans-serif,system-ui,sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:24px}
h1{font-size:1.5rem;margin:0 0 4px}h2{font-size:1rem;margin:18px 0 6px}
.meta,.sub{color:#8b949e;font-size:.8rem}.sub{font-size:.72rem}
.warn{border-left:3px solid #d29922;background:#161b22;padding:8px 12px;margin:12px 0;font-size:.86rem}
.tldr{background:#0f1a26;border-left:3px solid #3fb950;padding:10px 14px;margin:12px 0;font-size:.9rem;border-radius:6px;line-height:1.5}
table{border-collapse:collapse;width:100%;background:#161b22;font-size:.8rem;margin:8px 0}
th,td{border:1px solid #30363d;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#21262d}.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.beat{color:#3fb950}.lag{color:#d29922}.mut{color:#8b949e}
.bar{background:#21262d;border:1px solid #30363d;border-radius:99px;height:8px;width:100%;margin-top:4px;overflow:hidden}
.bar i{display:block;height:100%;background:#1f6feb}.bar i.beat{background:#3fb950}.bar i.mut{background:#6e7681}
.testcard{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:10px 14px;margin:12px 0;font-size:.82rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-top:8px}
.mini{border-collapse:collapse;font-size:.76rem;margin:6px 0}.mini td,.mini th{border:1px solid #30363d;padding:3px 6px}
a{color:#58a6ff}
</style></head><body>
<h1>Realized vs expected — the pre-registered forward tests</h1>
<div class="meta">strategy-hub-forward-progress/v1 · registered __REG__ · generated __GEN__ ·
<a href="strategies.html">&larr; back to the hub</a></div>
<div class="warn"><b>PAPER ONLY.</b> No orders, no capital, not investment advice. These rows are
filed <i>before</i> their forward data existed; nothing here can be promoted without a human.</div>
<div class="tldr">__TLDR__<div class="sub" style="margin-top:4px">__NOTE__</div></div>
<h2>Per test</h2>
__BLOCKS__
<h2>Caveats</h2><ul class="meta">__CAVEATS__</ul>
<div class="meta">Source: <code>docs/strategy_hub/prereg_forward.json</code> (measured by
<code>tools/hub_prereg_forward.py</code>), gates from
<code>docs/strategy_hub/kyt_preregistrations.json</code>. This page is generated by
<code>tools/hub_forward_progress.py</code>; it re-prints the runner's verdict and never
computes a competing one.</div>
</body></html>"""


<<<<<<< HEAD
=======
def assert_page_horizons(page, tests):
    """The published page must print one frozen-horizon marker per published test.

    Measured 2026-12-08: `render()` was fixed to print the horizon, the unit test
    passed, and the committed artifact still carried none -- it had been generated by
    the pre-fix render and NOTHING compared the page to the JSON that shipped beside
    it. A page that silently drops the deadline shows only the realized-pace
    projection, and that projection moves forward whenever a test stalls, which is the
    exact dishonesty the frozen horizon was filed to prevent. So the check lives in the
    writer: render -> verify -> write, and a page missing a marker is never published.
    """
    missing = []
    for t in tests:
        hz = t.get("horizon") or {}
        need = ("fixed horizon %s" % hz["end_date"]) if hz.get("end_date") \
            else "fixed horizon UNKNOWN"
        if need not in page:
            missing.append("%s (%s)" % (t.get("id"), need))
    if missing:
        raise SystemExit(
            "forward-progress page refuses to publish: %d of %d test(s) carry a "
            "horizon block in the JSON but no fixed-horizon marker on the page: %s"
            % (len(missing), len(tests), ", ".join(missing)))
    return page


>>>>>>> origin/main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out-json", default=OUT_JSON)
    ap.add_argument("--out-html", default=OUT_HTML)
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    ap.add_argument("--defs", default=DEFS, help="registry the gate is verified against")
    ap.add_argument("--measured", default=FWD, help="prereg_forward.json to publish")
    ap.add_argument("--max-mark-age-days", type=int, default=DEFAULT_MAX_MARK_AGE_DAYS,
                    help="refuse an open leg marked more than N days before generated_at")
    a = ap.parse_args()
    doc = build(today(), defs_path=a.defs, fwd_path=a.measured,
                max_mark_age_days=a.max_mark_age_days)
    if a.check:
        prov = doc.get("gate_provenance") or {}
        for fam, t in sorted((prov.get("family_trials") or {}).items()):
            print("%s: trials declared %s / computed %s" % (fam, t.get("declared"),
                                                            t.get("computed")))
        for tid, t in sorted((prov.get("tests") or {}).items()):
            print("%s %s: trials=%s filed t_min=%s enforced=%.4f"
                  % (tid, t.get("family"), t.get("trials"), t.get("filed_t_min"),
                     t.get("t_min") or 0.0))
<<<<<<< HEAD
=======
    a = ap.parse_args()
    doc = build(today())
    if a.check:
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
        for t in doc["tests"]:
            print("%s %s: n=%d/%d eta=%s verdict=%s"
                  % (t["id"], t["family"], t["progress"]["n"],
                     t["progress"]["min_n"], t["progress"].get("eta_date"),
                     t["verdict"]))
<<<<<<< HEAD
<<<<<<< HEAD
        print("forward-progress OK: %d test(s); gate and marks verified against %s"
              % (len(doc["tests"]), prov.get("registry")))
        return
    tmp = a.out_json + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
=======
        print("forward-progress OK: %d test(s)" % len(doc["tests"]))
        return
    tmp = a.out_json + ".tmp"
    with open(tmp, "w") as fh:
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
        json.dump(doc, fh, indent=1)
    os.replace(tmp, a.out_json)
    page = render(doc)
    tmp = a.out_html + ".tmp"
<<<<<<< HEAD
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
=======
    with open(tmp, "w") as fh:
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        print("forward-progress OK: %d test(s); gate and marks verified against %s"
              % (len(doc["tests"]), prov.get("registry")))
        return
    # Verify the PAGE before writing anything: a render that drops the frozen horizon
    # must fail loudly here instead of publishing a page whose deadline is invisible.
    page = assert_page_horizons(render(doc), doc.get("tests") or [])
    tmp = a.out_json + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=1)
    os.replace(tmp, a.out_json)
    tmp = a.out_html + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
>>>>>>> origin/main
        fh.write(page)
    os.replace(tmp, a.out_html)
    print("wrote %s (%d bytes) and %s" % (a.out_html, len(page), a.out_json))


if __name__ == "__main__":
    main()
