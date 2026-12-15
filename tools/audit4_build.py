#!/usr/bin/env python3
"""audit4_build.py — build the audit4 data file and refresh the generated parts of the page.

Inputs (audit_dashboard/data/):
  audit3_ledger.json          audit3.v1 per-class ledger (schema, generated_at, classes[])
  audit_surface_truth.json    policy-clean truth per class (by_asset_class[])
  intrabar_truth_by_class.json  intrabar first-touch truth per class (by_class{})
  strategy_perf_by_class.json raw per-strategy tracking (by_class{})
  audit4_forward_slots.json   snapshot of OVERALL Section 2 / risk_product_forward_*.jsonl
  audit4_measurement_state.json  snapshot of OVERALL Section 4 R1-R6

Outputs:
  audit_dashboard/data/audit4_data.json   one row per class + forward slots + measurement state
  audit_dashboard/audit4.html             marker blocks refreshed in place:
      <!-- AUDIT4-BUILD:BANNER:START -->  DSR-on-excess rule banner
      <!-- AUDIT4-BUILD:S02:START -->     audit3.v1 per-class table (n, PF, population, dsr_excess, verdict, benchmark)
      <!-- AUDIT4-BUILD:SECTIONS:START -->  10 FORWARD SLOTS, 11 MEASUREMENT STATE, links
      plus the /audit3 columns of the existing section 02 table and their source dates.

No number in this file is hard-coded: every figure is read from the inputs above. The builder
refuses to write a page that would fail the deploy guards (missing markers, raw inf/NaN) or a
data file containing non-finite floats.

Usage: python tools/audit4_build.py [--check]   (--check: verify only, no writes)
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "audit_dashboard", "data")
PAGE = os.path.join(ROOT, "audit_dashboard", "audit4.html")
OUT_JSON = os.path.join(DATA, "audit4_data.json")

CANON = ["CRYPTO", "EQUITY", "FUTURES", "COMMODITY", "FOREX", "ETF", "BOND", "MEMECOIN",
         "PENNY_STOCK", "MUTUAL_FUND"]
ALIASES = {"MEME": "MEMECOIN", "MEMECOIN": "MEMECOIN"}
LINKS = {
    "tracker_overall": "https://docs.google.com/spreadsheets/d/1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY/edit",
    "tracker_per_class_plan": "https://docs.google.com/spreadsheets/d/1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY/edit",
    "action_plan_doc": "https://docs.google.com/document/d/1pWIQq6BClI-BFw1FNSfj_NkKNOvxJSguNUzr4wLJPXo/edit",
    "audit_page": "https://findtorontoevents.ca/audit/",
    "audit3_page": "https://findtorontoevents.ca/audit3/",
    "audit4_page": "https://findtorontoevents.ca/audit4/",
    "page_source": "https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/blob/main/audit_dashboard/audit4.html",
    "build_tool": "https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/blob/main/tools/audit4_build.py",
}
DSR_RULE_TEXT = ("DSR gates are computed on EXCESS returns versus the benchmark (SPY for ETF candidates; "
                 "the same-class equal-weight hold / cash for class ledgers), not on raw returns. "
                 "Raw-return DSR no longer gates (adopted 2026-12-15, task R4).")
REBUILD_TRIGGER_TEXT = ("Trigger for the real rebuild: A1+A2 land or audit3 makes all 10 classes non-empty.")


# ---------------------------------------------------------------- helpers
def read_json(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as fh:
        return json.load(fh)


def ts_short(s):
    """ISO timestamp -> 'YYYY-MM-DD HH:MMZ' (UTC) or '—'."""
    if not s:
        return "\u2014"
    m = re.match(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})", str(s))
    return "%s %sZ" % (m.group(1), m.group(2)) if m else str(s)


def finite_or_none(x):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return x


def sanitize(obj):
    if isinstance(obj, float):
        return finite_or_none(obj)
    if isinstance(obj, dict):
        return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize(v) for v in obj]
    return obj


def fmt(x, nd=3):
    if x is None:
        return "\u2014"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, (int,)) and nd == 0:
        return "{:,}".format(x)
    try:
        return ("{:,.%df}" % nd).format(float(x))
    except (TypeError, ValueError):
        return html.escape(str(x))


def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


# ---------------------------------------------------------------- data model
def build_data():
    L = read_json("audit3_ledger.json")
    T = read_json("audit_surface_truth.json")
    I = read_json("intrabar_truth_by_class.json")
    S = read_json("strategy_perf_by_class.json")
    F = read_json("audit4_forward_slots.json")
    M = read_json("audit4_measurement_state.json")

    led = {c["asset_class"]: c for c in L.get("classes", [])}
    truth = {}
    for r in T.get("by_asset_class", []):
        name = ALIASES.get(r["asset_class"], r["asset_class"])
        truth[name] = r
    intra = {ALIASES.get(k, k): v for k, v in I.get("by_class", {}).items()}
    strat = S.get("by_class", {})
    dsr_thr = (L.get("conventions") or {}).get("dsr_threshold")

    rows = []
    for cls in CANON:
        lr, tr, ir = led.get(cls), truth.get(cls), intra.get(cls)
        a3 = None
        if lr:
            a3 = {
                "n": lr.get("n"), "pf": lr.get("pf"), "pf_basis": lr.get("pf_basis"),
                "cost_bp": round(lr["pf_cost_pct"] * 100, 2) if lr.get("pf_cost_pct") is not None else None,
                "verdict": lr.get("verdict"),
                "dsr_excess": lr.get("dsr_local"), "dsr_excess_n_trials": lr.get("dsr_local_n_trials"),
                "dsr_raw": lr.get("dsr"), "dsr_raw_n_trials": lr.get("dsr_n_trials"),
                "alpha_pct": lr.get("alpha_pct"),
                "alpha_ci95_pct": lr.get("alpha_ci"),
                "hold_net_pct": lr.get("hold_net_pct"),
                "beta_dominant": lr.get("beta_dominant"),
                "alpha_gate": lr.get("alpha_gate"),
            }
        intr = None
        if ir:
            intr = {"n": ir.get("n"), "wr_pct": ir.get("wr_pct"), "pf": ir.get("pf"),
                    "verdict": ir.get("verdict")}
        pc = None
        if tr:
            pc = {"n": tr.get("policy_clean_n"), "pf": tr.get("policy_clean_pf"),
                  "wr_pct": tr.get("policy_clean_wr_pct"), "pf_basis": tr.get("pf_basis"),
                  "verdict": tr.get("display_verdict") or tr.get("verdict")}
            if pc["n"] is None:
                pc = None
        if a3:
            pop = "audit3"
        elif pc:
            pop = "policy_clean"
        elif intr:
            pop = "intrabar"
        else:
            pop = None
        head = {"audit3": a3, "policy_clean": pc, "intrabar": intr}.get(pop) or {}
        if pop == "audit3":
            verdict = a3["verdict"]
            bench = {
                "name": "same-class equal-weight hold (net, per-trade %)",
                "hold_net_pct": a3["hold_net_pct"], "alpha_pct": a3["alpha_pct"],
                "alpha_ci95_pct": a3["alpha_ci95_pct"], "beta_dominant": a3["beta_dominant"],
                "note": "alpha = mean excess vs hold in % per trade; 95% CI from audit3 ledger",
            }
        else:
            verdict = ((pc or {}).get("verdict") or (intr or {}).get("verdict")
                       or (tr.get("display_verdict") or tr.get("verdict") if tr else None))
            bench = {"name": "none in audit3 ledger", "hold_net_pct": None, "alpha_pct": None,
                     "alpha_ci95_pct": None, "beta_dominant": None,
                     "note": "class absent from audit3.v1 ledger" if not lr else ""}
        rows.append({
            "class": cls,
            "n": head.get("n"), "pf": head.get("pf"), "pf_population": pop,
            "dsr_excess": (a3 or {}).get("dsr_excess"),
            "verdict": verdict, "benchmark": bench,
            "populations": {"audit3": a3, "intrabar": intr, "policy_clean": pc},
            "strategy_cells_raw": len(strat.get(cls, []) or []),
        })

    data = {
        "schema": "audit4.data.v1",
        "generated_at_utc": None,  # filled at write time
        "inputs": {
            "audit3_ledger": {"schema": L.get("schema"), "generated_at": L.get("generated_at"),
                              "n_classes": len(led)},
            "audit_surface_truth": {"generated_at": T.get("generated_at")},
            "intrabar_truth_by_class": {"generated_at": I.get("generated_at")},
            "strategy_perf_by_class": {"generated_at": S.get("generated_at"),
                                       "n_classes": S.get("n_classes")},
            "audit4_forward_slots": {"as_of": F.get("as_of")},
            "audit4_measurement_state": {"as_of": M.get("as_of")},
        },
        "dsr_rule": {"text": DSR_RULE_TEXT, "threshold": dsr_thr, "adopted": "2026-12-15", "task": "R4"},
        "classes": rows,
        "forward_slots": F,
        "measurement_state": M,
        "links": LINKS,
        "rebuild_trigger": {
            "text": REBUILD_TRIGGER_TEXT,
            "audit3_classes_non_empty": len(led),
            "audit3_all_10_non_empty": len(led) >= 10,
        },
    }
    return sanitize(data), L, T, I, F, M


# ---------------------------------------------------------------- html renderers
def render_banner(data):
    thr = data["dsr_rule"]["threshold"]
    thr_txt = fmt(thr, 2) if thr is not None else "\u2014"
    return (
        '<div class="callout" data-build="audit4-banner"><p><b>Rule &mdash; DSR on excess returns.</b> '
        + esc(DSR_RULE_TEXT) + " audit3 class DSR bar = <b>" + esc(thr_txt) + "</b>. "
        "Every reading below is labelled with its population (intrabar / audit3 / policy-clean), "
        "its cost, and its 95% CI.</p></div>\n"
    )


def render_s02(data, L, T, I):
    rows = data["classes"]
    out = ['<p class="est"><b>estimand</b> per-class headline population (audit3 net where the ledger '
           'carries the class, else policy-clean, else intrabar) &middot; <b>dsr_excess</b> '
           'audit3 ledger <code>dsr_local</code> (excess-return DSR, N=class trials) &middot; '
           '<b>benchmark</b> same-class equal-weight hold, alpha with 95% CI &middot; '
           '<b>audit3 snapshot</b> ' + esc(ts_short(L.get("generated_at"))) + '</p>',
           '<div class="scrollx">', '<table class="wide" data-build="audit3-v1">',
           '  <thead><tr><th>class</th><th>headline population</th><th>n</th><th>PF</th>'
           '<th>dsr_excess (audit3 dsr_local)</th><th>verdict</th><th>benchmark: alpha vs hold (95% CI)</th></tr></thead>',
           '  <tbody>']
    for r in rows:
        a3 = r["populations"]["audit3"]
        if a3:
            dsr = fmt(r["dsr_excess"], 3)
            if r["dsr_excess"] is not None:
                dsr += " (N=%s)" % fmt(a3.get("dsr_excess_n_trials"), 0).replace(",", "")
            ci = a3.get("alpha_ci95_pct") or [None, None]
            bench = "hold net %s%%/trade; alpha %s%% [%s, %s]" % (
                fmt(a3.get("hold_net_pct"), 4), fmt(a3.get("alpha_pct"), 4),
                fmt(ci[0], 4) if ci[0] is not None else "n/a",
                fmt(ci[1], 4) if ci[1] is not None else "n/a")
        else:
            dsr = "\u2014"
            bench = "none in audit3 ledger"
        cls_cell = "<b>%s</b>" % esc(r["class"])
        if r["class"] == "MEMECOIN":
            cls_cell += ' <span class="mq">(alias MEME)</span>'
        n = r["n"]
        out.append("<tr><td>%s</td><td>%s</td><td class='num'>%s</td><td class='num'>%s</td>"
                   "<td class='num'>%s</td><td>%s</td><td>%s</td></tr>" % (
                       cls_cell, esc(r["pf_population"] or "\u2014"),
                       fmt(n, 0) if n is not None else "\u2014", fmt(r["pf"], 3),
                       dsr, esc(r["verdict"] or "\u2014"), esc(bench)))
    out += ["  </tbody>", "</table>", "</div>"]
    return "\n".join(out) + "\n"


def render_sections(data):
    F, M = data["forward_slots"], data["measurement_state"]
    out = ['<h2 data-build="s10"><span class="n">10 &mdash; FORWARD SLOTS</span>Registered paper slots, weekly and monthly</h2>',
           '<p class="lede">Two pre-registered forward slots are collecting marks. The gate, the mark '
           'count and the next mark date come from the OVERALL tracker Section 2 and the slot ledgers '
           '(<code>risk_product_forward_etf_xsmom.jsonl</code>); as of '
           + esc(F.get("as_of")) + '.</p>',
           '<p class="est"><b>estimand</b> forward paper marks only &middot; <b>benchmark</b> equal-weight '
           'hold (slot 4) / cash (slot 5) &middot; <b>n</b> marks elapsed &middot; <b>95% CI</b> reported at '
           'the kill review, not yet computable at n=1</p>',
           '<div class="scrollx">', '<table class="wide" data-build="forward-slots">',
           '  <thead><tr><th>slot</th><th>name</th><th>cadence</th><th>n marks</th><th>last mark</th>'
           '<th>next mark</th><th>status</th><th>gate (frozen)</th></tr></thead>', '  <tbody>']
    for s in F.get("slots", []):
        out.append("<tr><td class='num'>%s</td><td><b>%s</b><br><span class='smallnote'>%s</span></td>"
                   "<td>%s</td><td class='num'>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                       esc(s.get("slot")), esc(s.get("name")), esc(s.get("holdings")),
                       esc(s.get("cadence")), esc(s.get("n_marks")),
                       esc(s.get("last_mark") or "\u2014"), esc(s.get("next_mark")),
                       esc(s.get("status")), esc(s.get("gate"))))
    out += ["  </tbody>", "</table>", "</div>",
            '<h2 data-build="s11"><span class="n">11 &mdash; MEASUREMENT STATE</span>What still has to be fixed before a rebuild</h2>',
            '<p class="lede">The measurement tasks the fleet adopted on 2026-12-15 (OVERALL tracker '
            'Section 4, R1&ndash;R6). Until these land, the audit4 page stays a fixed record.</p>',
            '<p class="est"><b>estimand</b> none &mdash; task state, not a measurement &middot; <b>95% CI</b> '
            'not applicable &middot; <b>source</b> ' + esc(M.get("source")) + '</p>',
            '<div class="scrollx">', '<table class="wide" data-build="measurement-state">',
            '  <thead><tr><th>id</th><th>priority</th><th>task / decision</th><th>owner</th><th>status</th>'
            '<th>due</th></tr></thead>', '  <tbody>']
    for r in M.get("rows", []):
        out.append("<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            esc(r.get("id")), esc(r.get("priority")), esc(r.get("task")), esc(r.get("owner")),
            esc(r.get("status")), esc(r.get("due"))))
    trig = data["rebuild_trigger"]
    out += ["  </tbody>", "</table>", "</div>",
            '<p class="smallnote" data-build="rebuild-trigger"><b>%s</b> audit3 classes currently non-empty: '
            '<b>%s of 10</b> (all 10 non-empty: %s).</p>' % (
                esc(trig["text"]), esc(trig["audit3_classes_non_empty"]),
                esc("yes" if trig["audit3_all_10_non_empty"] else "no"))]
    Lk = data["links"]
    out.append(
        '<p class="smallnote" data-build="links"><b>Trackers and plan:</b> '
        '<a href="%s">Trading Edge Tracker (OVERALL)</a> &middot; '
        '<a href="%s">Per-Asset-Class Plan Tracker</a> &middot; '
        '<a href="%s">Marginal-Profit Plan (action-plan doc)</a> &middot; '
        '<a href="%s">/audit/</a> &middot; <a href="%s">/audit3/</a> &middot; '
        '<a href="%s">audit4 page source</a> &middot; <a href="%s">build tool audit4_build.py</a></p>' % (
            Lk["tracker_overall"], Lk["tracker_per_class_plan"], Lk["action_plan_doc"],
            Lk["audit_page"], Lk["audit3_page"], Lk["page_source"], Lk["build_tool"]))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- html surgery
def replace_block(page, key, content, anchor_after=None, anchor_before=None):
    start, end = "<!-- AUDIT4-BUILD:%s:START -->" % key, "<!-- AUDIT4-BUILD:%s:END -->" % key
    block = start + "\n" + content + end
    i, j = page.find(start), page.find(end)
    if i != -1 and j != -1 and j > i:
        return page[:i] + block + page[j + len(end):]
    if anchor_after is not None:
        k = page.find(anchor_after)
        if k == -1:
            raise SystemExit("anchor not found for %s: %r" % (key, anchor_after[:60]))
        k += len(anchor_after)
        return page[:k] + "\n" + block + page[k:]
    if anchor_before is not None:
        k = page.find(anchor_before)
        if k == -1:
            raise SystemExit("anchor not found for %s: %r" % (key, anchor_before[:60]))
        return page[:k] + block + "\n" + page[k:]
    raise SystemExit("no markers and no anchor for %s" % key)


def update_s02_ledger_columns(page, led):
    """Refresh the /audit3 n, PF, cost, verdict cells of the existing section 02 table."""
    h2 = page.find('02 &mdash; ALL 10 CLASSES')
    nxt = page.find('<h2', h2 + 10)
    if h2 == -1 or nxt == -1:
        raise SystemExit("section 02 table not found")
    sec = page[h2:nxt]
    thead = re.search(r"<thead>(.*?)</thead>", sec, re.S)
    ths = [re.sub(r"<[^>]+>", "", t).strip() for t in re.findall(r"<th>(.*?)</th>", thead.group(1), re.S)]
    try:
        idx = [ths.index("/audit3 n"), ths.index("/audit3 PF"), ths.index("/audit3 cost"),
               ths.index("/audit3 verdict")]
    except ValueError:
        raise SystemExit("section 02 ledger columns not found: %r" % (ths,))
    changed = 0

    def fix_row(m):
        nonlocal changed
        row = m.group(0)
        cm = re.search(r"<td><b>([A-Z_]+)</b>", row)
        if not cm:
            return row
        cls = cm.group(1)
        cells = re.findall(r"<td[^>]*>.*?</td>", row, re.S)
        if len(cells) <= max(idx):
            return row
        lr = led.get(cls)
        if lr:
            vals = [fmt(lr.get("n"), 0),
                    fmt(lr.get("pf"), 3),
                    (fmt(lr["pf_cost_pct"] * 100, 1) + "bp") if lr.get("pf_cost_pct") is not None else "\u2014",
                    esc(lr.get("verdict") or "\u2014")]
            changed += 1
        else:
            vals = ["\u2014"] * 4
        for k, v in zip(idx, vals):
            cells[k] = "<td class='num'>%s</td>" % v if k != idx[3] else "<td>%s</td>" % v
        return "<tr>" + "".join(cells) + "</tr>"

    tbody = re.search(r"<tbody>.*?</tbody>", sec, re.S)
    new_tbody = re.sub(r"<tr>.*?</tr>", fix_row, tbody.group(0), flags=re.S)
    return page[:h2] + sec.replace(tbody.group(0), new_tbody) + page[nxt:], changed


def update_snapshot_dates(page, L, I, T):
    hhmm = ts_short(L.get("generated_at"))
    hhmm = hhmm.split(" ")[-1] if " " in hhmm else hhmm  # 'HH:MMZ'
    page = re.sub(r"(/audit3 )(?:\d{4}-\d{2}-\d{2} )?\d{2}:\d{2}Z", r"\g<1>" + hhmm, page, count=1)
    page = re.sub(r"(<code>intrabar_truth_by_class\.json</code> \()[^)]+(\))",
                  r"\g<1>" + ts_short(I.get("generated_at")) + r"\g<2>", page, count=1)
    page = re.sub(r"(<code>audit3_ledger\.json</code>\s*\n?\(?)[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}Z",
                  r"\g<1>" + ts_short(L.get("generated_at")), page, count=1)
    return page


def qa_page(page):
    errs = []
    for marker in ("The Challenger Ledger", "0 proven", "<table"):
        if marker not in page:
            errs.append("deploy guard marker missing: %r" % marker)
    if re.search(r">inf<|NaN", page):
        errs.append("page contains raw inf/NaN rendering")
    for key in ("BANNER", "S02", "SECTIONS"):
        a, b = page.find("<!-- AUDIT4-BUILD:%s:START -->" % key), page.find("<!-- AUDIT4-BUILD:%s:END -->" % key)
        if a == -1 or b == -1 or b < a:
            errs.append("build marker missing: %s" % key)
    if page.count("<script") != page.count("</script>"):
        errs.append("unbalanced <script> tags")
    return errs


def qa_json(data):
    errs = []
    if len(data["classes"]) != 10:
        errs.append("expected 10 class rows, got %d" % len(data["classes"]))
    for r in data["classes"]:
        for k in ("n", "pf", "pf_population", "dsr_excess", "verdict", "benchmark"):
            if k not in r:
                errs.append("%s missing field %s" % (r.get("class"), k))
    def walk(o, path="root"):
        if isinstance(o, float):
            if math.isnan(o) or math.isinf(o):
                errs.append("non-finite float at %s" % path)
        elif isinstance(o, dict):
            for k, v in o.items():
                walk(v, path + "." + str(k))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, path + "[%d]" % i)
    walk(data)
    return errs


# ---------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify only, do not write")
    a = ap.parse_args(argv)

    data, L, T, I, F, M = build_data()
    import datetime
    data["generated_at_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    led = {c["asset_class"]: c for c in L.get("classes", [])}

    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    page = replace_block(page, "BANNER", render_banner(data),
                         anchor_after='<div class="stamp">0 proven &middot; 0 money-ready &middot; 0 of 10 tested classes have a surviving challenger &middot; 0 never challenged</div>')
    page = replace_block(page, "S02", render_s02(data, L, T, I),
                         anchor_before='<p class="smallnote">Sources: <code>intrabar_truth_by_class.json</code>')
    page = replace_block(page, "SECTIONS", render_sections(data), anchor_before="<footer>")
    page, n_changed = update_s02_ledger_columns(page, led)
    page = update_snapshot_dates(page, L, I, T)

    errs = qa_json(data) + qa_page(page)
    if errs:
        for e in errs:
            print("QA FAIL:", e, file=sys.stderr)
        return 2
    print("classes: %d | audit3 ledger: %s %s (%d classes) | section 02 ledger cells refreshed: %d" % (
        len(data["classes"]), L.get("schema"), ts_short(L.get("generated_at")), len(led), n_changed))
    print("rebuild trigger: audit3 classes non-empty %d/10" % data["rebuild_trigger"]["audit3_classes_non_empty"])
    if a.check:
        print("check only: no files written")
        return 0
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=1, sort_keys=True, allow_nan=False)
        fh.write("\n")
    with open(PAGE, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(page)
    print("wrote", os.path.relpath(OUT_JSON, ROOT), "and", os.path.relpath(PAGE, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
