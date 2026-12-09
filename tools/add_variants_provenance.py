#!/usr/bin/env python3
"""Stamp selection provenance (variants_tried) on an already-published hub.

Why a tool instead of a regen: the field is computed by ``tools/strategy_hub.py``
and this tool imports that implementation, so there is exactly ONE definition of
"declared" / "inferred" / "unknown". A full regen on a host missing the gitignored
inputs (``docs/strategy_hub/pbo_cscv.json``, the SPY/TLT/GLD panels, the canonical
ledger) demotes every CANDIDATE and re-blocks rows whose entry price reconciles
against a local cache - that is a DIFFERENT board, not this change. The stamp is
additive: every pre-existing key is asserted byte-identical before the write, so
published verdicts are untouched and the rows gain only the provenance fields.

What it writes, per row:
    variants_tried         int, or null when nothing attests a count (never 1)
    variants_tried_source  "declared" | "inferred" | "unknown"
    variants_tried_note    the provenance sentence, naming the file it came from

and at the top level:
    variants_tried_summary distribution, N, attested share of N, rule

On the page it inserts the attested-share clause immediately before the
"Population pin" sentence, from ``variants_attested_clause()`` - the same function
render() uses, so a later regen reproduces the text instead of dropping it.

usage:
  python tools/add_variants_provenance.py \
      --hub docs/strategy_hub/strategies_hub.json \
      --html docs/strategy_hub/strategies.html \
      --submissions docs/strategy_hub/submissions [--dry-run]
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
<<<<<<< HEAD
<<<<<<< HEAD
from datetime import datetime, timezone
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
from datetime import datetime, timezone
>>>>>>> origin/main

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)

import strategy_hub as sh  # noqa: E402

STAMPED = ("variants_tried", "variants_tried_source", "variants_tried_note")
ANCHOR = "<br><b>Population pin.</b>"
MARKER = "<b>Trial-count provenance.</b>"


def _load(path):
    with open(path, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    return raw, json.loads(raw)


def _flatten_diff(before, after, path=""):
    """Every (path, old, new) where a pre-existing value changed. Added keys are
    reported separately by the caller; this catches silent mutation."""
    out = []
    if type(before) is not type(after):
        return [(path, before, after)]
    if isinstance(before, dict):
        for k in before:
            if k not in after:
                out.append((path + "/" + str(k), before[k], "<deleted>"))
            else:
                out.extend(_flatten_diff(before[k], after[k], path + "/" + str(k)))
    elif isinstance(before, list):
        if len(before) != len(after):
            out.append((path, "list len %d" % len(before), "list len %d" % len(after)))
        else:
            for i, (b, a) in enumerate(zip(before, after)):
                out.extend(_flatten_diff(b, a, path + "[%d]" % i))
    elif before != after:
        out.append((path, before, after))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", required=True, help="published strategies_hub.json")
    ap.add_argument("--html", help="published strategies.html to stamp the clause into")
    ap.add_argument("--submissions", default=None,
                    help="submissions dir (default: <repo>/docs/strategy_hub/submissions)")
    ap.add_argument("--prereg", default=None, help="prereg_forward.json")
    ap.add_argument("--variations", default=None, help="variations.json")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    raw, data = _load(a.hub)
    before = copy.deepcopy(data)
    rows = data.get("strategies") or []
    if not rows:
        print("FAILED: %s has no strategies" % a.hub)
        return 2

    index, lab_families, inputs = sh._variants_index(
        a.submissions, a.prereg, a.variations)
    sh.apply_variants_provenance(rows, index=index, lab_families=lab_families)
    summary = sh.variants_summary(rows)
    summary["inputs"] = inputs
    data["variants_tried_summary"] = summary

    # 1) every row carries both fields, none defaulted to 1
    missing = [r.get("id") for r in rows
               if "variants_tried" not in r or "variants_tried_source" not in r]
    bad_src = [r.get("id") for r in rows
               if r.get("variants_tried_source") not in sh.VARIANTS_SOURCES]
    one_defaulted = [r.get("id") for r in rows
                     if r.get("variants_tried") == 1
                     and r.get("variants_tried_source") == "unknown"]
    if missing or bad_src or one_defaulted:
        print("FAILED rows: missing=%s bad_source=%s one_defaulted=%s"
              % (missing[:5], bad_src[:5], one_defaulted[:5]))
        return 2

    # 2) additive only: no pre-existing value may move
    drift = [d for d in _flatten_diff(before, data)
             if not d[0].startswith("/variants_tried_summary")]
    drift = [d for d in drift
             if not any(d[0].endswith("/" + k) for k in STAMPED)]
    if drift:
        print("FAILED: %d pre-existing value(s) would change, e.g. %s"
              % (len(drift), drift[:3]))
        return 2

    print("rows=%d N=%d attested_rows_with_trades=%d share_of_N=%.2f%% "
          "distribution=%s attested_sum=%d"
          % (summary["rows"], summary["N"], summary["attested_rows_with_trades"],
             summary["attested_share_of_N_pct"], summary["distribution"],
             summary["variants_attested_sum"]))
    for r in rows:
        if r["variants_tried_source"] != "unknown":
            print("  %-32s %-8s variants_tried=%-6s %s"
                  % (r.get("id"), r["variants_tried_source"],
                     r["variants_tried"], r.get("variants_tried_note")))

    html = None
    if a.html:
        with open(a.html, encoding="utf-8", newline="") as fh:
            html = fh.read()
        if MARKER in html:
            print("html: clause already present, leaving the page alone")
        elif html.count(ANCHOR) != 1:
            print("FAILED: page anchor %r occurs %d times; refusing to guess"
                  % (ANCHOR, html.count(ANCHOR)))
            return 2
        else:
            html = html.replace(ANCHOR,
                                sh.variants_attested_clause(summary) + ANCHOR, 1)
            print("html: clause inserted before the population-pin sentence")

    if a.dry_run:
        print("dry run: nothing written")
        return 0

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    # This tool REWRITES the published hub but preserves generated_at verbatim -
    # the additive check above requires that. So the file's commit time and its
    # generated_at diverge by however long the scan-plus-stamp pipeline took, and
    # nothing recorded when the artifact itself was written: a hub committed three
    # hours after its scan was indistinguishable from one committed at scan time.
    # Stamped AFTER the additive check, so the check never sees it.
    data["provenance_stamped_at"] = datetime.now(timezone.utc).isoformat()

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    crlf = "\r\n" in raw
    out = json.dumps(data, indent=2, ensure_ascii=False)
    if crlf:
        out = out.replace("\n", "\r\n")
    tmp = a.hub + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(out)
    os.replace(tmp, a.hub)
    print("wrote %s (%d bytes, %s)" % (a.hub, len(out), "CRLF" if crlf else "LF"))

    if html is not None:
        with open(a.html, "w", encoding="utf-8", newline="") as fh:
            fh.write(html)
        print("wrote %s (%d bytes)" % (a.html, len(html)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
