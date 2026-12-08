#!/usr/bin/env python3
"""Fail when a workflow branches on a schedule value it never receives.

The defect class
----------------
GitHub gives a workflow two ways to ask "which schedule fired?":

1. the raw string - ``github.event.schedule == '0 14 * * 0'``
2. the parsed fields - ``needs.schedule-fields.outputs.hour == '14'``

Both can name a firing that never happens. The raw form broke when crons were
shifted off minute 0 (the guard kept expecting minute 0) and the parsed form
breaks when a guard tests a field value the workflow's crons never produce (for
example ``hour == '3'`` while every cron fires at 9 or 14). A skipped job is not
a failed job, so the run stays green and nobody notices.

What this checks
----------------
Event-schedule form, per workflow:

* ``github.event.schedule == 'X'`` / ``!= 'X'`` / shell ``= "X"`` - X must be one
  of the file's ``on.schedule.cron`` entries
* ``contains(github.event.schedule, 'X')`` - X must be a substring of a cron

Parsed-field form, per ``needs.<job>.outputs.<field>`` comparison:

* the field must be one of the outputs the resolver publishes, and the producing
  job must be a call to ``_schedule-fields.yml`` fed ``github.event.schedule`` -
  otherwise the comparison is unresolvable and fails
* a comparison on any *other* field name of a job that calls the resolver is a
  finding (a typo such as ``outputs.hours``), never an "other job-output"
  comparison; genuinely foreign outputs (``needs.gate.outputs.run`` on a job
  that does not call the resolver) stay in that bucket
* at least one cron of the *calling* workflow must resolve to the compared value
  (for ``hour``/``dow``/... that is the raw cron fragment, exactly what the
  resolver hands the guard at run time)
* guards joined by ``&&`` in the same ``||`` alternative must be satisfied by the
  *same* cron - ``dow == '0' && hour == '8'`` is dead when no cron fires on
  Sunday at 08:00 even though each half matches some cron
* ``!=`` is satisfiable when at least one cron makes it true

Vacuity is impossible by construction: the number of comparisons this scanner
finds must equal a separate character-walk census of
``needs.<job>.outputs.<field>`` followed by a comparison operator. A scanner that
sees nothing fails the census check instead of reporting "zero findings", and the
per-workflow counts are printed so "0 findings" can never again read as "0 checks".

Usage:
    python3 scripts/schedule_guard_lint.py [--root .] [--json]
Exit code 1 when any guard literal cannot be matched by the workflow's own crons,
when a parsed-field guard is unsatisfiable, or when the scanner and the census
disagree about how many comparisons exist.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
from dataclasses import dataclass

try:  # imported both as `schedule_guard_lint` (tests) and as a script (CI)
    from schedule_fields import parse_cron
except ImportError:  # pragma: no cover - only when run from another cwd
    import sys

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from schedule_fields import parse_cron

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

# The outputs `_schedule-fields.yml` publishes. A `needs.<job>.outputs.<field>`
# comparison on one of these is a schedule guard and must be resolvable.
SCHEDULE_OUTPUTS = frozenset(
    "minute hour dom month dow is_sunday is_weekend is_weekday slot valid".split()
)

OUTPUT_REF_RE = re.compile(r"needs\.([A-Za-z0-9_.-]+)\.outputs\.([A-Za-z0-9_-]+)")
# `>` and `<` are deliberately absent: a step that echoes an output into
# `>> $GITHUB_STEP_SUMMARY` would otherwise read as a comparison.
OUTPUT_COMPARE_RE = re.compile(
    r"""\s*(?:\}\})?\s*['"]?\s*(?<![=!<>])(==|!=|>=|<=|=)\s*['"]?([^'"\s}]+)['"]?"""
)

JOBS_HEADER_RE = re.compile(r"^jobs:\s*$")
JOB_ID_RE = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
ALT_SPLIT_RE = re.compile(r"\|\|")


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


