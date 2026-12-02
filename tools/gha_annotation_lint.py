#!/usr/bin/env python3
"""gha_annotation_lint — find GitHub Actions ``run:`` steps that can fail silently.

A workflow step that exits non-zero emits exactly one automatic annotation,
``##[error]Process completed with exit code N``, which names the *exit code* and
nothing else.  GitHub only carries the real reason into the run's annotation
list — the thing the UI badge, the API ``check_run.output`` and any log
triage tool read first — when the script itself prints a workflow command:

    ::error title=<area>::<reason>

Anything written with a bare ``print()``/``echo`` to stdout or stderr lands in
the log *text*, which no cheap triage step reads.  That is the exact shape of
the three silent-failure populations this tool was written for (see
``reports/GHA_SILENT_FAILURE_ANNOTATIONS_2026-12-02.md``), so the tool reports
every ``run:`` block that can exit non-zero without emitting one.

Deliberately conservative — it must be quiet enough to run in CI without
demanding a repo-wide rewrite.  A step is NOT reported when any of these hold:

  * it sets ``continue-on-error: true`` (failure cannot fail the job);
  * the block already contains ``::error`` or ``##[error]``;
  * the block is a single command ending in ``|| true`` / ``|| :`` / ``|| exit 0``
    (a trailing guard on one line of a multi-line block only guards that line,
    so such a block is still reported);
  * the block starts with ``set +e``;
  * every executable line is ``echo``/``printf``/``exit 0``/a comment.

Usage
-----
    python3 tools/gha_annotation_lint.py                 # human report
    python3 tools/gha_annotation_lint.py --json          # machine report
    python3 tools/gha_annotation_lint.py --fail-on-violations
    python3 tools/gha_annotation_lint.py --paths .github/workflows/ci.yml

Exit status is 0 unless ``--fail-on-violations`` and something is reported.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shlex
import sys
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - PyYAML is a hard requirement
    sys.stderr.write("gha_annotation_lint: PyYAML is required (pip install pyyaml)\n")
    raise SystemExit(2)

DEFAULT_GLOB = ".github/workflows/*.yml"
EXTRA_GLOB = ".github/workflows/*.yaml"

ANNOTATION = re.compile(r"::error|##\[error\]")
WARNING_ONLY = re.compile(r"::(warning|notice)\b")
# Commands whose failure is the whole point of running them.
RISKY = re.compile(
    r"(^|[\s(|&;])(python3?|uv|pip|node|npm|npx|bash|sh|curl|wget|lftp|git|"
    r"ruff|pytest|mysql|psql|php|make|docker)\b"
)
# A single-line guard that makes a failure non-fatal *for that line*.
GUARDED_TAIL = re.compile(r"\|\|\s*(true|:|exit\s+0)\s*$")
TRIVIAL_LINE = re.compile(r"^(echo|printf|cat|:|true|set)\b")
PIPE = re.compile(r"(?<!\|)\|(?!\|)")


def _pos(node) -> int:
    """1-based line number of a YAML node's first character."""
    return node.start_mark.line + 1


def _is(node, key: str) -> bool:
    return isinstance(node, yaml.ScalarNode) and node.value == key


def _get(mapping, key: str):
    if not isinstance(mapping, yaml.MappingNode):
        return None, None
    for k, v in mapping.value:
        if _is(k, key):
            return k, v
    return None, None


def _code_lines(text: str) -> list[str]:
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        out.append(line)
    return out


def _trivial(line: str) -> bool:
    try:
        head = shlex.split(line, comments=False)[0]
    except ValueError:
        head = line.split()[0] if line.split() else ""
    if GUARDED_TAIL.search(line):
        return True
    return bool(TRIVIAL_LINE.match(head)) and not RISKY.search(line)


def _analyse(run_text: str, shell: str | None) -> tuple[bool, str]:
    """Return (is_problem, reason). is_problem=False means 'leave it alone'."""
    if ANNOTATION.search(run_text):
        return False, "already annotated"
    lines = _code_lines(run_text)
    if not lines:
        return False, "no executable lines"
    if lines[0].lstrip(";(").replace(" ", "").startswith("set+e"):
        return False, "set +e"
    if GUARDED_TAIL.search(lines[-1]) and len(lines) == 1:
        return False, "single guarded command"
    if all(_trivial(ln) for ln in lines):
        return False, "echo/exit only"
    if WARNING_ONLY.search(run_text) and not RISKY.search(run_text):
        return False, "warns, cannot fail"

    reasons = []
    if RISKY.search(run_text):
        reasons.append("runs a command that really fails")
    else:
        reasons.append("last command can exit non-zero")
    has_pipe = any(PIPE.search(ln) for ln in lines)
    uses_pipefail = "pipefail" in run_text or bool(shell and "pipefail" in shell)
    if has_pipe and not uses_pipefail:
        reasons.append("pipeline without pipefail")
    return True, "; ".join(reasons)


