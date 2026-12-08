#!/usr/bin/env python3
"""Fail when a workflow branches on a `github.event.schedule` value it never receives.

The defect class
----------------
`github.event.schedule` is the cron string that fired, exactly as written in the
workflow. A guard such as

    if: github.event.schedule == '0 14 * * 0'

only runs for that one literal. Six production workflows had their crons shifted off
minute 0 (to dodge top-of-hour congestion) while the guards kept expecting minute 0,
so the guarded job - in four cases the Sunday run - never executed again. The runs
stayed green: a skipped job is not a failed job.

What this checks
----------------
For every `.github/workflows/*.yml`:

* `github.event.schedule == 'X'` / `!= 'X'`  - X must be one of the file's `cron:` entries
* `[ "${{ github.event.schedule }}" = "X" ]` - same rule for the shell form
* `contains(github.event.schedule, 'X')`     - X must be a substring of a cron entry
  (that form is a partial match, so the whole-string rule does not apply)

Both comparison spellings matter: the shell `= "..."` form is how two of the six
guards were written, and a `==`-only pattern misses them.

Usage:
    python3 scripts/schedule_guard_lint.py [--root .] [--json]
Exit code 1 when any guard literal cannot be matched by the workflow's own crons.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
from dataclasses import dataclass

CRON_RE = re.compile(r"""cron:\s*['"]([^'"]+)['"]""")
# After a `github.event.schedule` reference the comparison may be wrapped in the
# expression delimiters: direct (`schedule == 'X'`) or inside an interpolated shell
# string (`[ "${{ github.event.schedule }}" = "X" ]`). Consume the optional `}}` and
# quote, then the operator, then the literal. Both quote styles, both spellings.
COMPARE_TAIL_RE = re.compile(
    r"""\s*(?:\}\})?\s*['"]?\s*(?<![=!<>])(==|!=|=)\s*['"]([^'"]+)['"]"""
)
REF = "github.event.schedule"
# contains(github.event.schedule || '', '0 6 * * 0')
CONTAINS_RE = re.compile(
    r"""contains\(\s*github\.event\.schedule\s*(?:\|\|\s*['"]{2}\s*)?,\s*['"]([^'"]+)['"]\s*\)"""
)


@dataclass(frozen=True)
class Guard:
    path: str
    line: int
    literal: str
    kind: str  # "exact" | "contains"

    def matches(self, crons: list[str]) -> bool:
        lit = " ".join(self.literal.split())
        if self.kind == "contains":
            return any(lit in c for c in crons)
        return lit in crons


def scan_text(path: str, text: str) -> list[Guard]:
    guards: list[Guard] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.lstrip()
        if line.startswith("#"):
            continue
        seen: set[str] = set()
        start = 0
        while True:
            pos = line.find(REF, start)
            if pos < 0:
                break
            start = pos + len(REF)
            m = COMPARE_TAIL_RE.match(line, start)
            if m and m.group(2) not in seen:
                guards.append(Guard(path, lineno, m.group(2), "exact"))
                seen.add(m.group(2))
        for m in CONTAINS_RE.finditer(line):
            if m.group(1) not in seen:
                guards.append(Guard(path, lineno, m.group(1), "contains"))
    return guards


def cron_list(text: str) -> list[str]:
    crons: list[str] = []
    for raw in text.splitlines():
        line = raw.lstrip()
        if line.startswith("#"):  # a commented-out cron is not a schedule
            continue
        for m in CRON_RE.finditer(line):
            expr = " ".join(m.group(1).split())
            if expr not in crons:
                crons.append(expr)
    return crons


def audit_file(path: str) -> tuple[list[str], list[Guard], list[Guard]]:
    text = open(path, encoding="utf-8", errors="replace").read()
    crons = cron_list(text)
    guards = scan_text(path, text)
    dead = [g for g in guards if not g.matches(crons)]
    return crons, guards, dead


def audit_root(root: str) -> dict:
    wfdir = os.path.join(root, ".github", "workflows")
    findings = []
    files = sorted(glob.glob(os.path.join(wfdir, "*.yml")))
    for path in files:
        crons, guards, dead = audit_file(path)
        for g in dead:
            findings.append(
                {
                    "workflow": os.path.relpath(path, root).replace(os.sep, "/"),
                    "line": g.line,
                    "guard": g.literal,
                    "kind": g.kind,
                    "crons": crons,
                }
            )
    return {"workflows_scanned": len(files), "findings": findings}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repository root (default: .)")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    args = ap.parse_args(argv)

    report = audit_root(os.path.abspath(args.root))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"schedule guards: {report['workflows_scanned']} workflows scanned, "
            f"{len(report['findings'])} dead"
        )
        for f in report["findings"]:
            rule = "not a cron" if f["kind"] == "exact" else "not a substring of any cron"
            print(f"::error file={f['workflow']},line={f['line']}::guard {f['guard']!r} is {rule} (crons: {f['crons']})")
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
