#!/usr/bin/env python3
"""Fleet trial registry builder (task R6).

One row per tested hypothesis across the fleet so multiplicity is counted once, not per agent.
Row schema: agent, hypothesis, family, n, dsr, verdict, source (+ raw_verdict, date).

Inputs (docs/trial_registry_inputs/):
  edge_rounds_registry_2026-12-15.jsonl   snapshot of antigravity_review_Nov192026
                                          docs/trial_registry.jsonl (hash-chained, 835 rows)
  edge_rounds_summary_2026-12-15.json     its summary
  agent_tab_hypotheses_2026-12-15.json    hypothesis-result rows copied from the tracker sheet
                                          tabs (FREEBUFF / HERMES / OPENMAUSBOT / OPENCODE /
                                          KILOCODE, gviz CSV 2026-12-15)
  registered_forward_2026-12-15.json      preregistered forward hypotheses (slots 4, 5, H-MF-01)
  audit_dashboard/data/audit3_ledger.json tested strategy cells (n >= required_n)

Outputs: docs/TRIAL_REGISTRY.json (every row) + docs/TRIAL_REGISTRY.md (readable tables).

Verdicts use only the canonical taxonomy: PROVEN / FORWARD / NOT_PROVEN / KILLED / PARKED /
INSUFFICIENT_DATA. The source's own word is kept as raw_verdict. Numbers are copied, never
invented; where a source reported no DSR or no N the cell says "n/a", it is not estimated.

Usage: python tools/trial_registry_build.py [--check]
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INP = os.path.join(ROOT, "docs", "trial_registry_inputs")
LEDGER_LIVE = os.path.join(ROOT, "audit_dashboard", "data", "audit3_ledger.json")
# Dated snapshot of the ledger the committed registry was built from (2026-12-15T12:42:09Z,
# 65 tested cells). The live ledger has since drifted (48 tested cells on 2026-12-24), so the
# snapshot keeps the rebuild reproducible; falls back to the live file when absent.
LEDGER_SNAPSHOT = os.path.join(INP, "audit3_ledger_2026-12-15.json")
LEDGER = LEDGER_SNAPSHOT if os.path.exists(LEDGER_SNAPSHOT) else LEDGER_LIVE
OUT_JSON = os.path.join(ROOT, "docs", "TRIAL_REGISTRY.json")
OUT_MD = os.path.join(ROOT, "docs", "TRIAL_REGISTRY.md")

TAXONOMY = ["PROVEN", "FORWARD", "NOT_PROVEN", "KILLED", "PARKED", "INSUFFICIENT_DATA"]
MAP = {
    "KILL": "KILLED", "KILLED": "KILLED",
    "UNPROVEN": "NOT_PROVEN", "WEAK": "NOT_PROVEN", "CANDIDATE": "NOT_PROVEN",
    "NOT_PROVEN": "NOT_PROVEN", "NOT_READY": "NOT_PROVEN",
    "NOT_RUN": "INSUFFICIENT_DATA", "INSUFFICIENT_N": "INSUFFICIENT_DATA",
    "INSUFFICIENT_DATA": "INSUFFICIENT_DATA",
    "PROVEN": "PROVEN", "PROVEN_T2": "PROVEN", "FORWARD": "FORWARD", "PARKED": "PARKED",
    "FAIL": "NOT_PROVEN",
}
SOURCES = {
    "audit3_ledger": "audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n)",
    "agent_tabs": "docs/trial_registry_inputs/agent_tab_hypotheses_2026-12-15.json (tracker tabs)",
    "registered_forward": "docs/trial_registry_inputs/registered_forward_2026-12-15.json",
    "edge_rounds": "docs/trial_registry_inputs/edge_rounds_registry_2026-12-15.jsonl "
                  "(antigravity_review_Nov192026 docs/trial_registry.jsonl)",
}


class InputError(Exception):
    """A pinned input is missing or unreadable: nothing may be written."""


def load_json_input(path):
    """Read one JSON input, naming the file on any failure."""
    if not os.path.exists(path):
        raise InputError("missing input file: %s" % path)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:  # ValueError covers JSONDecodeError
        raise InputError("unreadable input file: %s: %s" % (path, exc))


def load_jsonl_input(path):
    """Read one JSON-lines input, naming the file and line on any failure."""
    if not os.path.exists(path):
        raise InputError("missing input file: %s" % path)
    out = []
    lineno = 0
    try:
        with open(path, encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, 1):
                if line.strip():
                    out.append(json.loads(line))
    except (OSError, ValueError) as exc:
        raise InputError("unreadable input file: %s: line %d: %s" % (path, lineno, exc))
    return out


def family_ntrials(er):
    """Family N from cumulative round snapshots, plus the snapshots that lack the counter.

    Every edge row is a cumulative round snapshot, so a family's N is its LAST row's
    trials_total. A snapshot without the counter must never silently reset N to 0 - that
    understates multiplicity, always in the flattering direction - so the last known
    value is kept and the family is reported. Returns (trials_by_family, missing), where
    missing maps a family to the round ids whose snapshots carried no usable counter.
    """
    trials, missing = {}, {}
    for e in er:
        name = e.get("family")
        raw = e.get("trials_total")
        try:
            val = int(raw) if raw is not None and str(raw).strip() != "" else None
        except (TypeError, ValueError):
            val = None
        if val is None:
            missing.setdefault(name, []).append(e.get("round_id"))
        else:
            trials[name] = val
    return trials, missing


def tax(raw):
    if raw is None:
        return "INSUFFICIENT_DATA"
    return MAP.get(str(raw).upper(), "NOT_PROVEN")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()[:16]


def esc(s):
    return ("" if s is None else str(s)).replace("|", "/").replace("\n", " ").strip()


def load_rows():
    rows = []
    # 1. audit3 ledger tested cells
    L = load_json_input(LEDGER)
    # tested = the ledger's own tested set: every cell whose verdict is not INSUFFICIENT_N
    # (matches audit3_ledger.summary.n_cells_tested)
    cells = [c for c in L.get("cells", [])
             if (c.get("n") or 0) > 0
             and (c.get("raw_verdict") or c.get("verdict")) != "INSUFFICIENT_N"]
    for c in cells:
        dsr = c.get("dsr_local")
        basis = "dsr_local (excess)"
        if dsr is None:
            dsr = c.get("dsr")
            basis = "dsr (raw)"
        n_tr = c.get("dsr_local_n_trials") if c.get("dsr_local") is not None else c.get("dsr_n_trials")
        rows.append({
            "agent": "audit3 ledger (all agents)",
            "hypothesis": "%s: %s %s" % (c.get("asset_class"), c.get("strategy"), c.get("direction") or ""),
            "family": "%s:%s" % (c.get("asset_class"), c.get("strategy")),
            "n": c.get("n"),
            "dsr": ("%s [%s, N trials %s]" % (round(float(dsr), 4), basis, n_tr)) if dsr is not None else "n/a",
            "verdict": tax(c.get("raw_verdict") or c.get("verdict")),
            "raw_verdict": c.get("raw_verdict") or c.get("verdict"),
            "source": SOURCES["audit3_ledger"],
            "source_group": "audit3_ledger",
            "date": (L.get("generated_at") or "")[:10],
        })
    ledger_tested = len(cells)
    # 2. agent-tab hypothesis rows
    A = load_json_input(os.path.join(INP, "agent_tab_hypotheses_2026-12-15.json"))
    for r in A["rows"]:
        rows.append({
            "agent": r["agent"], "hypothesis": r["hypothesis"], "family": r["family"],
            "n": str(r["n"]), "dsr": str(r["dsr"]), "verdict": tax(r["verdict"]),
            "raw_verdict": r["verdict"],
            "source": "%s (tab %s row %s)" % (r["source"], r.get("tab"), r.get("tab_row")),
            "source_group": "agent_tabs", "date": r.get("date"),
        })
    agent_tabs_n = len(A["rows"])
    # 3. preregistered forward hypotheses
    G = load_json_input(os.path.join(INP, "registered_forward_2026-12-15.json"))
    for r in G["rows"]:
        row = {
            "agent": r["agent"], "hypothesis": r["hypothesis"], "family": r["family"],
            "n": str(r["n"]), "dsr": str(r["dsr"]), "verdict": tax(r["verdict"]),
            "raw_verdict": r["verdict"], "source": r["source"],
            "source_group": "registered_forward", "date": G.get("as_of"),
        }
        # a dated correction note on a source row is history, not a new row: keep it
        if r.get("correction_note"):
            row["correction_note"] = r["correction_note"]
        rows.append(row)
    prereg_n = len(G["rows"])
    # 4. edge-harness trial registry (one row per family+variant)
    er_path = os.path.join(INP, "edge_rounds_registry_2026-12-15.jsonl")
    er = load_jsonl_input(er_path)
    # Family N: cumulative round snapshots, so the LAST trials_total wins; a snapshot
    # without the counter keeps the last known value and is reported (see family_ntrials).
    family_trials, missing_counter = family_ntrials(er)
    for fam_name in sorted(missing_counter, key=str):
        rounds = sorted(set(missing_counter[fam_name]), key=str)
        known = family_trials.get(fam_name)
        print("WARN: edge family %s: %d round snapshot(s) carry no trials_total (%s); keeping the last "
              "known cumulative N %s instead of 0 - warn only, registry still built." % (
                  fam_name, len(rounds), ", ".join(rounds[:3]) + (", ..." if len(rounds) > 3 else ""),
                  ("= %d" % known) if known is not None else
                  "unknown (no earlier snapshot carries it, so N stays 0)"),
              file=sys.stderr)
    # The newest round timestamp and the largest cumulative counter in the edge snapshot.
    # Live-lab rows carry no counter field at all (their `n` is a sample size, and H ids are
    # renumbered), so staleness is compared on DATES only. The snapshot may be empty (a
    # truncated/placeholder input): then there is no edge date to compare against, every
    # live-lab snapshot counts as newer, and the WARN below reports it instead of max() crashing.
    edge_ts = max((e.get("ts") or "" for e in er), default="")
    edge_max = max((int(e.get("trials_total") or 0) for e in er), default=0)
    for e in er:
        rows.append({
            "agent": "edge-harness round runner",
            "hypothesis": "%s [%s]" % (e.get("family"), e.get("variant")),
            "family": e.get("family"),
            "n": "trials_total %s (round %s)" % (e.get("trials_total"), e.get("round_id")),
            "dsr": "n/a (not recorded in registry)",
            "verdict": tax(e.get("verdict")), "raw_verdict": e.get("verdict"),
            "source": SOURCES["edge_rounds"] + " sha256:" + (e.get("hash") or "")[:16],
            "source_group": "edge_rounds", "date": (e.get("ts") or "")[:10],
        })
    # 5. optional dated live-lab snapshots: docs/trial_registry_inputs/live_lab_trials_*.json
    # live_lab_ingest_n counts every row INGESTED from these snapshots, whatever
    # source_group the snapshot row carries. It is deliberately not the size of the
    # `live_lab` source group: 4 rows (H116-H119 from the 2026-12-24 snapshot) keep
    # their own singleton group ('OMS-1 arena, h116', 'OMS-1, h117', 'FUT-1, h118',
    # 'XM-1, h119') because their H ids collide with live-lab trials 116-119. So
    # live_lab_rows = by_source_group['live_lab'] + those rows (22 = 18 + 4 here).
    live_lab_ingest_n = 0
    stale_live_lab = []   # (filename, as_of date, rows) for snapshots newer than the edge snapshot
    for fn in sorted(os.listdir(INP)):
        if not (fn.startswith("live_lab_trials_") and fn.endswith(".json")):
            continue
        LL = load_json_input(os.path.join(INP, fn))
        as_of = (LL.get("as_of") or "")[:10]
        # with an empty edge snapshot edge_ts is "" and every dated snapshot is newer
        if as_of and as_of > edge_ts[:10]:
            stale_live_lab.append((fn, as_of, len(LL["rows"])))
        for r in LL["rows"]:
            row = {
                "agent": r["agent"], "hypothesis": r["hypothesis"], "family": r["family"],
                "n": str(r["n"]), "dsr": str(r["dsr"]),
                "verdict": tax(r.get("raw_verdict")), "raw_verdict": r.get("raw_verdict"),
                "source": r["source"], "source_group": r.get("source_group") or "live_lab",
                "date": r.get("date") or LL.get("as_of"),
            }
            # carry the identity and provenance fields through: without these the
            # H116-H119 ID-collision note never reaches the registry
            for opt in ("hypothesis_id", "note", "correction_note"):
                if r.get(opt) is not None:
                    row[opt] = r[opt]
            rows.append(row)
            live_lab_ingest_n += 1
    stale_live_lab_rows = sum(n for _, _, n in stale_live_lab)
    if stale_live_lab:
        # WARN ONLY: newer live-lab trials are missing from the edge-round multiplicity
        # denominator (always the flattering direction), but the snapshot is a pinned input
        # and the impact is tiny - never fail, never drop rows.
        print("WARN: %d live-lab snapshot(s), %d rows, are dated after the newest edge-round ts %s "
              "(edge max trials_total %d) and are not in the multiplicity denominator: %s "
              "- warn only, registry still built." % (
                  len(stale_live_lab), stale_live_lab_rows, edge_ts, edge_max,
                  ", ".join("%s (%d row(s), as_of %s)" % (fn, n, d) for fn, d, n in stale_live_lab)),
              file=sys.stderr)
    # Every input is read and validated before main() can write anything. The edge-rounds
    # summary used to be read only in the markdown section, after docs/TRIAL_REGISTRY.json
    # was already overwritten: a corrupt summary then left the JSON new and the MD stale,
    # and --check (which returns before the markdown) never noticed. Reading it here makes
    # both modes fail on it, with the file named, and nothing written.
    ES = load_json_input(os.path.join(INP, "edge_rounds_summary_2026-12-15.json"))
    counts = {"ledger_tested_cells": ledger_tested, "agent_tab_rows": agent_tabs_n,
              "registered_forward_rows": prereg_n, "edge_rounds_rows": len(er),
              "live_lab_rows": live_lab_ingest_n, "stale_live_lab_rows": stale_live_lab_rows}
    # Family aggregate for the markdown edge section. The registry is a hash-chained log of
    # ROUND SNAPSHOTS: every round appends one row per variant carrying the family's
    # CUMULATIVE trials_total, so a row is not a trial and summing trials_total over rows
    # counts the same trials once per round and once per variant. N is the family's last
    # snapshot counter, and "variants"/"rounds" count DISTINCT ids, never rows.
    fam = collections.defaultdict(lambda: {"rows": 0, "trials": 0, "verdicts": collections.Counter(),
                                           "rounds": set(), "variants": set(), "date": ""})
    for r in rows:
        if r["source_group"] != "edge_rounds":
            continue
        f = fam[r["family"]]
        f["rows"] += 1
        f["verdicts"][r["verdict"]] += 1
        f["date"] = max(f["date"], r.get("date") or "")
    for e in er:
        f = fam[e.get("family")]
        f["rounds"].add(e.get("round_id"))
        f["variants"].add(e.get("variant"))
    for fam_name, f in fam.items():
        f["trials"] = family_trials.get(fam_name, 0)
    edge_trials_deduped = sum(f["trials"] for f in fam.values())
    stale_info = {"edge_ts": edge_ts, "edge_max": edge_max, "files": stale_live_lab,
                  "fam": fam, "edge_trials_deduped": edge_trials_deduped,
                  "missing_counter": missing_counter}
    return rows, counts, L, stale_info, ES


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    try:
        rows, counts, L, stale_info, ES = load_rows()
    except InputError as exc:
        print("INPUT FAIL: %s - no output file was written." % exc, file=sys.stderr)
        return 2
    stale_live_lab = stale_info["files"]
    bad = [r for r in rows if r["verdict"] not in TAXONOMY or not r["family"] or not r["hypothesis"]]
    if bad:
        print("QA FAIL: %d rows outside taxonomy or missing family/hypothesis" % len(bad), file=sys.stderr)
        return 2
    by_verdict = collections.Counter(r["verdict"] for r in rows)
    by_group = collections.Counter(r["source_group"] for r in rows)
    inputs_meta = {}
    for fn in sorted(os.listdir(INP)):
        p = os.path.join(INP, fn)
        inputs_meta[fn] = {"sha256_16": sha(p), "bytes": os.path.getsize(p)}
    inputs_meta["audit3_ledger.json"] = {"sha256_16": sha(LEDGER), "bytes": os.path.getsize(LEDGER),
                                         "generated_at": L.get("generated_at")}
    gen = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {
        "schema": "fleet-trial-registry/v1",
        "task": "R6 (fleet trial registry; one row per tested hypothesis)",
        "generated_at_utc": gen,
        "taxonomy": TAXONOMY,
        "definition": ("A row is a tested hypothesis as its source reported it. audit3 ledger rows are "
                       "strategy cells with n >= required_n; agent-tab rows are hypothesis-result rows "
                       "copied from the tracker tabs; registered rows are preregistered forward slots; "
                       "edge-harness rows are the hash-chained registry (one row per family+variant). "
                       "N and DSR are copied verbatim; 'n/a' means the source did not report it."),
        "sources": SOURCES,
        "inputs": inputs_meta,
        "counts": dict(counts, total_rows=len(rows), by_verdict=dict(by_verdict), by_source_group=dict(by_group)),
        "rows": rows,
    }
    if a.check:
        print("check ok: rows=%d by_source=%s by_verdict=%s" % (len(rows), dict(by_group), dict(by_verdict)))
        return 0
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
        fh.write("\n")

    # markdown
    md = []
    md.append("# Fleet trial registry (R6)")
    md.append("")
    md.append("Generated %s from the input snapshots below. Machine-readable full registry: "
              "`docs/TRIAL_REGISTRY.json` (%d rows). For every source group but `edge_rounds` one row = "
              "one tested hypothesis, so multiplicity is counted once, not per agent; `edge_rounds` rows "
              "are cumulative round snapshots (see its section), not one trial each." % (gen, len(rows)))
    md.append("")
    md.append("Verdict taxonomy (only these words): PROVEN / FORWARD / NOT_PROVEN / KILLED / PARKED / "
              "INSUFFICIENT_DATA. Each row also keeps `raw_verdict` from its source in the JSON. "
              "`n/a` means the source did not report that field; nothing is estimated.")
    md.append("")
    md.append("## Counts")
    md.append("")
    md.append("| source group | rows |")
    md.append("|---|---:|")
    # every source group present, so the table sums to the real total (the 6
    # live-lab rows were counted in the JSON but never shown here before)
    for k in sorted(by_group):
        md.append("| %s | %d |" % (k, by_group[k]))
    md.append("| **total** | **%d** |" % len(rows))
    md.append("")
    md.append("| verdict | rows |")
    md.append("|---|---:|")
    for k in TAXONOMY:
        md.append("| %s | %d |" % (k, by_verdict.get(k, 0)))
    md.append("")
    md.append("`counts.live_lab_rows` in the JSON is the INGEST count: every row read from the dated "
              "`live_lab_trials_*.json` snapshots (%d), whatever source group the row carries. The "
              "`live_lab` source group above holds %d of them; the remaining %d rows keep the "
              "singleton groups their snapshot rows carry (H116-H119: OMS-1 arena, OMS-1, FUT-1, "
              "XM-1) because their H ids collide with live-lab trials 116-119. So "
              "live_lab_rows = live_lab group rows + those rows, and both numbers are correct: they "
              "count different things." % (counts["live_lab_rows"], by_group.get("live_lab", 0),
                                          counts["live_lab_rows"] - by_group.get("live_lab", 0)))
    md.append("")
    md.append("Input snapshots (sha256[:16]):")
    for k, v in inputs_meta.items():
        md.append("- `%s` %s (%d bytes)" % (k, v["sha256_16"], v["bytes"]))
    md.append("")

    def table(rs, title, intro):
        md.append("## " + title)
        md.append("")
        md.append(intro)
        md.append("")
        md.append("| agent | hypothesis | family | N | DSR | verdict | source |")
        md.append("|---|---|---|---|---|---|---|")
        for r in rs:
            md.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                esc(r["agent"]), esc(r["hypothesis"]), esc(r["family"]), esc(r["n"]), esc(r["dsr"]),
                esc(r["verdict"]), esc(r["source"])))
        md.append("")

    table([r for r in rows if r["source_group"] == "registered_forward"],
          "Preregistered forward hypotheses",
          "Written before any forward return. Slots 4 and 5 and H-MF-01. Verdict FORWARD = collecting marks; "
          "NOT_PROVEN = backtest gate failed, no promotion.")
    table([r for r in rows if r["source_group"] == "agent_tabs"],
          "Agent-tab hypotheses",
          "Hypothesis-result rows copied from the tracker tabs (OPENMAUSBOT, OPENCODE, KILOCODE). "
          "FREEBUFF and HERMES tabs carried no hypothesis-result rows on 2026-12-15.")
    table([r for r in rows if r["source_group"] == "audit3_ledger"],
          "Audit3 ledger tested strategy cells",
          "The ledger's tested cells (verdict not INSUFFICIENT_N): n = %d of 384 cells in "
          "audit_dashboard/data/audit3_ledger.json, generated %s. DSR is dsr_local (excess) where present, else dsr (raw); N trials in brackets. "
          "No cell is PROVEN." % (counts["ledger_tested_cells"], L.get("generated_at")))

    # live-lab trials (dated snapshots): counted in the JSON but never rendered
    # here before - render them AND show the id and the collision/correction note.
    live_rows = [r for r in rows if r.get("source_group") == "live_lab"]
    if live_rows:
        md.append("## Live-lab trials (dated snapshot)")
        md.append("")
        md.append("Trials run by the live lab that the 2026-12-15 inputs do not carry, from the dated "
                  "snapshot(s) under `docs/trial_registry_inputs/live_lab_trials_*.json`. `id` is the "
                  "live-lab hypothesis id; `note` records id collisions and corrections. "
                  "Raw source verdict is kept; the canonical verdict maps FAIL -> NOT_PROVEN.")
        md.append("")
        md.append("| id | agent | hypothesis | family | N | DSR | verdict | source | note |")
        md.append("|---|---|---|---|---|---|---|---|---|")
        for r in live_rows:
            md.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                esc(r.get("hypothesis_id") or ""), esc(r["agent"]), esc(r["hypothesis"]),
                esc(r["family"]), esc(r["n"]), esc(r["dsr"]), esc(r["verdict"]),
                esc(r["source"]), esc(r.get("note") or "")))
        md.append("")

    # edge rounds family aggregate: computed and validated in load_rows (nothing is
    # written before every input has been read), rendered here.
    fam = stale_info["fam"]
    edge_trials_deduped = stale_info["edge_trials_deduped"]
    md.append("## Edge-harness rounds (hash-chained trial registry)")
    md.append("")
    md.append("Snapshot of antigravity_review_Nov192026 `docs/trial_registry.jsonl` (%d rows, %d families, "
              "chain_valid=%s, trials_reported=%s). `trials_reported` is ROUND-LEVEL, not a trial count: "
              "the summary adds up each family's cumulative counter once per family-round. The latest "
              "snapshot per family carries %d trials in total. One family per row below; the full "
              "per-variant rows are in `docs/TRIAL_REGISTRY.json` (source group `edge_rounds`). Verdict "
              "column counts use the canonical taxonomy (source words: KILL, UNPROVEN, NOT_RUN)." % (
                  ES.get("rows", len(fam)), len(fam), ES.get("chain_valid"), ES.get("trials_reported"),
                  edge_trials_deduped))
    md.append("")
    md.append("| family | variants | rounds | N (latest trials_total) | verdicts | first/last date |")
    md.append("|---|---:|---:|---:|---|---|")
    for fname in sorted(fam):
        f = fam[fname]
        vtxt = ", ".join("%s %d" % (k, v) for k, v in sorted(f["verdicts"].items()))
        md.append("| %s | %d | %d | %d | %s | %s |" % (
            esc(fname), len(f["variants"]), len(f["rounds"]), f["trials"], esc(vtxt), esc(f["date"])))
    md.append("")
    md.append("## Notes and limits")
    md.append("")
    md.append("- The edge-harness registry records no DSR column, so its DSR cells read `n/a`.")
    md.append("- audit3 ledger cells and agent-tab rows overlap in the underlying picks; this registry "
              "counts hypotheses once per source row and does not attempt to de-duplicate hypotheses "
              "described in both places.")
    if stale_info["missing_counter"]:
        md.append("- Edge family N with a missing counter (warn only): %s. The last known cumulative "
                  "value is kept; a family with no earlier counter stays 0." % ", ".join(
                      "%s (%d snapshot(s), N %d)" % (k, len(set(v)), fam[k]["trials"])
                      for k, v in sorted(stale_info["missing_counter"].items(), key=lambda kv: str(kv[0]))))
    stale_dates = [d for _, d, _ in stale_live_lab]
    md.append("- Staleness (warn only): the edge-harness snapshot's newest round ts is %s (max trials_total %d); "
              "%s. Nothing is dropped and the build does not fail." % (
                  stale_info["edge_ts"], stale_info["edge_max"],
                  ("%d live-lab row(s) in %d snapshot(s) (as_of %s..%s) are dated later and are not in "
                   "the edge-round multiplicity denominator" % (
                       counts["stale_live_lab_rows"], len(stale_live_lab),
                       min(stale_dates), max(stale_dates)))
                  if stale_dates else
                  "no live-lab snapshot is dated later than it"))
    md.append("- Rebuild: `python tools/trial_registry_build.py`.")
    md.append("")
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(md))
    print("wrote docs/TRIAL_REGISTRY.json (%d rows) and docs/TRIAL_REGISTRY.md" % len(rows))
    print("counts:", counts, "verdicts:", dict(by_verdict))
    return 0


if __name__ == "__main__":
    sys.exit(main())
