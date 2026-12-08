#!/usr/bin/env python3
"""Fail a publish when a class baseline was substituted instead of measured.

Reads ONLY the published artifact, so it runs where the panels do not exist (CI,
the Pages mirror). On 2026-12-08 a regen on a panel-less host retagged 223 rows
"<CLASS> buy-and-hold unavailable - SPY used" and flipped 46 verdicts; the
fallback was visible in text but unqualified in the ranking. This gate makes that
artifact unpublishable.

  python3 tools/check_class_benchmarks.py                     # verify the hub
  python3 tools/check_class_benchmarks.py --hub other.json    # verify a mirror
  python3 tools/check_class_benchmarks.py --check-panels      # + panels on disk
  python3 tools/check_class_benchmarks.py --json              # machine-readable

Exit 0 = every benchmarked row names a series belonging to its own asset class,
or its class has no buy-and-hold series and the verdict is suppressed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
MAP = os.path.join(ROOT, "tools", "class_benchmarks.json")


def load_map(path=MAP):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    classes = {c: (v["series"], v["label"]) for c, v in doc["classes"].items()}
    no_class = {c: v["reason"] for c, v in doc.get("no_class_benchmark", {}).items()}
    return classes, no_class


def check(payload, classes, no_class, root=None):
    """Return (errors, warnings, summary). errors make the gate exit non-zero."""
    errors, warnings = [], []
    rows = payload.get("strategies")
    if not isinstance(rows, list) or not rows:
        return (["artifact has no 'strategies' array - wrong file?"], warnings, {})
    block = payload.get("class_benchmarks")
    if not isinstance(block, dict) or not block:
        errors.append("artifact has no 'class_benchmarks' block (series id + window "
                      "per class); a verdict cannot be re-derived from a published state")
        block = {}
    seen_classes = sorted({str(r.get("asset_class") or "").upper() for r in rows})
    for cls in seen_classes:
        if cls not in classes and cls not in no_class:
            warnings.append("%s rows have no declared class benchmark and no declared "
                            "absence - add the class to tools/class_benchmarks.json" % cls)
    for cls, (series, label) in classes.items():
        rec = block.get(cls) or {}
        if not rec:
            errors.append("class_benchmarks has no entry for %s (expected series %s)"
                          % (cls, series))
        else:
            if rec.get("series") != series:
                errors.append("class_benchmarks[%s].series=%r, map says %r"
                              % (cls, rec.get("series"), series))
            if not (rec.get("window") or (rec.get("series_start") and rec.get("series_end"))):
                errors.append("class_benchmarks[%s] publishes no window/series span" % cls)
            if root and rec.get("published_panel"):
                # Only verify the file when the caller names the tree that should
                # hold it: a hub checked out elsewhere (a mirror, a downloaded copy)
                # must not raise phantom "missing panel" warnings.
                if not os.path.exists(os.path.join(root, rec["published_panel"])):
                    errors.append("class_benchmarks[%s].published_panel %s is missing "
                                  "from %s" % (cls, rec["published_panel"], root))
    counts = {}
    for r in rows:
        cls = str(r.get("asset_class") or "").upper()
        b = r.get("benchmark") or {}
        if not b:
            continue
        rid = r.get("id")
        label = str(b.get("benchmark") or "")
        low = label.lower()
        counts[cls] = counts.get(cls, 0) + 1
        if cls in classes:
            series = classes[cls][0]
            if "unavailable" in low or "spy used" in low:
                errors.append("%s (%s): benchmark is the fallback string %r"
                              % (rid, cls, label))
            if b.get("verdict") is None:
                errors.append("%s (%s): class panel %s exists but the verdict is "
                              "suppressed (%s)"
                              % (rid, cls, series, b.get("bench_suppressed")
                                 or "no reason stamped"))
            elif b.get("bench_series") != series:
                errors.append("%s (%s): benchmarked against %r, class series is %r"
                              % (rid, cls, b.get("bench_series"), series))
        elif cls in no_class:
            if b.get("verdict") is not None:
                errors.append("%s (%s): class has no buy-and-hold series (%s) but the "
                              "row publishes verdict %r against %r"
                              % (rid, cls, no_class[cls], b.get("verdict"),
                                 b.get("bench_series")))
            elif b.get("bench_series") is not None:
                errors.append("%s (%s): suppressed verdict still names series %r"
                              % (rid, cls, b.get("bench_series")))
        else:
            if b.get("verdict") is not None:
                errors.append("%s (%s): verdict published for an undeclared class "
                              "benchmark (series %r)" % (rid, cls, b.get("bench_series")))
    summary = {"rows": len(rows), "benchmarked_rows": sum(counts.values()),
               "per_class": counts,
               "class_benchmarks": {c: (block.get(c) or {}).get("series")
                                    for c in seen_classes}}
    return errors, warnings, summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", default=DEFAULT_HUB)
    ap.add_argument("--map", default=MAP)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check-panels", action="store_true",
                    help="also require every class_benchmarks[].published_panel file to "
                         "exist under the repo root this tool lives in")
    a = ap.parse_args()
    classes, no_class = load_map(a.map)
    with open(a.hub, encoding="utf-8") as fh:
        payload = json.load(fh)
    errors, warnings, summary = check(payload, classes, no_class,
                                      root=ROOT if a.check_panels else None)
    if a.json:
        print(json.dumps({"ok": not errors, "errors": errors, "warnings": warnings,
                          "summary": summary}, indent=2))
    else:
        for w in warnings:
            print("WARN", w)
        for e in errors:
            print("ERROR", e)
        print("class benchmark gate: %d row(s) benchmarked, %d class panel(s), "
              "%d error(s), %d warning(s)"
              % (summary.get("benchmarked_rows", 0), len(classes),
                 len(errors), len(warnings)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