@dataclass(frozen=True)
class FieldGuard:
    """One `needs.<job>.outputs.<field> <op> <value>` comparison."""

    path: str
    line: int
    job: str
    field: str
    op: str
    value: str
    offset: int  # char offset of the `needs.` reference within its line
    text_line: str

    @property
    def literal(self) -> str:
        return self.value

    @property
    def is_schedule_field(self) -> bool:
        return self.field in SCHEDULE_OUTPUTS


def scan_text(path: str, text: str) -> list[Guard]:
    """Every `github.event.schedule` comparison in `text`."""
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
                seen.add(m.group(1))
    return guards


def scan_output_guards(path: str, text: str) -> list[FieldGuard]:
    """Every `needs.<job>.outputs.<field> <op> <value>` comparison in `text`."""
    guards: list[FieldGuard] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        if raw.lstrip().startswith("#"):
            continue
        for m in OUTPUT_REF_RE.finditer(raw):
            cm = OUTPUT_COMPARE_RE.match(raw, m.end())
            if not cm:
                continue
            guards.append(
                FieldGuard(path, lineno, m.group(1), m.group(2), cm.group(1), cm.group(2), m.start(), raw)
            )
    return guards


def _operator_after(text: str, idx: int) -> str | None:
    """The comparison operator first seen after `idx`, ignoring `}}` and quotes.

    Deliberately a character walk, not a regex: it is the independent census that
    proves `scan_output_guards` did not silently skip a spelling.
    """
    i, n = idx, len(text)
    while i < n and text[i] in " \t}'\"":
        i += 1
    if i >= n:
        return None
    for op in ("==", "!=", ">=", "<="):
        if text.startswith(op, i):
            return op
    if text[i] == "=":
        return "="
    return None


def census_comparisons(text: str) -> list[tuple[int, str, str, str]]:
    """Independent count of parsed-field comparisons: `(line, job, field, op)`.

    Any `needs.<job>.outputs.<field>` followed by a comparison operator counts,
    whatever the spelling; interpolations (`${{ ...outputs.hour }}` alone) do not.
    """
    out: list[tuple[int, str, str, str]] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        if raw.lstrip().startswith("#"):
            continue
        for m in OUTPUT_REF_RE.finditer(raw):
            op = _operator_after(raw, m.end())
            if op:
                out.append((lineno, m.group(1), m.group(2), op))
    return out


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


def schedule_block_crons(text: str) -> list[str]:
    """`cron:` entries declared under the workflow's own `on.schedule` trigger.

    Falls back to every uncommented `cron:` in the file when the block cannot be
    read structurally (exotic YAML), so no schedule silently looks cron-less.
    """
    crons: list[str] = []
    in_on = False
    in_schedule = False
    schedule_indent = -1
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        stripped = raw.strip()
        if indent == 0:
            in_on = stripped.startswith("on:")
            in_schedule = False
            continue
        if not in_on:
            continue
        if not in_schedule:
            if stripped.startswith("schedule:"):
                in_schedule = True
                schedule_indent = indent
            continue
        if indent <= schedule_indent and not stripped.startswith("- "):
            in_schedule = False
            continue
        m = CRON_RE.search(raw)
        if m:
            expr = " ".join(m.group(1).split())
            if expr not in crons:
                crons.append(expr)
    return crons or cron_list(text)


def job_blocks(text: str) -> dict[str, list[str]]:
    """Map job id -> the raw lines of its body (2-space indented keys under jobs:)."""
    blocks: dict[str, list[str]] = {}
    in_jobs = False
    current: str | None = None
    for raw in text.splitlines():
        if JOBS_HEADER_RE.match(raw):
            in_jobs = True
            current = None
            continue
        if not in_jobs:
            continue
        if raw and not raw[0].isspace():
            if raw.lstrip().startswith("#"):
                continue
            in_jobs = False
            current = None
            continue
        m = JOB_ID_RE.match(raw)
        if m:
            current = m.group(1)
            blocks[current] = []
            continue
        if current is not None and raw.strip():
            blocks[current].append(raw)
    return blocks


