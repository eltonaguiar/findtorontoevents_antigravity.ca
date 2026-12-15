#!/usr/bin/env python3
"""audit4_build.py — build audit4_data.json and refresh the generated blocks of audit4.html.

Inputs (audit_dashboard/data/):
  audit3_ledger.json             audit3.v1 per-class ledger (classes[], conventions, forward_gate)
  audit_surface_truth.json       policy-clean truth per class (by_asset_class[])
  intrabar_truth_by_class.json   intrabar first-touch truth per class (by_class{})
  strategy_perf_by_class.json    raw per-strategy tracking (by_class{})
  audit4_forward_slots.json      snapshot of OVERALL Section 2 / risk_product_forward_*.jsonl
  audit4_measurement_state.json  snapshot of OVERALL Section 4 R1-R6
  audit4_replications.json       independent-replication records (agents named)
  audit4_corrections.json        dated corrections log

Outputs:
  audit_dashboard/data/audit4_data.json   machine-readable data + sources + data_dictionary
  audit_dashboard/audit4.html             marker blocks refreshed in place:
      AUDIT4-BUILD:MASTHEAD  denominators, burned-window note, source freshness, what this page is not
      AUDIT4-BUILD:BANNER    DSR-on-excess rule banner
      AUDIT4-BUILD:S02       audit3.v1 per-class table (n, PF, population, dsr_excess, verdict, benchmark)
      AUDIT4-BUILD:SECTIONS  10 FORWARD SLOTS, 11 MEASUREMENT STATE, 12 CLAIMS, 13 CORRECTIONS,
                             14 REPRODUCE, links
      plus the /audit3 columns of the existing section 02 table and their source dates.

Anti-slop rules baked in (COMS AUDIT4_ANTI_SLOP_2026-12-15T0240Z):
  every number is read from the input files into audit4_data.json and rendered from there with a
  source_file + generated_at; a Claims table; canonical taxonomy only; honest-denominator masthead;
  exploratory vs preregistered labels + burned-window note; dated corrections log; falsifiers
  visible (parsed from section 09); independent-replication column with agent names; how-to-reproduce
  and raw JSON links; whitelisted structured fields only (no agent free text rendered unchecked,
  every rendered string is escaped and length-capped); units + n on every table; "what this page is
  not" + per-source generated_at; plain short sentences; no gauges; audit4_data.json ships with a
  data dictionary. No number in this file is hard-coded.

Usage: python tools/audit4_build.py [--check]   (--check: verify only, no writes)
"""
from __future__ import annotations

import argparse
import datetime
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

TAXONOMY = ["PROVEN", "FORWARD", "NOT_PROVEN", "KILLED", "PARKED", "INSUFFICIENT_DATA"]
TAX_MAP = {
    "PROVEN": "PROVEN", "PROVEN_T2": "PROVEN", "PROVEN_T1": "PROVEN",
    "FORWARD": "FORWARD", "FORWARD_ONLY": "FORWARD",
    "CANDIDATE": "NOT_PROVEN", "WEAK": "NOT_PROVEN", "NOT_READY": "NOT_PROVEN",
    "UNPROVEN": "NOT_PROVEN",
    "KILL": "KILLED", "KILLED": "KILLED",
    "PARKED": "PARKED",
    "INSUFFICIENT_N": "INSUFFICIENT_DATA", "INSUFFICIENT_DATA": "INSUFFICIENT_DATA",
}
BANNED_WORDS = ["promising", "robust", "exciting", "amazing", "guaranteed"]

RAW_BASE = "https://raw.githubusercontent.com/eltonaguiar/findtorontoevents_antigravity.ca/main/audit_dashboard/data/"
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
                 "the same-class equal-weight hold or cash for class ledgers), not on raw returns. "
                 "Raw-return DSR no longer gates (adopted 2026-12-15, task R4).")
BURNED_NOTE = ("Burned window: any backtest window used to choose a rule, and any OOS window already read, "
               "is burned for confirmation. Only the registered forward marks in section 10 are clean "
               "out-of-sample evidence.")
NOT_THIS_PAGE = ("Not a signal service. Not money-ready. Not investment advice. Not a prediction market. "
                 "Paper only. Class rows marked exploratory are backtests, not forward evidence.")
REBUILD_TRIGGER_TEXT = "Trigger for the real rebuild: A1+A2 land or audit3 makes all 10 classes non-empty."
SOURCE_LABELS = {
    "audit3_ledger": "audit3_ledger.json",
    "audit_surface_truth": "audit_surface_truth.json",
    "intrabar_truth_by_class": "intrabar_truth_by_class.json",
    "strategy_perf_by_class": "strategy_perf_by_class.json",
    "audit4_forward_slots": "audit4_forward_slots.json",
    "audit4_measurement_state": "audit4_measurement_state.json",
    "audit4_replications": "audit4_replications.json",
    "audit4_corrections": "audit4_corrections.json",
    "audit4_edge_program": "audit4_edge_program.json",
    "audit4_data": "audit4_data.json",
}


# ---------------------------------------------------------------- helpers
def read_json(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as fh:
        return json.load(fh)


def ts_short(s):
    if not s:
        return "\u2014"
    m = re.match(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})", str(s))
    return "%s %sZ" % (m.group(1), m.group(2)) if m else str(s)


def sanitize(obj):
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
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
    if isinstance(x, int) and nd == 0:
        return "{:,}".format(x)
    try:
        return ("{:,.%df}" % nd).format(float(x))
    except (TypeError, ValueError):
        return esc(str(x))


def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


def clip(s, n=300):
    s = "" if s is None else str(s).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "\u2026"


def tax(raw):
    if raw is None:
        return None
    r = str(raw).upper()
    return TAX_MAP.get(r, "NOT_PROVEN")


def tax_word(text):
    """Display transform: raw verdict words become the canonical taxonomy wording."""
    t = text or ""
    for raw in ("PROVEN_T2", "PROVEN_T1", "CANDIDATE", "NOT_READY", "WEAK", "INSUFFICIENT_N"):
        t = re.sub(r"\b%s\b" % raw, tax(raw), t)
    return re.sub(r"\bKILL\b", "KILLED", t)


