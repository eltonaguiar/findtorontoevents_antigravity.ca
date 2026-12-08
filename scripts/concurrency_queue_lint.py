#!/usr/bin/env python3
"""Fail when a concurrency group can silently drop a pending run.

The defect class
----------------
GitHub keeps exactly ONE *pending* run per concurrency group by default
(`queue: single`). A newer run in the same group cancels and replaces that
pending run, and the replaced run never creates a job - so it is invisible:
no failure, no annotation, nothing in the UI. A scheduled refresh that lands
while the previous run is still executing simply never happens.

`queue: max` raises the pending limit to 100, so a second (and third) trigger
waits its turn instead of replacing the one already waiting. It is rejected
when combined with `cancel-in-progress: true`.

Two things this checks
----------------------
**error** - a constant (non-templated) `group:` name is declared by more than
one workflow and at least one of those declarations has no `queue: max`.
Those are the groups that displace work across *different* workflows: an FTP
deploy replaced by a fetch, a Pages deploy replaced by another Pages deploy.
A constant group used by one workflow only cannot be hit by this rule, which
is why single-workflow groups need the duration check below instead.

**error** - `queue: max` together with `cancel-in-progress: true` in the same
concurrency block. GitHub rejects that pair as a workflow validation error, so
the workflow never runs at all.

**warning** - the workflow's measured median run duration exceeds its shortest
declared cron interval and nothing in the file carries `queue: max`. That is
the "a scheduled run was silently skipped" shape inside a single workflow: the
next fire arrives while the previous run is still executing, finds the pending
slot occupied and replaces it. Durations are NOT guessed here - they come from
`docs/review_2026-12-08/concurrency_durations.json`, written by
`scripts/measure_workflow_durations.py` from real `actions/runs` data (median
wall time of the last N completed runs per workflow). A workflow with no
measured runs is skipped, not assumed.

Usage:
    python3 scripts/concurrency_queue_lint.py [--root .] [--durations PATH] [--json]
Exit code 1 when any error is reported. Warnings never fail the build.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
from dataclasses import dataclass, field

# `concurrency:` at any indentation, optionally quoted (`'concurrency':`).
# Only a real key matches: comment lines start with `#`, and prose mentioning
# "concurrency" never matches this anchored form.
CONCURRENCY_RE = re.compile(r"""^(\s*)(['"]?)concurrency\2\s*:\s*(.*)$""")
KEY_RE = re.compile(r"""^(\s+)(group|queue|cancel-in-progress)\s*:\s*(.*)$""")
QUEUE_MAX = "max"
# A group that embeds one of these is different for every run, so no two runs
# ever contend for it and queue: max cannot change anything there.
PER_RUN_MARKERS = ("github.sha", "github.run_id", "github.run_number", "github.run_attempt")
DEFAULT_DURATIONS = "docs/review_2026-12-08/concurrency_durations.json"


@dataclass
class Decl:
    """One `concurrency:` block (workflow level or job level)."""

    workflow: str
    scope: str  # "workflow" or "job:<id>"
    line: int  # line of the `group:` key (1-based)
    group: str
    queue: str | None = None
    queue_line: int | None = None
    cancel: str | None = None
    cancel_line: int | None = None

    @property
    def templated(self) -> bool:
        return "${{" in self.group

    @property
    def per_run_unique(self) -> bool:
        return any(marker in self.group for marker in PER_RUN_MARKERS)


@dataclass
class Workflow:
    path: str
    rel: str
    decls: list[Decl] = field(default_factory=list)
    crons: list[str] = field(default_factory=list)

    @property
    def has_queue_max(self) -> bool:
        return any((d.queue or "").lower() == QUEUE_MAX for d in self.decls)


def _clean(value: str) -> str:
    return value.split(" #", 1)[0].split("\t#", 1)[0].strip().strip("'\"")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def parse_workflow(path: str, root: str) -> Workflow | None:
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    lines = text.splitlines()
    wf = Workflow(path=path, rel=os.path.relpath(path, root).replace(os.sep, "/"))
    wf.crons = extract_crons(text)

    i = 0
    while i < len(lines):
        m = CONCURRENCY_RE.match(lines[i])
        if not m:
            i += 1
            continue
        start_indent = len(m.group(1))
        value = _clean(m.group(3))
        # `scope` is the nearest enclosing mapping key for a job-level block.
        scope = "workflow" if start_indent == 0 else _job_scope(lines, i, start_indent)

        if value:  # scalar form: `concurrency: my-group`
            wf.decls.append(Decl(workflow=wf.rel, scope=scope, line=i + 1, group=value))
            i += 1
            continue

        decl = Decl(workflow=wf.rel, scope=scope, line=i + 1, group="")
        j = i + 1
        while j < len(lines):
            raw = lines[j]
            if not raw.strip() or raw.lstrip().startswith("#"):
                j += 1
                continue
            if _indent(raw) <= start_indent:
                break
            km = KEY_RE.match(raw)
            if km:
                key, val = km.group(2), _clean(km.group(3))
                if key == "group":
                    decl.group = val
                    decl.line = j + 1
                elif key == "queue":
                    decl.queue = val
                    decl.queue_line = j + 1
                else:
                    decl.cancel = val
                    decl.cancel_line = j + 1
            j += 1
        if decl.group:  # a block without `group:` is invalid YAML semantics; skip
            wf.decls.append(decl)
        i = j
    return wf


def _job_scope(lines: list[str], idx: int, start_indent: int) -> str:
    """Name of the job that owns a job-level concurrency block."""
    for back in range(idx - 1, -1, -1):
        raw = lines[back]
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        ind = _indent(raw)
        if ind < start_indent:
            key = raw.strip().split(":", 1)[0].strip("'\"")
            return f"job:{key}" if start_indent == ind + 2 else f"job:{key}"
    return "job:?"


def extract_crons(text: str) -> list[str]:
    """Cron expressions not inside a comment line (mirrors gha_cron.extract_crons)."""
    crons: list[str] = []
    for raw in text.splitlines():
        line = raw.lstrip()
        if line.startswith("#"):
            continue
        for m in re.finditer(r"""cron:\s*['"]([^'"]+)['"]""", line):
            expr = " ".join(m.group(1).split())
            if expr not in crons:
                crons.append(expr)
    return crons


def shortest_interval_minutes(crons: list[str]) -> float | None:
    """Shortest declared cron interval in minutes, via scripts/gha_cron.py."""
    try:
        from gha_cron import cron_interval_hours  # same directory as this script
    except ImportError:  # pragma: no cover - invoked from repo root
        import sys

        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from gha_cron import cron_interval_hours  # type: ignore

    hours = [h for h in (cron_interval_hours(c) for c in crons) if h]
    return round(min(hours) * 60.0, 2) if hours else None


def load_durations(path: str) -> dict:
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (ValueError, OSError):
        return {}
    return data.get("workflows", data if isinstance(data, dict) else {})


def audit(root: str, durations_path: str) -> dict:
    wfdir = os.path.join(root, ".github", "workflows")
    files = sorted(glob.glob(os.path.join(wfdir, "*.yml")) + glob.glob(os.path.join(wfdir, "*.yaml")))
    workflows = [w for w in (parse_workflow(p, root) for p in files) if w is not None]
    durations = load_durations(durations_path)

    errors: list[dict] = []
    warnings: list[dict] = []
    suppressed: list[dict] = []

    # ---- error 1: shared constant group without queue: max -----------------
    by_group: dict[str, list[Decl]] = {}
    for wf in workflows:
        for d in wf.decls:
            if not d.templated:
                by_group.setdefault(d.group, []).append(d)

    shared = []
    for group, decls in sorted(by_group.items()):
        files_in = sorted({d.workflow for d in decls})
        if len(files_in) < 2:
            continue
        shared.append({"group": group, "workflows": files_in})
        for d in decls:
            if (d.queue or "").lower() == QUEUE_MAX:
                continue
            others = ", ".join(f for f in files_in if f != d.workflow)
            errors.append(
                {
                    "workflow": d.workflow,
                    "line": d.line,
                    "group": group,
                    "scope": d.scope,
                    "reason": (
                        f"shared constant group {group!r} also declared in {others} "
                        "without queue: max - a second pending run is cancelled and replaced"
                    ),
                }
            )

    # ---- error 2: queue: max + cancel-in-progress: true --------------------
    for wf in workflows:
        for d in wf.decls:
            if (d.queue or "").lower() == QUEUE_MAX and (d.cancel or "").lower() == "true":
                errors.append(
                    {
                        "workflow": wf.rel,
                        "line": d.cancel_line or d.line,
                        "group": d.group,
                        "scope": d.scope,
                        "reason": (
                            "queue: max combined with cancel-in-progress: true is a workflow "
                            "validation error - the workflow will not run"
                        ),
                    }
                )

    # ---- warning: measured duration exceeds the shortest trigger interval --
    # Only warnings that can be acted on are reported: `queue: max` next to
    # cancel-in-progress: true is a validation error, so a file whose every group
    # says cancel-in-progress: true is listed as suppressed, not as a warning.
    for wf in workflows:
        if not wf.decls or wf.has_queue_max:
            continue
        measured = durations.get(wf.rel) or durations.get(os.path.basename(wf.rel)) or {}
        median = measured.get("median_minutes")
        if median is None:
            continue
        interval = measured.get("shortest_interval_minutes")
        if interval is None:
            interval = shortest_interval_minutes(wf.crons)
        if interval is None or median <= interval:
            continue
        actionable = [
            d for d in wf.decls
            if (d.queue or "").lower() != QUEUE_MAX
            and (d.cancel or "").lower() != "true"
            and not d.per_run_unique
        ]
        if not actionable:
            suppressed.append(
                {
                    "workflow": wf.rel,
                    "median_minutes": median,
                    "shortest_interval_minutes": interval,
                    "reason": (
                        "no group can take queue: max - every one either sets "
                        "cancel-in-progress: true (validation error) or is unique per run"
                    ),
                }
            )
            continue
        worst = max(actionable, key=lambda d: (not d.templated, d.line))
        warnings.append(
            {
                "workflow": wf.rel,
                "line": worst.line,
                "group": worst.group,
                "scope": worst.scope,
                "median_minutes": median,
                "shortest_interval_minutes": interval,
                "runs_considered": measured.get("runs_considered"),
                "reason": (
                    f"median run {median:g} min exceeds shortest trigger interval "
                    f"{interval:g} min and the file has no queue: max - the next fire can "
                    "replace the pending run"
                ),
            }
        )

    return {
        "workflows_scanned": len(workflows),
        "declarations": sum(len(w.decls) for w in workflows),
        "queue_max_files": sorted(w.rel for w in workflows if w.has_queue_max),
        "shared_constant_groups": shared,
        "errors": errors,
        "warnings": warnings,
        "suppressed_warnings": suppressed,
        "durations_source": durations_path if os.path.exists(durations_path) else None,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repository root (default: .)")
    ap.add_argument("--durations", default=DEFAULT_DURATIONS, help="measured duration JSON")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    dpath = args.durations if os.path.isabs(args.durations) else os.path.join(root, args.durations)
    report = audit(root, dpath)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"concurrency queue: {report['workflows_scanned']} workflows, "
            f"{report['declarations']} concurrency blocks, "
            f"{len(report['shared_constant_groups'])} shared constant groups, "
            f"{len(report['queue_max_files'])} files with queue: max, "
            f"{len(report['errors'])} error(s), {len(report['warnings'])} warning(s), "
            f"{len(report['suppressed_warnings'])} suppressed (cancel-in-progress: true)"
        )
        if report["durations_source"] is None:
            print(f"::notice title=concurrency-queue::no measured duration data at {args.durations}")
        for e in report["errors"]:
            print(f"::error file={e['workflow']},line={e['line']}::{e['reason']}")
        for w in report["warnings"]:
            print(f"::warning file={w['workflow']},line={w['line']}::{w['reason']}")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
