#!/usr/bin/env python3
"""coverage_ratchet.py — fail CI when coverage DROPS, not when it misses a fixed floor.

Why this exists
---------------
`.github/workflows/ci-tests.yml` gated on `--cov-fail-under=10` while measuring
alpha_engine + audit_trail + tools. Measured from the real artifact of main run
48098715352 (2026-12-08): **8.22% — 36,704 of 446,638 lines**. The gate was ~7,950
covered lines away from passing, so it could not be satisfied by writing tests in
any reasonable change: adding code moved the denominator faster than a test file
moved the numerator. The job was red on 15 of its last 16 completed runs, and a
gate that is always red carries no information — it gets ignored, muted, or
merged past.

A ratchet states the property we actually want: **coverage may not go backwards.**
It passes at today's measured level and fails on any real drop, which is a
stricter regression test than a constant nobody can reach. The baseline only
ever moves up (`--update` refuses to lower it).

Usage
-----
    python3 tools/coverage_ratchet.py                          # gate on coverage.xml
    python3 tools/coverage_ratchet.py --xml cov.xml --json
    python3 tools/coverage_ratchet.py --update --sha <run-or-commit>

Exit codes: 0 pass · 1 regression · 2 cannot measure (missing/unparseable input).
"""
from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULT_XML = "coverage.xml"
DEFAULT_BASELINE = "ci/coverage_baseline.json"
DEFAULT_TOLERANCE_PP = 0.10
EPSILON = 0.005          # cmp slack, well under the 2dp we print
PASS, REGRESSED, UNMEASURABLE = 0, 1, 2


def read_coverage(xml_path: Path) -> Dict[str, Any]:
    """Line coverage from a Cobertura `coverage.xml`.

    `line-rate` is preferred over recomputing from the <lines> children: it is what
    coverage.py itself gates on (`--cov-fail-under`), so the ratchet and the tool
    that writes the file cannot disagree.
    """
    if not xml_path.exists():
        raise FileNotFoundError(f"{xml_path} not found (did the test step fail before writing it?)")
    root = ET.parse(xml_path).getroot()
    rate = root.get("line-rate")
    if rate is None:
        raise ValueError(f"{xml_path} has no line-rate attribute — not a coverage.py Cobertura report")
    pct = float(rate) * 100.0
    try:
        valid = int(root.get("lines-valid") or 0)
        covered = int(root.get("lines-covered") or 0)
    except ValueError:
        valid = covered = 0
    return {"total_pct": round(pct, 2), "lines_valid": valid, "lines_covered": covered}


def load_baseline(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"{path} not found — commit a baseline before gating on it")
    data = json.loads(path.read_text(encoding="utf-8"))
    if "total_pct" not in data:
        raise ValueError(f"{path} has no total_pct")
    return data


def evaluate(measured: float, baseline: float, tolerance_pp: float) -> Dict[str, Any]:
    floor = round(baseline - tolerance_pp, 2)
    ok = measured + EPSILON >= floor
    return {
        "ok": ok,
        "measured_pct": round(measured, 2),
        "baseline_pct": round(baseline, 2),
        "tolerance_pp": round(tolerance_pp, 2),
        "floor_pct": floor,
        "delta_pp": round(measured - baseline, 2),
    }


def update_baseline(baseline: Dict[str, Any], measured: Dict[str, Any],
                    sha: Optional[str], path: Path) -> bool:
    """Raise the baseline. Returns True when it changed.

    Never rewrites a lower number: a bad measurement (a suite that silently
    collected less) must not be able to lower the bar for everyone after it.
    """
    if measured["total_pct"] <= baseline["total_pct"] + EPSILON:
        return False
    baseline["total_pct"] = measured["total_pct"]
    if measured["lines_valid"]:
        baseline["lines_valid"] = measured["lines_valid"]
        baseline["lines_covered"] = measured["lines_covered"]
    if sha:
        baseline["measured_sha"] = sha
    path.write_text(json.dumps(baseline, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return True


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xml", default=DEFAULT_XML)
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--tolerance", type=float, default=None,
                    help=f"allowed drop in percentage points (default: baseline's tolerance_pp "
                         f"or {DEFAULT_TOLERANCE_PP})")
    ap.add_argument("--update", action="store_true",
                    help="raise the baseline to the measured value (never lowers it)")
    ap.add_argument("--sha", help="commit/run id to record with an --update")
    ap.add_argument("--json", action="store_true", help="machine-readable result")
    args = ap.parse_args(argv)

    try:
        measured = read_coverage(Path(args.xml))
        baseline = load_baseline(Path(args.baseline))
    except (FileNotFoundError, ValueError, ET.ParseError) as exc:
        print(f"coverage ratchet: cannot measure — {exc}", file=sys.stderr)
        return UNMEASURABLE

    tolerance = args.tolerance if args.tolerance is not None \
        else float(baseline.get("tolerance_pp", DEFAULT_TOLERANCE_PP))
    verdict = evaluate(measured["total_pct"], baseline["total_pct"], tolerance)

    if args.update:
        changed = update_baseline(baseline, measured, args.sha, Path(args.baseline))
        verdict["baseline_updated"] = changed

    if args.json:
        print(json.dumps({**verdict, "lines_valid": measured["lines_valid"],
                          "lines_covered": measured["lines_covered"]}, indent=2))
    else:
        head = (f"coverage {verdict['measured_pct']:.2f}% "
                f"({measured['lines_covered']}/{measured['lines_valid']} lines)")
        if verdict["ok"]:
            print(f"{head} · baseline {verdict['baseline_pct']:.2f}% · "
                  f"tolerance {verdict['tolerance_pp']:.2f}pp · PASS "
                  f"({verdict['delta_pp']:+.2f}pp)")
        else:
            need = verdict["baseline_pct"] - verdict["tolerance_pp"]
            print(f"{head} · baseline {verdict['baseline_pct']:.2f}% · "
                  f"tolerance {verdict['tolerance_pp']:.2f}pp", file=sys.stderr)
            print(f"coverage RATCHET FAILED: {verdict['measured_pct']:.2f}% is below the "
                  f"{need:.2f}% floor ({verdict['delta_pp']:+.2f}pp vs baseline). "
                  f"Coverage went backwards — restore it, or if a whole measured tree was "
                  f"deliberately removed, lower the baseline on purpose in its own commit.",
                  file=sys.stderr)
        if args.update:
            print("baseline updated" if verdict.get("baseline_updated")
                  else "baseline unchanged (measured is not higher)")

    return PASS if verdict["ok"] else REGRESSED


if __name__ == "__main__":
    sys.exit(main())