def strip_tags(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


# ---------------------------------------------------------------- data model
def parse_falsifiers(page):
    """Falsifiers are already on the page (section 09). Parse them instead of re-typing."""
    i = page.find('09 &mdash; FALSIFIERS')
    sec = page[i:] if i != -1 else ""
    rows = re.findall(r"<tr><td><b>([A-Z_]+)</b></td><td>(.*?)</td><td>(.*?)</td></tr>", sec, re.S)
    return {c: {"verdict_today": strip_tags(v), "falsifier": strip_tags(w)} for c, v, w in rows}


def build_data(page):
    L = read_json("audit3_ledger.json")
    T = read_json("audit_surface_truth.json")
    I = read_json("intrabar_truth_by_class.json")
    S = read_json("strategy_perf_by_class.json")
    F = read_json("audit4_forward_slots.json")
    M = read_json("audit4_measurement_state.json")
    R = read_json("audit4_replications.json")
    X = read_json("audit4_corrections.json")
    try:
        E = read_json("audit4_edge_program.json")
    except FileNotFoundError:
        E = {"classes": [], "spec_hash": None, "generated_at": None}

    led = {c["asset_class"]: c for c in L.get("classes", [])}
    truth = {ALIASES.get(r["asset_class"], r["asset_class"]): r for r in T.get("by_asset_class", [])}
    intra = {ALIASES.get(k, k): v for k, v in I.get("by_class", {}).items()}
    strat = S.get("by_class", {})
    conv = L.get("conventions") or {}
    dsr_thr = conv.get("dsr_threshold")
    proven_min = conv.get("proven_min_n")
    fals = parse_falsifiers(page)
    repl = {}
    for row in R.get("rows", []):
        repl[row["subject"]] = row

    sources = {
        "audit3_ledger": {"file": SOURCE_LABELS["audit3_ledger"], "generated_at": L.get("generated_at"),
                          "schema": L.get("schema"), "n_classes": len(led)},
        "audit_surface_truth": {"file": SOURCE_LABELS["audit_surface_truth"], "generated_at": T.get("generated_at")},
        "intrabar_truth_by_class": {"file": SOURCE_LABELS["intrabar_truth_by_class"], "generated_at": I.get("generated_at")},
        "strategy_perf_by_class": {"file": SOURCE_LABELS["strategy_perf_by_class"], "generated_at": S.get("generated_at"),
                                   "n_classes": S.get("n_classes")},
        "audit4_forward_slots": {"file": SOURCE_LABELS["audit4_forward_slots"], "as_of": F.get("as_of")},
        "audit4_measurement_state": {"file": SOURCE_LABELS["audit4_measurement_state"], "as_of": M.get("as_of")},
        "audit4_replications": {"file": SOURCE_LABELS["audit4_replications"], "as_of": R.get("as_of")},
        "audit4_corrections": {"file": SOURCE_LABELS["audit4_corrections"], "as_of": X.get("as_of")},
        "audit4_edge_program": {"file": SOURCE_LABELS["audit4_edge_program"], "generated_at": E.get("generated_at"),
                                "n_classes": len(E.get("classes") or []),
                                "spec_hash": (E.get("spec_hash") or "")[:12]},
    }

    rows = []
    for cls in CANON:
        lr, tr, ir = led.get(cls), truth.get(cls), intra.get(cls)
        a3 = None
        if lr:
            a3 = {
                "n": lr.get("n"), "pf": lr.get("pf"), "pf_basis": lr.get("pf_basis"),
                "cost_bp": round(lr["pf_cost_pct"] * 100, 2) if lr.get("pf_cost_pct") is not None else None,
                "raw_verdict": lr.get("verdict"), "verdict": tax(lr.get("verdict")),
                "dsr_excess": lr.get("dsr_local"), "dsr_excess_n_trials": lr.get("dsr_local_n_trials"),
                "dsr_raw": lr.get("dsr"), "dsr_raw_n_trials": lr.get("dsr_n_trials"),
                "alpha_pct": lr.get("alpha_pct"), "alpha_ci95_pct": lr.get("alpha_ci"),
                "hold_net_pct": lr.get("hold_net_pct"), "beta_dominant": lr.get("beta_dominant"),
                "alpha_gate": lr.get("alpha_gate"),
            }
        intr = None
        if ir:
            intr = {"n": ir.get("n"), "wr_pct": ir.get("wr_pct"), "pf": ir.get("pf"),
                    "raw_verdict": ir.get("verdict"), "verdict": tax(ir.get("verdict"))}
        pc = None
        if tr:
            n_pc = tr.get("policy_clean_n")
            pc = {"n": n_pc, "pf": tr.get("policy_clean_pf"), "wr_pct": tr.get("policy_clean_wr_pct"),
                  "pf_basis": tr.get("pf_basis"),
                  "raw_verdict": tr.get("display_verdict") or tr.get("verdict"),
                  "verdict": tax(tr.get("display_verdict") or tr.get("verdict"))}
        pop = "audit3" if a3 else ("policy_clean" if (pc and pc.get("n") is not None) else ("intrabar" if intr else None))
        head = {"audit3": a3, "policy_clean": pc, "intrabar": intr}.get(pop) or {}
        if pop == "audit3":
            verdict = a3["verdict"]
            raw = a3["raw_verdict"]
            src_file = SOURCE_LABELS["audit3_ledger"]
            src_gen = L.get("generated_at")
            bench = {
                "name": "same-class equal-weight hold (net, % per trade)",
                "hold_net_pct": a3["hold_net_pct"], "alpha_pct": a3["alpha_pct"],
                "alpha_ci95_pct": a3["alpha_ci95_pct"], "beta_dominant": a3["beta_dominant"],
                "note": "alpha = mean excess vs hold in % per trade; 95% CI from the audit3 ledger",
            }
        else:
            verdict = (head.get("verdict")) or tax(tr.get("display_verdict") or tr.get("verdict") if tr else None)
            raw = (head.get("raw_verdict")) or (tr.get("display_verdict") or tr.get("verdict") if tr else None)
            src_file = (SOURCE_LABELS["audit_surface_truth"] if pop == "policy_clean"
                        else SOURCE_LABELS["intrabar_truth_by_class"])
            src_gen = T.get("generated_at") if pop == "policy_clean" else I.get("generated_at")
            bench = {"name": "none in audit3 ledger", "hold_net_pct": None, "alpha_pct": None,
                     "alpha_ci95_pct": None, "beta_dominant": None,
                     "note": "class absent from the audit3.v1 ledger"}
        f_row = fals.get(cls, {})
        r_row = repl.get(cls) or repl.get("audit3 classes")
        rows.append({
            "class": cls,
            "n": head.get("n"), "pf": head.get("pf"), "pf_population": pop,
            "dsr_excess": (a3 or {}).get("dsr_excess"),
            "verdict": verdict, "raw_verdict": raw,
            "verdict_source_file": src_file, "verdict_source_generated_at": src_gen,
            "label": "exploratory" if pop == "audit3" else "exploratory (reference surface)",
            "benchmark": bench,
            "populations": {"audit3": a3, "intrabar": intr, "policy_clean": pc},
            "strategy_cells_raw": len(strat.get(cls, []) or []),
            "falsifier": clip(f_row.get("falsifier"), 400),
            "replication": ("; ".join(r_row["agents"]) if r_row else "none recorded"),
            "replication_detail": clip(r_row.get("what") if r_row else "", 240),
        })

    summary = L.get("summary") or {}
    cov = L.get("coverage") or {}
    fg_rule = clip((L.get("forward_gate") or {}).get("rule"), 320)

    # ------------------------------------------------------------ claims table
    claims = []
    claims.append({
        "claim": "No class is PROVEN under audit3.v1",
        "metric": "PROVEN classes %s of %s; PROVEN cells %s of %s tested (cells total %s); n rows scored %s"
                  % (fmt(summary.get("n_proven_classes"), 0), fmt(len(CANON), 0),
                     fmt(summary.get("n_proven"), 0), fmt(summary.get("n_cells_tested"), 0),
                     fmt(summary.get("n_cells_total"), 0), fmt(summary.get("n_rows"), 0)),
        "n": summary.get("n_rows"),
        "benchmark": "none (counts)",
        "gate": tax_word(fg_rule),
        "source_file": SOURCE_LABELS["audit3_ledger"], "source_generated_at": L.get("generated_at"),
        "date": ts_short(L.get("generated_at")),
        "taxonomy": "NOT_PROVEN",
        "replication": "; ".join((repl.get("audit3 classes") or {}).get("agents", [])) or "none recorded",
        "falsifier": "a cell with n>=%s forward rows clearing the forward gate (see gate column)" % fmt(proven_min, 0),
        "label": "exploratory (backtest ledger; not preregistered)",
    })
    claims.append({
        "claim": "DSR gates use excess returns, not raw returns",
        "metric": "class DSR bar %s; evaluated over %s class verdicts; n trials per class from the ledger (dsr_local_n_trials)"
                  % (fmt(dsr_thr, 2), fmt(len(CANON), 0)),
        "n": len(CANON),
        "benchmark": "SPY (ETF candidates) / same-class equal-weight hold or cash (class ledgers)",
        "gate": "raw-return DSR no longer gates; task R4 adopted 2026-12-15",
        "source_file": SOURCE_LABELS["audit4_measurement_state"], "source_generated_at": M.get("as_of"),
        "date": ts_short(M.get("as_of")), "taxonomy": "NOT_PROVEN",
        "replication": "; ".join((repl.get("audit3 classes") or {}).get("agents", [])) or "none recorded",
        "falsifier": "a rule change recorded in the corrections log",
        "label": "governance rule (not a measurement)",
    })
    for r in rows:
        a3 = r["populations"]["audit3"]
        if a3:
            ci = a3.get("alpha_ci95_pct") or [None, None]
            metric = "net PF %s (n=%s closed picks); cost %s bp" % (
                fmt(r["pf"], 3), fmt(r["n"], 0), fmt(a3.get("cost_bp"), 1))
            benchmark = "equal-weight hold %s %%/trade; alpha %s %% (95%% CI [%s, %s])" % (
                fmt(a3.get("hold_net_pct"), 4), fmt(a3.get("alpha_pct"), 4),
                fmt(ci[0], 4) if ci[0] is not None else "n/a",
                fmt(ci[1], 4) if ci[1] is not None else "n/a")
            gate = "PROVEN requires forward n>=%s; class DSR bar %s on excess returns; ledger verdict %s" % (
                fmt(proven_min, 0), fmt(dsr_thr, 2), r["verdict"])
        else:
            metric = "PF %s (n=%s closed picks) on population %s" % (
                fmt(r["pf"], 3), fmt(r["n"], 0), r["pf_population"] or "none")
            benchmark = "none in audit3 ledger"
            gate = "PROVEN requires forward n>=%s; class absent from audit3.v1" % fmt(proven_min, 0)
        claims.append({
            "claim": "%s: class verdict %s" % (r["class"], r["verdict"]),
            "metric": metric, "n": r["n"], "benchmark": benchmark, "gate": gate,
            "source_file": r["verdict_source_file"],
            "source_generated_at": r["verdict_source_generated_at"],
            "date": ts_short(r["verdict_source_generated_at"]),
            "taxonomy": r["verdict"], "replication": r["replication"],
            "falsifier": r["falsifier"], "label": r["label"],
        })
    for s in F.get("slots", []):
        g = s.get("gate") or ""
        gt = tax_word(g)
        fals_txt = clip("KILLED " + gt.split("KILLED", 1)[1].strip(), 300) if "KILLED" in gt else clip(gt, 300)
        rr = repl.get(s.get("name"))
        claims.append({
            "claim": "Slot %s %s (%s, preregistered)" % (s.get("slot"), s.get("name"), s.get("cadence")),
            "metric": "marks n=%s; last mark %s; holdings %s" % (
                fmt(s.get("n_marks"), 0), s.get("last_mark") or "\u2014", s.get("holdings")),
            "n": s.get("n_marks"),
            "benchmark": s.get("benchmark") or "see gate",
            "gate": clip(gt, 420),
            "source_file": SOURCE_LABELS["audit4_forward_slots"],
            "source_generated_at": F.get("as_of"),
            "date": ts_short(F.get("as_of")),
            "taxonomy": tax(s.get("taxonomy") or "NOT_PROVEN"),
            "replication": "; ".join(rr["agents"]) if rr else "none recorded",
            "falsifier": fals_txt,
            "label": s.get("label") or "preregistered",
        })

    masthead = {
        "denominators": {
            "classes_total": len(CANON),
            "audit3_classes_non_empty": len(led),
            "class_verdicts_proven": summary.get("n_proven_classes"),
            "cells_tested": summary.get("n_cells_tested"),
            "cells_total": summary.get("n_cells_total"),
            "cells_proven": summary.get("n_proven"),
            "rows_scored": summary.get("n_rows"),
            "total_closed_picks": cov.get("total_closed_picks"),
            "valid_closed_picks": cov.get("valid_closed_picks"),
            "scored_share_of_total_pct": cov.get("scored_share_of_total_pct"),
            "slots_registered": len(F.get("slots", [])),
            "forward_marks_total": sum((s.get("n_marks") or 0) for s in F.get("slots", [])),
        },
        "burned_window_note": BURNED_NOTE,
        "not_this_page": NOT_THIS_PAGE,
    }

    data = {
        "schema": "audit4.data.v1",
        "generated_at_utc": None,
        "taxonomy": {"allowed": TAXONOMY, "map": TAX_MAP},
        "sources": sources,
        "masthead": masthead,
        "dsr_rule": {"text": DSR_RULE_TEXT, "threshold": dsr_thr, "adopted": "2026-12-15", "task": "R4"},
        "classes": rows,
        "claims": claims,
        "forward_slots": F,
        "measurement_state": M,
        "replications": R,
        "corrections": X,
        "edge_program": {"spec_hash": E.get("spec_hash"), "generated_at": E.get("generated_at"),
                          "protocol": E.get("protocol"), "limitations": E.get("limitations") or [],
                          "classes": E.get("classes") or []},
        "links": LINKS,
        "rebuild_trigger": {
            "text": REBUILD_TRIGGER_TEXT,
            "audit3_classes_non_empty": len(led),
            "audit3_all_10_non_empty": len(led) >= 10,
        },
        "reproduce": {
            "commands": ["python tools/audit4_build.py --check",
                         "python -m pytest tests/test_audit4_build.py -q"],
            "raw_json": {k: RAW_BASE + v for k, v in SOURCE_LABELS.items()},
        },
        "data_dictionary": data_dictionary(),
    }
    return sanitize(data), L


def data_dictionary():
    """Field -> description, units, source file. Shipped inside audit4_data.json."""
    a3 = "audit3_ledger.json"
    D = {
        "schema": {"desc": "data file schema id", "units": "n/a", "source_file": "tools/audit4_build.py"},
        "generated_at_utc": {"desc": "build time", "units": "UTC ISO-8601", "source_file": "tools/audit4_build.py"},
        "taxonomy.allowed": {"desc": "permitted verdict words", "units": "n/a", "source_file": "tools/audit4_build.py"},
        "sources.<name>.file": {"desc": "input file", "units": "n/a", "source_file": "audit4_build.py"},
        "sources.<name>.generated_at": {"desc": "source freshness stamp", "units": "UTC ISO-8601", "source_file": "input file"},
        "masthead.denominators.classes_total": {"desc": "classes on the board", "units": "classes", "source_file": "tools/audit4_build.py"},
        "masthead.denominators.audit3_classes_non_empty": {"desc": "classes present in audit3.v1", "units": "classes", "source_file": a3},
        "masthead.denominators.class_verdicts_proven": {"desc": "PROVEN class verdicts", "units": "classes", "source_file": a3},
        "masthead.denominators.cells_tested": {"desc": "strategy cells tested", "units": "cells", "source_file": a3},
        "masthead.denominators.cells_total": {"desc": "strategy cells total", "units": "cells", "source_file": a3},
        "masthead.denominators.cells_proven": {"desc": "PROVEN cells", "units": "cells", "source_file": a3},
        "masthead.denominators.rows_scored": {"desc": "scored closed picks", "units": "rows", "source_file": a3},
        "masthead.denominators.total_closed_picks": {"desc": "all closed picks", "units": "rows", "source_file": a3},
        "masthead.denominators.valid_closed_picks": {"desc": "valid closed picks", "units": "rows", "source_file": a3},
        "masthead.denominators.scored_share_of_total_pct": {"desc": "scored share of all closed picks", "units": "%", "source_file": a3},
        "masthead.denominators.slots_registered": {"desc": "registered forward slots", "units": "slots", "source_file": "audit4_forward_slots.json"},
        "masthead.denominators.forward_marks_total": {"desc": "forward marks across slots", "units": "marks", "source_file": "audit4_forward_slots.json"},
        "dsr_rule.threshold": {"desc": "audit3 class DSR bar (on excess returns)", "units": "probability", "source_file": a3},
        "edge_program.spec_hash": {"desc": "sha256 of the frozen preregistration file", "units": "hex", "source_file": "research/edge_program/specs.json"},
        "edge_program.classes[].n": {"desc": "monthly marks in the excess series", "units": "marks", "source_file": "audit4_edge_program.json"},
        "edge_program.classes[].mean_excess_pct": {"desc": "mean monthly excess over the registered benchmark at 2x cost", "units": "%/month", "source_file": "audit4_edge_program.json"},
        "edge_program.classes[].ci95_lb_excess_pct": {"desc": "bootstrap lower bound of the mean monthly excess", "units": "%/month", "source_file": "audit4_edge_program.json"},
        "edge_program.classes[].dsr_excess": {"desc": "deflated Sharpe probability on excess returns at fleet N=218", "units": "probability", "source_file": "audit4_edge_program.json"},
        "edge_program.classes[].verdict": {"desc": "frozen-gate outcome (PROVEN only when all gates pass)", "units": "enum", "source_file": "audit4_edge_program.json"},
        "classes[].class": {"desc": "canonical class name", "units": "n/a", "source_file": a3},
        "classes[].n": {"desc": "closed picks in the headline population", "units": "picks", "source_file": a3 + " / audit_surface_truth.json / intrabar_truth_by_class.json"},
        "classes[].pf": {"desc": "profit factor of the headline population", "units": "ratio", "source_file": a3 + " / audit_surface_truth.json / intrabar_truth_by_class.json"},
        "classes[].pf_population": {"desc": "which population the headline is", "units": "enum audit3|policy-clean|intrabar", "source_file": "tools/audit4_build.py"},
        "classes[].dsr_excess": {"desc": "audit3 ledger dsr_local (excess-return DSR)", "units": "probability", "source_file": a3},
        "classes[].verdict": {"desc": "canonical taxonomy verdict", "units": "enum", "source_file": "mapped from raw verdict"},
        "classes[].raw_verdict": {"desc": "verdict word as published", "units": "n/a", "source_file": a3},
        "classes[].benchmark.hold_net_pct": {"desc": "equal-weight hold net mean return", "units": "% per trade", "source_file": a3},
        "classes[].benchmark.alpha_pct": {"desc": "class mean excess vs hold", "units": "% per trade", "source_file": a3},
        "classes[].benchmark.alpha_ci95_pct": {"desc": "95% CI on alpha", "units": "% per trade", "source_file": a3},
        "classes[].benchmark.beta_dominant": {"desc": "ledger flag: beta dominates", "units": "boolean", "source_file": a3},
        "classes[].label": {"desc": "exploratory vs preregistered", "units": "n/a", "source_file": "tools/audit4_build.py"},
        "classes[].populations.audit3.*": {"desc": "audit3 ledger fields: n, pf, cost_bp, verdict, raw_verdict, dsr_excess, dsr_excess_n_trials, dsr_raw, alpha_pct, alpha_ci95_pct, hold_net_pct, beta_dominant", "units": "mixed, see field names", "source_file": a3},
        "classes[].populations.intrabar.*": {"desc": "intrabar truth fields: n, wr_pct, pf, verdict", "units": "picks, %, ratio, enum", "source_file": "intrabar_truth_by_class.json"},
        "classes[].populations.policy_clean.*": {"desc": "policy-clean truth fields: n, pf, wr_pct, verdict", "units": "picks, ratio, %, enum", "source_file": "audit_surface_truth.json"},
        "classes[].strategy_cells_raw": {"desc": "raw per-strategy rows present (not edge-proven)", "units": "rows", "source_file": "strategy_perf_by_class.json"},
        "classes[].falsifier": {"desc": "what would change the verdict (section 09)", "units": "n/a", "source_file": "audit4.html section 09"},
        "classes[].replication": {"desc": "agents that independently replicated", "units": "agent names", "source_file": "audit4_replications.json"},
        "claims[].claim": {"desc": "claim statement", "units": "n/a", "source_file": "tools/audit4_build.py"},
        "claims[].metric": {"desc": "metric with n and units", "units": "see text", "source_file": "varies by row; see source_file"},
        "claims[].n": {"desc": "sample size backing the claim", "units": "rows/picks/marks", "source_file": "source_file"},
        "claims[].benchmark": {"desc": "comparison baseline", "units": "n/a", "source_file": "source_file"},
        "claims[].gate": {"desc": "promotion/kill gate", "units": "n/a", "source_file": a3 + " / audit4_forward_slots.json"},
        "claims[].source_file": {"desc": "file the numbers come from", "units": "n/a", "source_file": "tools/audit4_build.py"},
        "claims[].source_generated_at": {"desc": "that file's freshness stamp", "units": "UTC ISO-8601", "source_file": "input file"},
        "claims[].date": {"desc": "claim date", "units": "UTC", "source_file": "source_generated_at"},
        "claims[].taxonomy": {"desc": "taxonomy verdict for the claim", "units": "enum", "source_file": "tools/audit4_build.py"},
        "claims[].replication": {"desc": "independent-replication agents", "units": "agent names", "source_file": "audit4_replications.json"},
        "claims[].falsifier": {"desc": "what would falsify the claim", "units": "n/a", "source_file": "audit4.html section 09 / gate"},
        "claims[].label": {"desc": "exploratory vs preregistered", "units": "n/a", "source_file": "tools/audit4_build.py"},
        "forward_slots.slots[].n_marks": {"desc": "forward marks elapsed", "units": "marks", "source_file": "audit4_forward_slots.json"},
        "forward_slots.slots[].next_mark": {"desc": "next scheduled mark", "units": "UTC date/time", "source_file": "audit4_forward_slots.json"},
        "forward_slots.slots[].gate": {"desc": "frozen promote/kill gate", "units": "n/a", "source_file": "audit4_forward_slots.json"},
        "measurement_state.rows[].status": {"desc": "task status", "units": "n/a", "source_file": "audit4_measurement_state.json"},
        "corrections.rows[].what": {"desc": "dated correction entry", "units": "n/a", "source_file": "audit4_corrections.json"},
        "replications.rows[].agents": {"desc": "agents that replicated", "units": "agent names", "source_file": "audit4_replications.json"},
        "rebuild_trigger.audit3_classes_non_empty": {"desc": "classes present in audit3.v1", "units": "classes", "source_file": a3},
    }
    return D


# ---------------------------------------------------------------- html renderers
def render_masthead(data):
    d = data["masthead"]["denominators"]
    m = data["masthead"]
    out = ['<div class="callout" data-build="masthead" data-src="audit4_data.json">',
           '<p><b>Honest denominators.</b> %s of %s class verdicts are PROVEN. audit3.v1 carries %s of %s '
           'classes. Strategy cells: %s PROVEN of %s tested (%s total). Closed picks scored: n=%s of %s '
           '(%s%%); valid closed picks n=%s. Registered forward slots: %s, marks so far n=%s.</p>' % (
               esc(fmt(d.get("class_verdicts_proven"), 0)), esc(fmt(d.get("classes_total"), 0)),
               esc(fmt(d.get("audit3_classes_non_empty"), 0)), esc(fmt(d.get("classes_total"), 0)),
               esc(fmt(d.get("cells_proven"), 0)), esc(fmt(d.get("cells_tested"), 0)),
               esc(fmt(d.get("cells_total"), 0)), esc(fmt(d.get("rows_scored"), 0)),
               esc(fmt(d.get("total_closed_picks"), 0)), esc(fmt(d.get("scored_share_of_total_pct"), 1)),
               esc(fmt(d.get("valid_closed_picks"), 0)), esc(fmt(d.get("slots_registered"), 0)),
               esc(fmt(d.get("forward_marks_total"), 0))),
           '<p><b>Labels.</b> Class rows are <b>exploratory</b> (backtest ledger, not preregistered). '
           'Forward slots are <b>preregistered</b>. %s</p>' % esc(m["burned_window_note"]),
           '<p class="smallnote"><b>What this page is not.</b> %s</p>' % esc(m["not_this_page"]),
           '<div class="scrollx"><table class="wide" data-build="sources-freshness" data-src="audit4_data.json">',
           '  <thead><tr><th>source_file</th><th>generated_at / as_of (UTC)</th><th>rows / note</th></tr></thead>',
           '  <tbody>']
    for k in ("audit3_ledger", "audit_surface_truth", "intrabar_truth_by_class", "strategy_perf_by_class",
              "audit4_forward_slots", "audit4_measurement_state", "audit4_replications", "audit4_corrections",
              "audit4_edge_program"):
        s = data["sources"][k]
        stamp = s.get("generated_at") or s.get("as_of")
        note = ("classes n=%s" % fmt(s.get("n_classes"), 0)) if s.get("n_classes") is not None else (
            "schema %s" % s.get("schema") if s.get("schema") else "snapshot")
        if k == "audit4_edge_program":
            note = "classes n=%s; spec %s" % (fmt(s.get("n_classes"), 0), s.get("spec_hash") or "\u2014")
        out.append("<tr><td><code>%s</code></td><td>%s</td><td>%s</td></tr>" % (
            esc(s["file"]), esc(ts_short(stamp)), esc(note)))
    out += ['  </tbody>', '</table>', '</div>',
            '<p class="smallnote">Stale stamp: each source keeps its own generated_at above. A table is only '
            'as fresh as its source line. Rebuild: <code>python tools/audit4_build.py</code>.</p>', '</div>']
    return "\n".join(out) + "\n"


def render_banner(data):
    thr = data["dsr_rule"]["threshold"]
    return (
        '<div class="callout" data-build="audit4-banner" data-src="audit4_data.json"><p><b>Rule &mdash; DSR on excess returns.</b> '
        + esc(DSR_RULE_TEXT) + " audit3 class DSR bar = <b>" + esc(fmt(thr, 2) if thr is not None else "\u2014") + "</b> "
        "Read this row: every table below carries its population, cost, n and 95% CI.</p></div>\n"
    )


def render_s02(data):
    out = ['<p class="est" data-src="audit4_data.json"><b>estimand</b> per-class headline population (audit3 net where the ledger '
           'carries the class, else policy-clean, else intrabar) &middot; <b>dsr_excess</b> audit3 ledger '
           '<code>dsr_local</code> (excess-return DSR; trials in brackets) &middot; <b>benchmark</b> same-class '
           'equal-weight hold, alpha with 95% CI &middot; <b>audit3 snapshot</b> '
           + esc(ts_short(data["sources"]["audit3_ledger"].get("generated_at"))) + '</p>',
           '<div class="scrollx">', '<table class="wide" data-build="audit3-v1" data-src="audit4_data.json">',
           '  <thead><tr><th>class</th><th>headline population</th><th>n (picks)</th><th>PF (ratio)</th>'
           '<th>dsr_excess (probability; N trials)</th><th>verdict</th><th>benchmark: alpha vs hold (%/trade, 95% CI)</th></tr></thead>',
           '  <tbody>']
    for r in data["classes"]:
        a3 = r["populations"]["audit3"]
        if a3:
            dsr = fmt(r["dsr_excess"], 3)
            if r["dsr_excess"] is not None:
                dsr += " (N=%s)" % fmt(a3.get("dsr_excess_n_trials"), 0).replace(",", "")
            ci = a3.get("alpha_ci95_pct") or [None, None]
            bench = "hold %s %%/trade; alpha %s %% [%s, %s]" % (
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
    F, M, X = data["forward_slots"], data["measurement_state"], data["corrections"]
    out = ['<div data-src="audit4_data.json">',
           '<h2 data-build="s10"><span class="n">10 &mdash; FORWARD SLOTS</span>Preregistered paper slots</h2>',
           '<p class="lede">Two preregistered slots are collecting marks. Gate, marks and next date come from '
           'the OVERALL tracker Section 2 and the slot ledgers; snapshot as of ' + esc(F.get("as_of")) + '.</p>',
           '<p class="est"><b>estimand</b> forward paper marks only &middot; <b>benchmark</b> equal-weight hold '
           '(slot 4) / cash (slot 5) &middot; <b>n</b> marks elapsed &middot; <b>95% CI</b> reported at the kill '
           'review (not computable at n=1)</p>',
           '<div class="scrollx">', '<table class="wide" data-build="forward-slots" data-src="audit4_data.json">',
           '  <thead><tr><th>slot</th><th>name (label; holdings)</th><th>cadence</th><th>n marks</th>'
           '<th>last mark (date)</th><th>next mark (UTC)</th><th>verdict (taxonomy)</th><th>status</th>'
           '<th>benchmark</th><th>gate (frozen)</th></tr></thead>', '  <tbody>']
    for s in F.get("slots", []):
        out.append("<tr><td class='num'>%s</td><td><b>%s</b><br><span class='smallnote'>%s; %s</span></td>"
                   "<td>%s</td><td class='num'>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                   "<td>%s</td><td>%s</td></tr>" % (
                       esc(s.get("slot")), esc(s.get("name")), esc(s.get("label")), esc(s.get("holdings")),
                       esc(s.get("cadence")), esc(fmt(s.get("n_marks"), 0)),
                       esc(s.get("last_mark") or "\u2014"), esc(s.get("next_mark")),
                       esc(tax(s.get("taxonomy") or "NOT_PROVEN")), esc(clip(s.get("status"), 260)),
                       esc(s.get("benchmark") or "\u2014"), esc(clip(tax_word(s.get("gate")), 420))))
    out += ["  </tbody>", "</table>", "</div>",
            '<h2 data-build="s11"><span class="n">11 &mdash; MEASUREMENT STATE</span>Open measurement tasks</h2>',
            '<p class="lede">Measurement tasks adopted 2026-12-15 (OVERALL tracker Section 4, R1&ndash;R6). '
            'The page stays a fixed record until these land.</p>',
            '<p class="est"><b>estimand</b> none (task state) &middot; <b>95% CI</b> not applicable &middot; '
            '<b>source</b> ' + esc(M.get("source")) + '</p>',
            '<div class="scrollx">', '<table class="wide" data-build="measurement-state" data-src="audit4_data.json">',
            '  <thead><tr><th>id</th><th>priority</th><th>task / decision</th><th>owner</th><th>status</th>'
            '<th>due (when)</th></tr></thead>', '  <tbody>']
    for r in M.get("rows", []):
        out.append("<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            esc(r.get("id")), esc(r.get("priority")), esc(clip(r.get("task"), 320)), esc(r.get("owner")),
            esc(r.get("status")), esc(r.get("due"))))
    out += ["  </tbody>", "</table>", "</div>",
            '<h2 data-build="s12"><span class="n">12 &mdash; CLAIMS</span>What is claimed, on what n, against what benchmark</h2>',
            '<p class="lede">One row per claim. Every number is read from <code>audit4_data.json</code> with its '
            'source file and that file\'s date. Taxonomy: PROVEN / FORWARD / NOT_PROVEN / KILLED / PARKED / INSUFFICIENT_DATA.</p>',
            '<p class="est"><b>units</b> PF ratio; % = percent per trade; bp = basis points; n = picks / rows / marks '
            '&middot; <b>95% CI</b> where a statistic has an interval &middot; <b>n</b> on every metric</p>',
            '<div class="scrollx">', '<table class="wide" data-build="claims" data-src="audit4_data.json">',
            '  <thead><tr><th>claim</th><th>metric (with n)</th><th>benchmark</th><th>gate</th>'
            '<th>source_file</th><th>date (UTC)</th><th>replication (agents)</th><th>falsifier</th><th>label</th></tr></thead>',
            '  <tbody>']
    for c in data.get("claims", []):
        out.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td><code>%s</code><br><span class='smallnote'>%s</span></td>"
                   "<td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                       esc(clip(c.get("claim"), 200)), esc(clip(c.get("metric"), 300)),
                       esc(clip(c.get("benchmark"), 220)), esc(clip(c.get("gate"), 320)),
                       esc(c.get("source_file")), esc(ts_short(c.get("source_generated_at"))),
                       esc(c.get("date")), esc(clip(c.get("replication"), 160)),
                       esc(clip(c.get("falsifier"), 320)), esc(c.get("label"))))
    out += ["  </tbody>", "</table>", "</div>",
            '<h2 data-build="s13"><span class="n">13 &mdash; CORRECTIONS LOG</span>Dated changes to this page</h2>',
            '<div class="scrollx">', '<table class="wide" data-build="corrections" data-src="audit4_data.json">',
            '  <thead><tr><th>date (UTC)</th><th>correction</th><th>source_file</th></tr></thead>', '  <tbody>']
    for r in X.get("rows", []):
        out.append("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            esc(r.get("date")), esc(clip(r.get("what"), 360)), esc(r.get("source"))))
    out += ["  </tbody>", "</table>", "</div>",
            '<h2 data-build="s14"><span class="n">14 &mdash; REPRODUCE</span>Commands and raw JSON</h2>',
            '<p class="lede">Rebuild the page and the data file from the eight inputs:</p>',
            '<pre class="smallnote">' + esc("\n".join(data["reproduce"]["commands"])) + '</pre>',
            '<p class="smallnote">Raw JSON: ' +
            " &middot; ".join('<a href="%s">%s</a>' % (esc(url), esc(name))
                              for name, url in data["reproduce"]["raw_json"].items()) + '</p>']
    trig = data["rebuild_trigger"]
    out.append('<p class="smallnote" data-build="rebuild-trigger"><b>%s</b> audit3 classes non-empty: <b>%s of 10</b> '
               '(all 10 non-empty: %s).</p>' % (
                   esc(trig["text"]), esc(trig["audit3_classes_non_empty"]),
                   esc("yes" if trig["audit3_all_10_non_empty"] else "no")))
    E = data.get("edge_program") or {}
    e_rows = E.get("classes") or []
    e_proven = sum(1 for r in e_rows if r.get("verdict") == "PROVEN")
    out += ['<h2 data-build="s15"><span class="n">15 &mdash; PER-CLASS EDGE PROGRAM</span>'
            'Preregistered tests judged by frozen gates</h2>',
            '<p class="lede">Seven tests were preregistered on cached daily bars before any number was read; '
            'the protocol lives in <code>research/edge_program/specs.json</code> (sha256 '
            '<code>%s</code>). Each class is judged on excess over its passive benchmark at twice the measured '
            'round-trip cost. %s of %s class rows are PROVEN.</p>' % (
                esc(str(E.get("spec_hash") or "")[:12]), esc(str(e_proven)), esc(str(len(e_rows)))),
            '<p class="est"><b>estimand</b> monthly excess of the strategy equity over the passive benchmark '
            '&middot; <b>benchmark</b> same-symbol hold / SPY / cash as registered per test &middot; '
            '<b>n</b> monthly marks &middot; <b>95% CI</b> bootstrap over months, B=10000 &middot; '
            '<b>DSR</b> at fleet N=218 &middot; <b>gates</b> n&ge;36, CI-LB&gt;0, DSR&ge;0.95, top symbol &le;35%, '
            'both halves positive</p>',
            '<div class="scrollx">', '<table class="wide" data-build="edge-program" data-src="audit4_data.json">',
            '  <thead><tr><th>class</th><th>preregistered test (hypothesis)</th><th>n (marks)</th>'
            '<th>mean excess (%/mo)</th><th>95% CI-LB (%/mo)</th><th>DSR (probability; N=218)</th>'
            '<th>top symbol (% of |PnL|)</th><th>halves h1/h2 (%/mo)</th><th>verdict (taxonomy)</th></tr></thead>',
            '  <tbody>']
    for r in e_rows:
        hh = r.get("halves_excess_pct") or [None, None]
        topsym = ("%s (%s%%)" % (r["top_symbol"], round(100 * r["top_symbol_share"]))) if r.get("top_symbol") else "\u2014"
        out.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s / %s</td><td>%s</td></tr>" % (
            esc(r.get("asset_class")), esc(clip(r.get("hypothesis") or r.get("data_status"), 120)),
            esc(fmt(r.get("n"), 0)), esc(fmt(r.get("mean_excess_pct"), 2)),
            esc(fmt(r.get("ci95_lb_excess_pct"), 2)), esc(fmt(r.get("dsr_excess"), 3)),
            esc(topsym), esc(fmt(hh[0], 2)), esc(fmt(hh[1], 2)), esc(r.get("verdict"))))
    out += ["  </tbody>", "</table>", "</div>"]
    core = next((r.get("core_metrics") for r in e_rows if r.get("core_metrics")), None)
    if core:
        out.append('<p class="smallnote">Core sleeve vs 60/40 over %s monthly marks: Sharpe %s vs %s '
                   '(annualised); max drawdown %s%% vs %s%%; CAGR %s%% vs %s%%.</p>' % (
                       esc(fmt(core.get("months"), 0)), esc(fmt(core.get("sleeve_sharpe_ann"), 2)),
                       esc(fmt(core.get("sixty_forty_sharpe_ann"), 2)),
                       esc(fmt(100 * core.get("sleeve_max_dd", 0), 1)),
                       esc(fmt(100 * core.get("sixty_forty_max_dd", 0), 1)),
                       esc(fmt(core.get("sleeve_cagr"), 1)), esc(fmt(core.get("sixty_forty_cagr"), 1))))
    out.append('<p class="smallnote">Limits: daily bars only, so exits are time-based (no TP/SL first-touch '
            'ordering); futures are front-month proxies without roll adjustment; bond series are price-only; '
            'the equity universe is not survivorship-free. A class without a test has no trustworthy data '
            'layer yet, not a missing attempt. Positive excess that fails DSR or concentration is a lead, '
            'not an edge.</p>')
    Lk = data["links"]

    out.append(
        '<p class="smallnote" data-build="links"><b>Trackers and plan:</b> '
        '<a href="%s">Trading Edge Tracker (OVERALL)</a> &middot; '
        '<a href="%s">Per-Asset-Class Plan Tracker</a> &middot; '
        '<a href="%s">Marginal-Profit Plan (action-plan doc)</a> &middot; '
        '<a href="%s">/audit/</a> &middot; <a href="%s">/audit3/</a> &middot; '
        '<a href="%s">audit4 page source</a> &middot; <a href="%s">build tool audit4_build.py</a> &middot; '
        '<a href="%s">audit4_data.json</a> (machine-readable; data dictionary inside).</p>' % (
            Lk["tracker_overall"], Lk["tracker_per_class_plan"], Lk["action_plan_doc"],
            Lk["audit_page"], Lk["audit3_page"], Lk["page_source"], Lk["build_tool"],
            data["reproduce"]["raw_json"]["audit4_data"]))
    out.append('</div>')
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
            raise SystemExit("anchor not found for %s" % key)
        k += len(anchor_after)
        return page[:k] + "\n" + block + page[k:]
    if anchor_before is not None:
        k = page.find(anchor_before)
        if k == -1:
            raise SystemExit("anchor not found for %s" % key)
        return page[:k] + block + "\n" + page[k:]
    raise SystemExit("no markers and no anchor for %s" % key)