def resolve_producer(text: str, job: str, blocks: dict[str, list[str]] | None = None) -> tuple[list[str] | None, str]:
    """The crons that feed `needs.<job>.outputs.<field>`, or (None, why it cannot).

    The parsed fields come from `_schedule-fields.yml`, which parses the value of
    `github.event.schedule` - so the crons to check against are the *calling*
    workflow's own `on.schedule` entries.
    """
    blocks = job_blocks(text) if blocks is None else blocks
    body = blocks.get(job)
    if body is None:
        return None, f"job {job!r} is not declared in this workflow"
    joined = "\n".join(body)
    if "_schedule-fields.yml" not in joined:
        return None, f"job {job!r} does not call _schedule-fields.yml, so its outputs are not parsed schedule fields"
    if "github.event.schedule" not in joined:
        return None, f"job {job!r} is not fed github.event.schedule"
    crons = schedule_block_crons(text)
    if not crons:
        return None, f"job {job!r} reads parsed fields but the workflow declares no on.schedule cron"
    return crons, ""


def field_value(cron: str, field: str) -> str | None:
    return parse_cron(cron).get(field)


def compare(op: str, actual: str | None, want: str) -> bool | None:
    """Three-valued: True, False, or None when the comparison cannot be evaluated."""
    if actual is None:
        return None
    if op in ("==", "="):
        return actual == want
    if op == "!=":
        return actual != want
    try:
        a, w = int(actual), int(want)
    except (TypeError, ValueError):
        return None
    if op == ">":
        return a > w
    if op == "<":
        return a < w
    if op == ">=":
        return a >= w
    if op == "<=":
        return a <= w
    return None


def guard_holds(guard: FieldGuard, cron: str) -> bool | None:
    return compare(guard.op, field_value(cron, guard.field), guard.value)


def guard_satisfiable(guard: FieldGuard, crons: list[str]) -> bool:
    """True when at least one declared cron makes the comparison true."""
    return any(guard_holds(guard, c) is True for c in crons)


def _alternative_spans(line: str) -> list[tuple[int, int]]:
    cuts = [m.start() for m in ALT_SPLIT_RE.finditer(line)]
    spans, start = [], 0
    for cut in cuts:
        spans.append((start, cut))
        start = cut + 2
    spans.append((start, len(line)))
    return spans


def conjunction_groups(guards: list[FieldGuard], line: str) -> list[list[FieldGuard]]:
    """Guards that must be true *together*: >=2 in one non-negated `||` branch.

    A negated group (`!(dow == '0' && hour == '14')`) is left alone: it is true for
    every run the inner conjunction excludes, so the inner pair being unsatisfiable
    makes the guard always-true rather than dead.
    """
    groups: list[list[FieldGuard]] = []
    for start, end in _alternative_spans(line):
        in_span = [g for g in guards if start <= g.offset < end]
        if len(in_span) < 2:
            continue
        branch = line[start:end]
        first = in_span[0].offset - start
        if "!(" in branch[:first]:
            continue
        groups.append(in_span)
    return groups