def scan_file(path: pathlib.Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        root = yaml.compose(text)
    except yaml.YAMLError as exc:
        return [{
            "file": str(path), "line": getattr(exc, "problem_mark", None) and
            exc.problem_mark.line + 1 or 0,
            "job": "", "step": "", "reason": f"invalid YAML: {exc}",
            "kind": "INVALID_YAML",
        }]
    if root is None:
        return []
    findings: list[dict[str, Any]] = []
    _, jobs = _get(root, "jobs")
    if not isinstance(jobs, yaml.MappingNode):
        return findings
    for job_key, job_val in jobs.value:
        job_name = job_key.value if isinstance(job_key, yaml.ScalarNode) else "<job>"
        _, steps = _get(job_val, "steps")
        if not isinstance(steps, yaml.SequenceNode):
            continue
        job_coe, _ = _get(job_val, "continue-on-error")
        for idx, step in enumerate(steps.value):
            run_k, run_v = _get(step, "run")
            if run_v is None:
                continue
            name_k, name_v = _get(step, "name")
            step_name = name_v.value if isinstance(name_v, yaml.ScalarNode) else f"step[{idx}]"
            coe_k, coe_v = _get(step, "continue-on-error")
            if coe_v is not None and str(coe_v.value).lower() in ("true", "1", "yes"):
                continue
            if coe_k is None and job_coe is not None and str(job_coe.value).lower() in (
                    "true", "1", "yes"):
                continue
            shell_k, shell_v = _get(step, "shell")
            shell = shell_v.value if isinstance(shell_v, yaml.ScalarNode) else None
            problem, reason = _analyse(run_v.value or "", shell)
            if not problem:
                continue
            findings.append({
                "file": str(path),
                "line": _pos(run_k),
                "job": job_name,
                "step": step_name,
                "reason": reason,
                "kind": "PIPE_MASKED" if "pipefail" in reason else "NO_ANNOTATION",
            })
    return findings


def expand(paths: list[str]) -> list[pathlib.Path]:
    if not paths:
        paths = [DEFAULT_GLOB, EXTRA_GLOB]
    out: list[pathlib.Path] = []
    for pattern in paths:
        p = pathlib.Path(pattern)
        if any(ch in pattern for ch in "*?["):
            out.extend(sorted(pathlib.Path().glob(pattern)))
        elif p.is_dir():
            out.extend(sorted(p.glob("*.yml")) + sorted(p.glob("*.yaml")))
        elif p.exists():
            out.append(p)
    seen, uniq = set(), []
    for p in out:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            uniq.append(p)
    return uniq


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--paths", nargs="*", default=[],
                    help=f"workflow files/globs/dirs (default: {DEFAULT_GLOB})")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    ap.add_argument("--fail-on-violations", action="store_true",
                    help="exit 1 when any violation is found")
    ap.add_argument("--max-print", type=int, default=40,
                    help="cap the number of printed findings (default 40)")
    args = ap.parse_args(argv)

    files = expand(args.paths)
    findings: list[dict[str, Any]] = []
    scanned = 0
    for f in files:
        scanned += 1
        findings.extend(scan_file(f))

    findings.sort(key=lambda d: (d["file"], d["line"]))
    by_kind: dict[str, int] = {}
    for d in findings:
        by_kind[d["kind"]] = by_kind.get(d["kind"], 0) + 1

    if args.json:
        print(json.dumps({
            "scanned_files": scanned,
            "violations": len(findings),
            "by_kind": by_kind,
            "findings": findings,
        }, indent=2))
    else:
        print(f"gha_annotation_lint: scanned {scanned} workflow file(s)")
        for d in findings[: args.max_print]:
            print(f"  {d['file']}:{d['line']}  [{d['kind']}] {d['job']} / {d['step']}"
                  f"\n      -> {d['reason']}")
        if len(findings) > args.max_print:
            print(f"  ... {len(findings) - args.max_print} more (use --json for all)")
        print(f"\nviolations: {len(findings)}"
              + ("".join(f"  {k}={v}" for k, v in sorted(by_kind.items())) if by_kind else ""))

    if args.fail_on_violations and findings:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