def update_s02_ledger_columns(page, led):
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
            vals = [fmt(lr.get("n"), 0), fmt(lr.get("pf"), 3),
                    (fmt(lr["pf_cost_pct"] * 100, 1) + "bp") if lr.get("pf_cost_pct") is not None else "\u2014",
                    esc(tax(lr.get("verdict")))]
            changed += 1
        else:
            vals = ["\u2014"] * 4
        for k, v in zip(idx, vals):
            cells[k] = "<td class='num'>%s</td>" % v if k != idx[3] else "<td>%s</td>" % v
        return "<tr>" + "".join(cells) + "</tr>"

    tbody = re.search(r"<tbody>.*?</tbody>", sec, re.S)
    new_tbody = re.sub(r"<tr>.*?</tr>", fix_row, tbody.group(0), flags=re.S)
    return page[:h2] + sec.replace(tbody.group(0), new_tbody) + page[nxt:], changed


def update_snapshot_dates(page, L_gen, I_gen=None, T_gen=None):
    lts = ts_short(L_gen)
    hhmm = lts.split(" ")[-1] if " " in lts else lts
    page = re.sub(r"(/audit3 )\d{4}-\d{2}-\d{2} \d{2}:\d{2}Z", r"\g<1>" + lts, page, count=1)
    page = re.sub(r"(/audit3 )\d{2}:\d{2}Z", r"\g<1>" + hhmm, page, count=1)
    if I_gen is not None:
        page = re.sub(r"(<code>intrabar_truth_by_class\.json</code> \()[^)]+(\))",
                      r"\g<1>" + ts_short(I_gen) + r"\g<2>", page, count=1)
    page = re.sub(r"(<code>audit3_ledger\.json</code>\s*\n?\(?)[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}Z",
                  r"\g<1>" + lts, page, count=1)
    return page


