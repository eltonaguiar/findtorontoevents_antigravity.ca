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

FWD_NAME = "docs/strategy_hub/prereg_forward.json"
HUB = os.path.join(ROOT, "docs", "strategy_hub")
DEFS = os.path.join(HUB, "kyt_preregistrations.json")  # the file tools/hub_prereg_forward.py measures; preregistrations.json is retired
FWD = os.path.join(HUB, "prereg_forward.json")
OUT_JSON = os.path.join(HUB, "forward_progress.json")
OUT_HTML = os.path.join(HUB, "forward_progress.html")


def load(path):
    with open(path) as fh:
        return json.load(fh)


def today():
    return pd.Timestamp(date.today())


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


def gate_state(t):
    """Which gate components the realized numbers already meet, and which are unknown.

    None means "not decidable yet" (n below the gate): printing False there would read
    as a failure, and printing True would read as a pass. Both would be wrong.
    """
    g = t.get("gate") or {}
    n = unit_n(t)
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
    n = unit_n(t)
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
    return {"min_n": min_n, "n": n, "n_legs": unit_legs(t),
            "n_open_censored": t.get("n_open_censored"),
            "trade_definition": t.get("trade_definition"),
            "n_pct": round(100.0 * n / min_n, 1) if min_n else None,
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


def build(now):
    d = load(DEFS)
    f = load(FWD)
    gtests = {x["id"]: x for x in d.get("tests") or []}
    out = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "schema": "strategy-hub-forward-progress/v1",
           "registered_at": f.get("registered_at"),
           "source": "docs/strategy_hub/prereg_forward.json (measured by tools/hub_prereg_forward.py)",
           "tests": []}
    for t in f.get("tests") or []:
        g = gtests.get(t.get("id")) or {}
        pr = progress(t, now)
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
                         ("n", "n_round_trips", "n_legs", "n_open_censored",
                          "trade_definition", "trade_unit_violations",
                          "mean_net_pct", "t", "pf", "win_pct", "first", "last",
                          "max_dd_pct", "open_positions")},
            "progress": pr,
            "gates": gate_state(t),
            "verdict": t.get("verdict"),
            "errors": t.get("errors") or [],
        })
    out["caveats"] = f.get("caveats") or []
    out["note"] = ("The projection is a pace, not a promise: it extrapolates the closed "
                   "trades seen since forward_start. A test with 0 closed trades has no "
                   "pace and gets no date. The verdict is the runner's, not this page's.")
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
        p = t.get("params") or {}
        gate_cells = "".join(
            "<span class='%s'>%s</span>" % (
                "beat" if gs.get(k) else "lag" if gs.get(k) is False else "mut",
                label)
            for k, label in (("n", "n"), ("net", "net"), ("pf", "PF"), ("t", "t")))
        out.append(
            "<tr><td><b>%s</b><br><span class='sub'>%s %s/%s</span></td>"
            "<td class='num'>%d / %d%s</td><td>%s</td><td class='num'>%s</td>"
            "<td>%s<br><span class='sub'>%s &rarr; %s</span></td>"
            "<td class='num'>%s<br><span class='sub'>need %.2f</span></td>"
            "<td class='num'>%s<br><span class='sub'>need %.2f</span></td>"
            "<td class='num'>%s<br><span class='sub'>need %.2f</span></td>"
            "<td>%s</td><td>%s</td></tr>"
            % (html.escape(str(t.get("id"))), html.escape(str(t.get("family"))),
               p.get("lookback"), p.get("threshold"),
               pr.get("n"), pr.get("min_n"),
               "<span class='sub'> (%.0f%%) &middot; %d legs</span>" % (pct, pr.get("n_legs") or 0),
               bar(pct, tone), html.escape(str(t.get("forward_start"))),
               html.escape(str(t.get("registered_at"))[:10]),
               html.escape(str(t.get("realized", {}).get("first") or "&mdash;")),
               html.escape(str(t.get("realized", {}).get("last") or "no trade has closed")),
               fmt(t.get("realized", {}).get("mean_net_pct"), "%+.3f%%"),
               float(gr.get("net_gt") or 0),
               fmt(t.get("realized", {}).get("pf"), "%.2f"),
               float(gr.get("pf_min") or 0),
               fmt(t.get("realized", {}).get("t"), "%.2f"),
               float(gr.get("t_min") or 0),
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
            "<div style='margin:8px 0 2px'>closed forward round trips (TD-1): "
            "<b>%d of %d</b> (%.0f%%)%s</div>"
            "%s<div class='grid'><div><b>Expected</b> (in-sample, selection-inflated)%s</div>"
            "<div><b>Realized</b> (forward, the only out-of-sample read)</div>"
            "<div><b>Pace</b><br>started %s &middot; open %d d &middot; last closed %s<br>"
            "%s</div><div><b>Verdict</b><br>%s</div></div></div>"
            % (html.escape(str(t.get("id"))), html.escape(str(t.get("family"))),
               html.escape(str(t.get("asset_class"))),
               html.escape(cost_label(t)),
               html.escape(str(t.get("rule"))),
               pr.get("n"), pr.get("min_n"), pr.get("n_pct") or 0,
               " &middot; %d legs &middot; %s censored"
               % (pr.get("n_legs"), pr.get("n_open_censored")),
               bar(pr.get("n_pct") or 0, "beat" if pr.get("remaining") == 0 else "mut"),
               ev_table(t), html.escape(str(t.get("forward_start"))),
               pr.get("days_open"),
               html.escape(str(t["realized"].get("last") or "no trade has closed")),
               (("<span class='lag'>%s</span>" % html.escape(pr["pace_note"]))
                if pr.get("pace_note") else
                ("n gate projected <b>%s</b>" % pr.get("eta_date"))
                if pr.get("eta_date") else "&mdash;"),
               badge(t)))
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out-json", default=OUT_JSON)
    ap.add_argument("--out-html", default=OUT_HTML)
    a = ap.parse_args()
    doc = build(today())
    if a.check:
        for t in doc["tests"]:
            print("%s %s: n=%d/%d eta=%s verdict=%s"
                  % (t["id"], t["family"], t["progress"]["n"],
                     t["progress"]["min_n"], t["progress"].get("eta_date"),
                     t["verdict"]))
        print("forward-progress OK: %d test(s)" % len(doc["tests"]))
        return
    tmp = a.out_json + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(doc, fh, indent=1)
    os.replace(tmp, a.out_json)
    page = render(doc)
    tmp = a.out_html + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(page)
    os.replace(tmp, a.out_html)
    print("wrote %s (%d bytes) and %s" % (a.out_html, len(page), a.out_json))


if __name__ == "__main__":
    main()
