#!/usr/bin/env python3
"""gha_schedule_guard - catch step guards that can never be true.

WHY THIS EXISTS
---------------
Workflows in this repo gate individual steps on the literal cron string that
triggered the run:

    on:
      schedule:
        - cron: '6 13 * * 1-5'          # jittered to spread runner load

    steps:
      - name: Run Tier 1 backtests
        if: github.event.schedule == '0 13 * * 1-5'   # <-- NEVER TRUE

`github.event.schedule` is the *literal string* from the `on.schedule` block.
Any minute offset added to the cron silently falsifies every equality test
against the rounded cron. The step is skipped, the job still reports SUCCESS,
and the green check reads as coverage.

Measured on 2026-12-02: 19 dead conditions across 13 workflows, covering 21
work steps including "Run Tier 1 backtests", "Purged Walk-Forward Validation",
and "Commit daily updates". This is a gate that cannot fail - the worst kind of
defect, because nothing ever goes red to tell you about it.

WHAT IT CHECKS
--------------
For every workflow that references ``github.event.schedule`` in an expression:

  DEAD_SCHEDULE_CONDITION  an equality test against a cron string that is not
                           declared in that workflow's ``on.schedule``. This
                           condition is provably never true.

  NO_SCHEDULE_DECLARED     the file references ``github.event.schedule`` but
                           declares no ``on.schedule`` crons at all, so every
                           such condition is dead.

  DYNAMIC_SCHEDULE_REF     the reference is not a string literal (e.g. built
                           from an expression or a matrix value). Reported as
                           INFO because it cannot be statically resolved, not
                           as a failure.

USAGE
-----
    python3 tools/gha_schedule_guard.py                     # report, exit 0
    python3 tools/gha_schedule_guard.py --fail-on dead      # exit 1 if any dead
    python3 tools/gha_schedule_guard.py --json-out r.json --md-out r.md
    python3 tools/gha_schedule_guard.py --workflow meme-scanner-v2.yml

EXIT CODES
----------
    0  no findings at the requested severity
    1  findings at the requested severity  (only with --fail-on)
    2  usage / IO error

DESIGN NOTES
------------
- Zero network. Reads files from disk only, so it is safe in CI and offline.
- Does NOT use a YAML library. PyYAML mangles GitHub's ``on:`` key (it is
  parsed as boolean True in YAML 1.1), and this repo already avoids that
  minefield elsewhere. A line-oriented scanner is sufficient because the two
  facts we need - the declared crons and the guard strings - are each on a
  single line.
- Never edits anything. Read-only by contract.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field, asdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

__version__ = "1.0.0"

DEFAULT_WORKFLOW_DIR = os.path.join(".github", "workflows")

# Files that are not live workflows even though they live under workflows/.
SKIP_SUFFIXES = (".disabled", ".bak", ".orig", ".off", ".tmpl")

# ``cron: '6 13 * * 1-5'`` - single or double quoted, or bare.
_RE_CRON = re.compile(r"""cron\s*:\s*(['"])(?P<q>.*?)\1""")
_RE_CRON_BARE = re.compile(r"""cron\s*:\s*(?P<v>[0-9*][^\s#]*(?:\s+[^\s#]+){4})""")

# ``github.event.schedule == '0 13 * * 1-5'`` (either quote style, optional
# whitespace, either operand order is NOT handled - GitHub expressions in this
# repo always put the event first).
_RE_SCHED_EQ = re.compile(
    r"""github\.event\.schedule\s*==\s*(?P<q>['"])(?P<cron>.*?)(?P=q)"""
)

# Any reference to github.event.schedule at all, including dynamic ones.
_RE_SCHED_ANY = re.compile(r"github\.event\.schedule")

_RE_STEP_NAME = re.compile(r"^\s*-\s+name\s*:\s*(?P<n>.+?)\s*$")
_RE_JOB_NAME = re.compile(r"^(?P<indent>\s{0,8})(?P<n>[A-Za-z0-9_-]+)\s*:\s*$")

SEVERITY_ORDER = {"INFO": 0, "DEAD": 1}


@dataclass
class Finding:
    """One problem in one workflow."""

    kind: str
    severity: str
    workflow: str
    line: int
    message: str
    dead_cron: Optional[str] = None
    declared_crons: List[str] = field(default_factory=list)
    step_name: Optional[str] = None


@dataclass
class WorkflowScan:
    """Everything we learned about one workflow file."""

    path: str
    name: str
    declared_crons: List[str]
    findings: List[Finding]
    guards_total: int = 0
    guards_dead: int = 0
    guards_dynamic: int = 0
    guards_live: int = 0
    skipped: bool = False


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def extract_declared_crons(text: str) -> List[str]:
    """Return every cron string declared anywhere in the workflow.

    Deliberately generous: we collect crons from the whole file rather than
    trying to isolate the ``on.schedule`` block. A cron string declared under
    a commented-out or disabled section would make us *under*-report a dead
    condition, which is the safe direction for a guard - a false negative is
    far less harmful here than a false positive that blocks CI.
    """
    crons: List[str] = []
    seen = set()

    for m in _RE_CRON.finditer(text):
        raw = m.group(2)
        val = " ".join(raw.split())
        if val and val not in seen:
            seen.add(val)
            crons.append(val)

    for m in _RE_CRON_BARE.finditer(text):
        val = " ".join(m.group("v").split())
        # A bare cron must have exactly 5 fields to be plausible.
        if len(val.split()) == 5 and val not in seen:
            seen.add(val)
            crons.append(val)

    return crons


def _find_enclosing_step(text_lines: Sequence[str], line_idx: int) -> Optional[str]:
    """Walk backwards from ``line_idx`` to the nearest ``- name:`` step label."""
    for i in range(line_idx, max(-1, line_idx - 80), -1):
        m = _RE_STEP_NAME.match(text_lines[i])
        if m:
            return m.group("n").strip("'\" ")
    return None


def scan_workflow(
    path: str, display: Optional[str] = None, text: Optional[str] = None
) -> WorkflowScan:
    """Scan a single workflow file for dead schedule conditions.

    ``text`` may be supplied directly so callers can scan a snapshot taken from
    git (see ``--rev``) instead of a working-tree file that another process may
    be rewriting mid-read.
    """
    display = display or os.path.basename(path)
    if text is None:
        text = _read(path)
    lines = text.split("\n")
    declared = extract_declared_crons(text)
    declared_set = set(declared)
    findings: List[Finding] = []

    guards_total = guards_dead = guards_dynamic = guards_live = 0

    for idx, line in enumerate(lines):
        if "#" in line:
            # Strip a trailing comment so a commented-out guard is not counted.
            code, _, _comment = line.partition("#")
        else:
            code = line

        if not _RE_SCHED_ANY.search(code):
            continue

        literal = _RE_SCHED_EQ.search(code)
        if literal is None:
            guards_total += 1
            guards_dynamic += 1
            findings.append(
                Finding(
                    kind="DYNAMIC_SCHEDULE_REF",
                    severity="INFO",
                    workflow=display,
                    line=idx + 1,
                    message=(
                        "github.event.schedule referenced without a literal cron "
                        "comparison; cannot verify statically"
                    ),
                    declared_crons=declared,
                    step_name=_find_enclosing_step(lines, idx),
                )
            )
            continue

        guards_total += 1
        cron = " ".join(literal.group("cron").split())

        if not declared:
            guards_dead += 1
            findings.append(
                Finding(
                    kind="NO_SCHEDULE_DECLARED",
                    severity="DEAD",
                    workflow=display,
                    line=idx + 1,
                    message=(
                        f"guards on schedule '{cron}' but the workflow declares "
                        "no on.schedule cron - condition is never true"
                    ),
                    dead_cron=cron,
                    declared_crons=[],
                    step_name=_find_enclosing_step(lines, idx),
                )
            )
        elif cron not in declared_set:
            guards_dead += 1
            findings.append(
                Finding(
                    kind="DEAD_SCHEDULE_CONDITION",
                    severity="DEAD",
                    workflow=display,
                    line=idx + 1,
                    message=(
                        f"guards on schedule '{cron}' which is NOT declared; "
                        f"declared crons are {declared}"
                    ),
                    dead_cron=cron,
                    declared_crons=declared,
                    step_name=_find_enclosing_step(lines, idx),
                )
            )
        else:
            guards_live += 1

    return WorkflowScan(
        path=path,
        name=display,
        declared_crons=declared,
        findings=findings,
        guards_total=guards_total,
        guards_dead=guards_dead,
        guards_dynamic=guards_dynamic,
        guards_live=guards_live,
    )


def collect_workflows(workflow_dir: str) -> List[str]:
    """Return workflow file paths, skipping backup/disabled variants."""
    if not os.path.isdir(workflow_dir):
        return []
    out = []
    for name in sorted(os.listdir(workflow_dir)):
        if not (name.endswith(".yml") or name.endswith(".yaml")):
            continue
        if name.endswith(SKIP_SUFFIXES):
            continue
        out.append(os.path.join(workflow_dir, name))
    return out


def collect_workflows_from_rev(rev: str, workflow_dir: str) -> List[str]:
    """Return workflow paths as they exist at ``rev``, via ``git ls-tree``.

    Paths are repo-relative. Skip suffixes are applied so disabled variants are
    excluded exactly as in the working-tree walk.
    """
    proc = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", rev, "--", workflow_dir],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise OSError(
            f"git ls-tree {rev} failed: {proc.stderr.strip() or proc.returncode}"
        )
    out = []
    for raw in proc.stdout.splitlines():
        path = raw.strip()
        if not path:
            continue
        if not (path.endswith(".yml") or path.endswith(".yaml")):
            continue
        if path.endswith(SKIP_SUFFIXES):
            continue
        out.append(path)
    return sorted(out)


def read_from_rev(rev: str, path: str) -> str:
    """Return the blob for ``path`` at ``rev``."""
    proc = subprocess.run(
        ["git", "show", f"{rev}:{path}"], capture_output=True, text=True
    )
    if proc.returncode != 0:
        raise OSError(
            f"git show {rev}:{path} failed: {proc.stderr.strip() or proc.returncode}"
        )
    return proc.stdout


def build_report(scans: Iterable[WorkflowScan]) -> Dict:
    scans = [s for s in scans if not s.skipped]
    findings = [f for s in scans for f in s.findings]
    dead = [f for f in findings if f.severity == "DEAD"]
    info = [f for f in findings if f.severity == "INFO"]

    affected = sorted({f.workflow for f in dead})
    return {
        "tool": "gha_schedule_guard",
        "version": __version__,
        "summary": {
            "workflows_scanned": len(scans),
            "workflows_referencing_schedule": sum(
                1 for s in scans if s.guards_total > 0
            ),
            "workflows_with_dead_conditions": len(affected),
            "guards_total": sum(s.guards_total for s in scans),
            "guards_live": sum(s.guards_live for s in scans),
            "guards_dead": len(dead),
            "guards_dynamic": len(info),
            "dead_steps": len({(f.workflow, f.line) for f in dead}),
        },
        "affected_workflows": affected,
        "findings": [asdict(f) for f in dead + info],
    }


def render_markdown(report: Dict) -> str:
    s = report["summary"]
    out: List[str] = []
    out.append("# GitHub Actions schedule-guard audit")
    out.append("")
    out.append(
        "Generated by `tools/gha_schedule_guard.py` "
        f"v{report['version']}. Read-only; no workflow was modified."
    )
    out.append("")
    out.append("## Summary")
    out.append("")
    out.append("| Metric | Value |")
    out.append("|---|---|")
    out.append(f"| Workflows scanned | {s['workflows_scanned']} |")
    out.append(
        f"| Workflows referencing `github.event.schedule` "
        f"| {s['workflows_referencing_schedule']} |"
    )
    out.append(
        f"| **Workflows with dead conditions** "
        f"| **{s['workflows_with_dead_conditions']}** |"
    )
    out.append(f"| Guards total | {s['guards_total']} |")
    out.append(f"| Guards that can fire | {s['guards_live']} |")
    out.append(f"| **Guards that can never fire** | **{s['guards_dead']}** |")
    out.append(f"| Guards not statically resolvable | {s['guards_dynamic']} |")
    out.append("")

    dead = [f for f in report["findings"] if f["severity"] == "DEAD"]
    if dead:
        out.append("## Dead conditions")
        out.append("")
        out.append(
            "Each row is a step that will be **skipped on every scheduled run**, "
            "while the job still reports success."
        )
        out.append("")
        out.append("| Workflow | Line | Step | Guard cron | Declared crons |")
        out.append("|---|---|---|---|---|")
        for f in dead:
            step = f.get("step_name") or "(unnamed step)"
            declared = ", ".join(f"`{c}`" for c in f["declared_crons"]) or "(none)"
            out.append(
                f"| `{f['workflow']}` | {f['line']} | {step} "
                f"| `{f['dead_cron']}` | {declared} |"
            )
        out.append("")
        out.append("## Why this happens")
        out.append("")
        out.append(
            "`github.event.schedule` is the literal cron string from the "
            "workflow's `on.schedule` block. When a cron is jittered to spread "
            "runner load:"
        )
        out.append("")
        out.append("```yaml")
        out.append("on:")
        out.append("  schedule:")
        out.append("    - cron: '6 13 * * 1-5'      # jittered")
        out.append("steps:")
        out.append("  - name: Run Tier 1 backtests")
        out.append("    if: github.event.schedule == '0 13 * * 1-5'   # never true")
        out.append("```")
        out.append("")
        out.append(
            "the offset makes the equality test permanently false. Combined with "
            "`continue-on-error: true`, the run is green and does nothing."
        )
        out.append("")
        out.append("## Recommended fix")
        out.append("")
        out.append(
            "Do not string-match a cron. Add an explicit `mode` input and branch "
            "on that, or derive the mode from a single declared constant:"
        )
        out.append("")
        out.append("```yaml")
        out.append("on:")
        out.append("  schedule:")
        out.append("    - cron: '6 13 * * 1-5'")
        out.append("  workflow_dispatch:")
        out.append("    inputs:")
        out.append("      mode:")
        out.append("        type: choice")
        out.append("        options: [tier1, full]")
        out.append("")
        out.append("env:")
        out.append("  MODE: ${{ inputs.mode || 'tier1' }}")
        out.append("")
        out.append("steps:")
        out.append("  - name: Run Tier 1 backtests")
        out.append("    if: env.MODE == 'tier1' || env.MODE == 'full'")
        out.append("```")
        out.append("")
    else:
        out.append("## Dead conditions")
        out.append("")
        out.append("None found.")
        out.append("")

    dynamic = [f for f in report["findings"] if f["severity"] == "INFO"]
    if dynamic:
        out.append("## Not statically resolvable (INFO)")
        out.append("")
        out.append("| Workflow | Line | Step |")
        out.append("|---|---|---|")
        for f in dynamic:
            out.append(
                f"| `{f['workflow']}` | {f['line']} "
                f"| {f.get('step_name') or '(unnamed step)'} |"
            )
        out.append("")

    out.append("## Provenance")
    out.append("")
    out.append(
        "Static analysis of `.github/workflows/*.yml` read from disk. Zero "
        "network calls. Declared crons are collected from the whole file, which "
        "biases toward false negatives - a missed dead condition, never an "
        "invented one. `github.event.schedule` values were confirmed against "
        "live run history separately: meme-scanner-v2 reported job success while "
        "skipping five core steps, and analyst-tracker showed "
        "`validate-prices=success` with `scrape-analysts=skipped`."
    )
    out.append("")
    return "\n".join(out)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="gha_schedule_guard",
        description=(
            "Detect GitHub Actions step guards that compare github.event.schedule "
            "against a cron string that is not declared, and therefore can never "
            "be true."
        ),
    )
    ap.add_argument(
        "--workflow-dir",
        default=DEFAULT_WORKFLOW_DIR,
        help=f"directory holding workflow YAML (default: {DEFAULT_WORKFLOW_DIR})",
    )
    ap.add_argument(
        "--workflow",
        action="append",
        default=None,
        metavar="FILE",
        help="scan only this file (repeatable)",
    )
    ap.add_argument(
        "--rev",
        metavar="REV",
        default=None,
        help=(
            "scan workflows as committed at this git revision (e.g. HEAD, "
            "origin/main) instead of the working tree. Use this whenever another "
            "process may be rewriting workflow files: CI evaluates committed "
            "code, so a working-tree scan can report conditions that will never "
            "run, or miss ones that will."
        ),
    )
    ap.add_argument("--json-out", metavar="PATH", help="write JSON report here")
    ap.add_argument("--md-out", metavar="PATH", help="write Markdown report here")
    ap.add_argument(
        "--fail-on",
        choices=["none", "dead"],
        default="none",
        help="exit 1 when findings of this severity exist (default: none)",
    )
    ap.add_argument(
        "--quiet", action="store_true", help="only print the summary line"
    )
    args = ap.parse_args(argv)

    try:
        if args.rev:
            scans = []
            if args.workflow:
                paths = []
                for w in args.workflow:
                    cand = w if "/" in w else os.path.join(args.workflow_dir, w)
                    paths.append(cand)
            else:
                paths = collect_workflows_from_rev(args.rev, args.workflow_dir)
            for p in paths:
                try:
                    blob = read_from_rev(args.rev, p)
                except OSError as exc:
                    print(f"error: {exc}", file=sys.stderr)
                    return 2
                scans.append(
                    scan_workflow(
                        p, display=os.path.basename(p) + f"@{args.rev}", text=blob
                    )
                )
            if not scans:
                print(
                    f"error: no workflow files found at {args.rev} under "
                    f"{args.workflow_dir}",
                    file=sys.stderr,
                )
                return 2
        else:
            if args.workflow:
                paths = []
                for w in args.workflow:
                    p = w
                    if not os.path.exists(p):
                        cand = os.path.join(args.workflow_dir, w)
                        if os.path.exists(cand):
                            p = cand
                    if not os.path.exists(p):
                        print(f"error: no such workflow: {w}", file=sys.stderr)
                        return 2
                    paths.append(p)
            else:
                paths = collect_workflows(args.workflow_dir)

            if not paths:
                print(
                    f"error: no workflow files found under {args.workflow_dir}",
                    file=sys.stderr,
                )
                return 2

            scans = [scan_workflow(p) for p in paths]
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    report = build_report(scans)
    s = report["summary"]

    if not args.quiet:
        dead = [f for f in report["findings"] if f["severity"] == "DEAD"]
        if dead:
            current = None
            for f in dead:
                if f["workflow"] != current:
                    current = f["workflow"]
                    print(f"\n{current}")
                    crons = ", ".join(f["declared_crons"]) or "(none declared)"
                    print(f"  declared crons: {crons}")
                step = f.get("step_name") or "(unnamed step)"
                print(f"  line {f['line']:>4}  DEAD  {step}")
                print(f"              guards on '{f['dead_cron']}'")

    print(
        "\ngha_schedule_guard: "
        f"{s['workflows_scanned']} workflows scanned | "
        f"{s['guards_total']} schedule guards | "
        f"{s['guards_dead']} DEAD in {s['workflows_with_dead_conditions']} workflows | "
        f"{s['guards_dynamic']} dynamic"
    )

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, sort_keys=False)
            fh.write("\n")
    if args.md_out:
        with open(args.md_out, "w", encoding="utf-8") as fh:
            fh.write(render_markdown(report))

    if args.fail_on == "dead" and s["guards_dead"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