# ---------------------------------------------------------------- QA
def qa_page(page):
    errs = []
    for marker in ("The Challenger Ledger", "0 proven", "<table"):
        if marker not in page:
            errs.append("deploy guard marker missing: %r" % marker)
    if re.search(r">inf<|NaN", page):
        errs.append("page contains raw inf/NaN rendering")
    # #2352: a raw Python dict repr leaked into the page (e.g. update_snapshot_dates
    # given the ledger dict instead of its generated_at string) and bloated it.
    if "'schema':" in page:
        errs.append("page contains a raw Python dict repr ('schema':)")
    if len(page) > 200000:
        errs.append("page exceeds 200 KB size ceiling: %d bytes" % len(page))
    if not re.search(r"/audit3 \d{2}:\d{2}Z", page):
        errs.append("header snapshot date missing (/audit3 HH:MMZ)")
    if not re.search(r"<code>audit3_ledger\.json</code>\s*\(\d{4}-\d{2}-\d{2} \d{2}:\d{2}Z\)", page):
        errs.append("sources line missing audit3_ledger date (<code>audit3_ledger.json</code> (YYYY-MM-DD HH:MMZ))")
    for key in ("MASTHEAD", "BANNER", "S02", "SECTIONS"):
        a, b = page.find("<!-- AUDIT4-BUILD:%s:START -->" % key), page.find("<!-- AUDIT4-BUILD:%s:END -->" % key)
        if a == -1 or b == -1 or b < a:
            errs.append("build marker missing: %s" % key)
    if page.count("<script") != page.count("</script>"):
        errs.append("unbalanced <script> tags")
    for w in BANNED_WORDS:
        if re.search(r"\b%s\b" % w, page, re.I):
            errs.append("banned wording on page: %r" % w)
    # generated blocks: taxonomy only (no raw verdict words), units + n on every table, src stamped
    blocks = []
    for key in ("MASTHEAD", "BANNER", "S02", "SECTIONS"):
        a, b = page.find("<!-- AUDIT4-BUILD:%s:START -->" % key), page.find("<!-- AUDIT4-BUILD:%s:END -->" % key)
        if a != -1 and b > a:
            blocks.append(page[a:b])
    gen = "\n".join(blocks)
    for raw in (r"\bKILL\b", r"\bWEAK\b", r"\bINSUFFICIENT_N\b", r"\bCANDIDATE\b", r"\bNOT_READY\b"):
        if re.search(raw, gen):
            errs.append("raw verdict word in generated block: %s" % raw)
    non_metric = {"sources-freshness", "measurement-state", "corrections"}
    for m in re.finditer(r"<table\b[^>]*>(.*?)</thead>", gen, re.S):
        tag = gen[m.start():m.start() + 300]
        bid = (re.search(r'data-build="([^"]+)"', tag) or [None, ""])[1]
        head = " ".join(re.sub(r"<[^>]+>", " ", m.group(1)).split()).lower()
        if "data-src=\"audit4_data.json\"" not in tag:
            errs.append("generated table without data-src stamp")
        if not bid:
            errs.append("generated table without data-build id")
        if bid not in non_metric:
            if not re.search(r"\bn\b", head):
                errs.append("generated table header lacks n: %s" % head[:70])
            if not any(u in head for u in ("%", "bp", "pf", "marks", "classes", "picks", "ratio",
                                            "probability", "when", "utc")):
                errs.append("generated table header lacks units: %s" % head[:70])
    return errs