def audit_text(path: str, text: str) -> dict:
    """Audit one workflow's text; returns crons, both guard families, findings, counts."""
    crons = schedule_block_crons(text)
    event_guards = scan_text(path, text)
    output_guards = scan_output_guards(path, text)
    census = census_comparisons(text)
    findings: list[dict] = []

    def add(kind: str, line: int, message: str, **extra) -> None:
        findings.append({"workflow": os.path.basename(path), "line": line, "kind": kind, "message": message, "crons": crons, **extra})

    for g in event_guards:
        if not g.matches(crons):
            rule = "not a cron" if g.kind == "exact" else "not a substring of any cron"
            add("event-schedule", g.line, f"guard {g.literal!r} is {rule}", guard=g.literal)

    # ---- anti-vacuity: the scanner must see every comparison the census sees ----
    if len(census) != len(output_guards):
        seen = {(g.line, g.job, g.field, g.op) for g in output_guards}
        missed = [c for c in census if c not in seen]
        phantom = sorted({(g.line, g.job, g.field, g.op) for g in output_guards} - set(census))
        add(
            "scanner-miss",
            0,
            f"scanner found {len(output_guards)} outputs comparisons but a character-walk census found "
            f"{len(census)} (missed: {missed}; not a comparison: {phantom})",
        )

    blocks = job_blocks(text)
    # A job calling `_schedule-fields.yml` runs no steps of its own, so the resolver's
    # outputs are all it has: any other field name on it is a typo, not a foreign output.
    resolver_jobs = {
        job for job, body in blocks.items() if any("_schedule-fields.yml" in line for line in body)
    }
    declared = ", ".join(sorted(SCHEDULE_OUTPUTS))
    unknown_field_guards: list[FieldGuard] = []
    producers: dict[str, tuple[list[str] | None, str]] = {}
    for g in output_guards:
        if not g.is_schedule_field:
            if g.job in resolver_jobs:
                unknown_field_guards.append(g)
                add(
                    "unknown-output-field",
                    g.line,
                    f"{g.job}.outputs.{g.field} {g.op} {g.value!r}: job {g.job!r} calls "
                    f"_schedule-fields.yml, so its outputs are [{declared}] - "
                    f"{g.field!r} is not one of them",
                    field=g.field,
                    compared=g.value,
                    op=g.op,
                    declared=sorted(SCHEDULE_OUTPUTS),
                )
            continue
        if g.job not in producers:
            producers[g.job] = resolve_producer(text, g.job, blocks)
        producer_crons, why = producers[g.job]
        label = f"{g.job}.outputs.{g.field} {g.op} {g.value!r}"
        if producer_crons is None:
            add("unresolved-producer", g.line, f"{label}: {why}", field=g.field, compared=g.value, op=g.op)
            continue
        values = [field_value(c, g.field) for c in producer_crons]
        holds = [guard_holds(g, c) for c in producer_crons]
        if all(h is None for h in holds):
            add(
                "unevaluable",
                g.line,
                f"{label}: cannot evaluate against parsed values {values}",
                field=g.field,
                compared=g.value,
                op=g.op,
            )
        elif not any(h is True for h in holds):
            add(
                "dead-parsed-field",
                g.line,
                f"{g.field} {g.op} {g.value!r} is satisfied by no declared cron "
                f"(crons checked: {producer_crons}; {g.field} values: {values})",
                field=g.field,
                compared=g.value,
                op=g.op,
            )

    # ---- conjunctions: one cron must satisfy every guard in the branch ----
    by_line: dict[int, list[FieldGuard]] = {}
    for g in output_guards:
        if g.is_schedule_field:
            by_line.setdefault(g.line, []).append(g)
    for line, line_guards in by_line.items():
        for group in conjunction_groups(line_guards, line_guards[0].text_line):
            if len({g.job for g in group}) != 1:
                continue
            producer_crons, why = producers.get(group[0].job, (None, "producer unresolved"))
            if producer_crons is None:
                continue  # already reported per guard
            if not any(all(guard_holds(g, c) is True for g in group) for c in producer_crons):
                desc = " && ".join(f"{g.field} {g.op} {g.value!r}" for g in group)
                add(
                    "dead-conjunction",
                    line,
                    f"no single cron satisfies {desc} (crons checked: {producer_crons})",
                    field=group[0].field,
                    compared=" && ".join(g.value for g in group),
                    op="&&",
                )

    schedule_guards = [g for g in output_guards if g.is_schedule_field]
    census_schedule = [c for c in census if c[2] in SCHEDULE_OUTPUTS]
    census_unknown = [c for c in census if c[2] not in SCHEDULE_OUTPUTS and c[1] in resolver_jobs]

    # A workflow that wires the resolver in and then branches on nothing is either
    # mid-refactor or lost its guard; both mean the parsed fields are decorative.
    resolver_line = next(
        (
            lineno
            for lineno, raw in enumerate(text.splitlines(), 1)
            if not raw.lstrip().startswith("#") and "uses: ./.github/workflows/_schedule-fields.yml" in raw
        ),
        0,
    )
    if resolver_line and not schedule_guards:
        add(
            "unused-resolver",
            resolver_line,
            "calls _schedule-fields.yml but no job branches on a parsed field - "
            "the scanner seeing nothing here is a finding, not a pass",
        )
    return {
        "crons": crons,
        "event_guards": event_guards,
        "output_guards": output_guards,
        "schedule_guards": schedule_guards,
        "census": census,
        "census_schedule": census_schedule,
        "census_unknown": census_unknown,
        "unknown_field_guards": unknown_field_guards,
        "findings": findings,
    }