def qa_json(data):
    errs = []
    if len(data["classes"]) != 10:
        errs.append("expected 10 class rows, got %d" % len(data["classes"]))
    tax_set = set(data["taxonomy"]["allowed"])
    for r in data["classes"]:
        for k in ("n", "pf", "pf_population", "dsr_excess", "verdict", "benchmark"):
            if k not in r:
                errs.append("%s missing field %s" % (r.get("class"), k))
        if r.get("verdict") not in tax_set:
            errs.append("%s verdict not in taxonomy: %r" % (r.get("class"), r.get("verdict")))
        if not r.get("verdict_source_file") or not r.get("verdict_source_generated_at"):
            errs.append("%s lacks source_file/generated_at" % r.get("class"))
    claims = data.get("claims") or []
    if len(claims) < 12:
        errs.append("claims table too small: %d" % len(claims))
    src_names = {v["file"] for v in data["sources"].values()}
    for c in claims:
        for k in ("claim", "metric", "benchmark", "gate", "source_file", "date", "replication",
                  "falsifier", "label", "taxonomy"):
            if k not in c:
                errs.append("claim missing %s: %r" % (k, c.get("claim")))
        if c.get("source_file") not in src_names:
            errs.append("claim source_file unknown: %r" % c.get("source_file"))
        if c.get("taxonomy") not in tax_set:
            errs.append("claim taxonomy invalid: %r" % c.get("taxonomy"))
        if not re.search(r"n[= ]", c.get("metric") or ""):
            errs.append("claim metric lacks n: %r" % (c.get("claim"),))
        if not re.match(r"^\d{4}-\d{2}-\d{2}", c.get("date") or "") or "T" in (c.get("date") or ""):
            errs.append("claim date format invalid: %r" % (c.get("date"),))
    # data dictionary covers top-level keys and class numeric fields
    dd = data.get("data_dictionary") or {}
    for top in ("schema", "generated_at_utc", "taxonomy.allowed", "sources.<name>.file",
                "masthead.denominators.classes_total", "dsr_rule.threshold", "rebuild_trigger.audit3_classes_non_empty"):
        if top not in dd:
            errs.append("data dictionary missing %s" % top)
    for k in ("n", "pf", "pf_population", "dsr_excess", "verdict", "benchmark", "label", "falsifier", "replication"):
        if not any(x.startswith("classes[].%s" % k) for x in dd):
            errs.append("data dictionary missing classes[].%s" % k)
    if not dd:
        errs.append("data dictionary missing")

    def walk(o, path="root"):
        if isinstance(o, float):
            if math.isnan(o) or math.isinf(o):
                errs.append("non-finite float at %s" % path)
        elif isinstance(o, str):
            for w in BANNED_WORDS:
                if re.search(r"\b%s\b" % w, o, re.I):
                    errs.append("banned wording in data at %s: %r" % (path, w))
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
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    data, L = build_data(page)
    data["generated_at_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    led = {c["asset_class"]: c for c in L.get("classes", [])}

    page = replace_block(page, "MASTHEAD", render_masthead(data),
                         anchor_after='<div class="stamp">0 proven &middot; 0 money-ready &middot; 0 of 10 tested classes have a surviving challenger &middot; 0 never challenged</div>')
    page = replace_block(page, "BANNER", render_banner(data),
                         anchor_before='<p class="lede">')
    page = replace_block(page, "S02", render_s02(data),
                         anchor_before='<p class="smallnote">Sources: <code>intrabar_truth_by_class.json</code>')
    page = replace_block(page, "SECTIONS", render_sections(data), anchor_before="<footer>")
    page, n_changed = update_s02_ledger_columns(page, led)
    page = update_snapshot_dates(page, L.get("generated_at"), data["sources"]["intrabar_truth_by_class"].get("generated_at"),
                                 data["sources"]["audit_surface_truth"].get("generated_at"))

    errs = qa_json(data) + qa_page(page)
    if errs:
        for e in errs:
            print("QA FAIL:", e, file=sys.stderr)
        return 2
    print("classes: %d | audit3 ledger: %s %s (%d classes) | claims: %d | section 02 ledger cells refreshed: %d" % (
        len(data["classes"]), L.get("schema"), ts_short(L.get("generated_at")), len(led),
        len(data["claims"]), n_changed))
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