def audit_root(root: str) -> dict:
    wfdir = os.path.join(root, ".github", "workflows")
    files = sorted(glob.glob(os.path.join(wfdir, "*.yml")))
    findings: list[dict] = []
    per_workflow: dict[str, dict] = {}
    event_total = schedule_total = census_total = other_total = unknown_total = 0
    for path in files:
        text = open(path, encoding="utf-8", errors="replace").read()
        result = audit_text(path, text)
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        for f in result["findings"]:
            f["workflow"] = rel
        findings.extend(result["findings"])
        event_total += len(result["event_guards"])
        schedule_total += len(result["schedule_guards"])
        census_total += len(result["census_schedule"])
        unknown_total += len(result["unknown_field_guards"])
        other_total += (
            len(result["output_guards"])
            - len(result["schedule_guards"])
            - len(result["unknown_field_guards"])
        )
        per_workflow[rel] = {
            "crons": result["crons"],
            "event_schedule_guards": len(result["event_guards"]),
            "parsed_field_guards": len(result["schedule_guards"]),
            "parsed_field_comparisons_in_text": len(result["census_schedule"]),
            "unknown_output_fields": len(result["unknown_field_guards"]),
            "other_output_comparisons": (
                len(result["output_guards"])
                - len(result["schedule_guards"])
                - len(result["unknown_field_guards"])
            ),
            "findings": len(result["findings"]),
        }
    return {
        "workflows_scanned": len(files),
        "event_schedule_guards": event_total,
        "parsed_field_guards": schedule_total,
        "parsed_field_comparisons": census_total,
        "unknown_output_fields": unknown_total,
        "other_output_comparisons": other_total,
        "findings": findings,
        "per_workflow": per_workflow,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repository root (default: .)")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    args = ap.parse_args(argv)

    report = audit_root(os.path.abspath(args.root))
    if args.json:
        print(json.dumps(report, indent=2))
        return 1 if report["findings"] else 0

    print(
        f"schedule guards: {report['workflows_scanned']} workflows scanned, "
        f"{report['event_schedule_guards']} event.schedule guards, "
        f"{report['parsed_field_guards']} outputs-form guards "
        f"({report['parsed_field_comparisons']} parsed-field comparisons in text, "
        f"{report['unknown_output_fields']} unknown schedule-output fields, "
        f"{report['other_output_comparisons']} other job-output comparisons), "
        f"{len(report['findings'])} findings"
    )
    if report["parsed_field_guards"] != report["parsed_field_comparisons"]:
        print(
            f"::error::outputs-form scanner found {report['parsed_field_guards']} guards but the "
            f"census found {report['parsed_field_comparisons']} comparisons - the scanner is blind "
            f"to a spelling, so a dead parsed-field guard would pass"
        )
    for f in report["findings"]:
        print(f"::error file={f['workflow']},line={f['line']}::[{f['kind']}] {f['message']}")
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
