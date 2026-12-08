#!/usr/bin/env python3
"""Measure what the pytest tree contains, without executing a single test.

WHY THIS EXISTS
The Consistency Guards workflow executes ten files (135 assertions). The other
~790 test files are executed by no workflow at all, and `compileall` never sees
~800 of them either. `pytest --collect-only` is the cheapest measurement of what
is actually there: it imports every test module, counts the tests, and surfaces
the files that cannot even be imported. It runs in tens of seconds.

WHY THE RETRY LOOP (the trap this tool exists to avoid)
A test module (or a module it imports) that calls `sys.exit()` on a missing
dependency -- this repo has deliberate "LOUD env-delta" guards that do exactly
that -- aborts the ENTIRE pytest session with
`INTERNALERROR ... SystemExit` and pytest then reports only the handful of
tests collected before the offending import. A single
`pytest --collect-only -q tests/` therefore under-reports the tree and looks
like a clean, small measurement (observed locally: 59 tests collected, and
"1 error", for a tree that actually holds >8,000 tests).
This tool detects that failure, records the offending test file, excludes it
with `--ignore`, and re-runs, up to `--max-aborts` times. The result is the
count for the tree that *can* collect, with every aborting file named.

WHAT IT DOES NOT DO
It never executes a test. It never fails the gate on collection errors: those
are the measurement, not a verdict. Exit 0 means the measurement completed;
exit 2 means it is INCOMPLETE (abort cap reached, pytest crashed with no
identifiable offender, or the per-invocation budget was exceeded) and the
reported counts must not be quoted as the tree's total.

USAGE
    python3 tools/collect_test_inventory.py --collect-only tests/ \
        --guard-file tests/test_a.py tests/test_b.py \
        --guard-log guard.log \
        --json collect.json \
        --summary-file "$GITHUB_STEP_SUMMARY"
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# pytest exit codes: 0 ok, 1 tests failed, 2 interrupted/collection errors,
# 3 internal error, 4 usage error, 5 no tests collected.
_INTERNAL_ERROR = 3
_NO_TESTS = 5
_OK = 0

_COUNT_RE = re.compile(
    r"(\d+)\s+(passed|failed|error|errors|skipped|deselected|xfailed|xpassed|"
    r"warnings?|warning)\b",
    re.I,
)
_COLLECTED_RE = re.compile(r"(\d+)\s+tests?\s+collected\b", re.I)
# Matches both absolute frames (C:\...\tests\test_x.py) and relative ones
# (tests/test_x.py) -- the printed form depends on rootdir vs cwd.
_INTERNAL_FILE_RE = re.compile(r'File "((?:[^"]*[\\/])?tests[\\/][^"]+\.py)"')
# pytest reports a module-level SystemExit two ways depending on where it is
# raised: as INTERNALERROR (session abort) or as a plain collection ERROR with
# "SystemExit" in the message -- and in the second shape collection simply stops,
# so a count of "0 collected, 1 error" would otherwise look like an honest result.
_ERROR_FILE_RE = re.compile(r"^ERROR\s+(\S+\.py)\b", re.M)


def parse_pytest_counts(text: str) -> dict:
    """Pull the counts out of pytest's tail summary.

    Handles both shapes this tool sees:
      * collect-only: ``8126 tests collected, 116 errors in 24.68s``
      * a run:        ``135 passed, 2 skipped, 1 deselected in 4.52s``
    Only the last few non-empty lines are scanned so that a traceback quoting
    "1 error" mid-log cannot be mistaken for the summary.
    """
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    tail = "\n".join(lines[-8:])
    counts = {
        "collected": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "deselected": 0,
        "xfailed": 0,
        "xpassed": 0,
        "warnings": 0,
        "duration_s": None,
    }
    m = _COLLECTED_RE.search(tail)
    if m:
        counts["collected"] = int(m.group(1))
    for m in _COUNT_RE.finditer(tail):
        n, word = int(m.group(1)), m.group(2).lower()
        if word.startswith("error"):
            counts["errors"] = n
        elif word.startswith("warning"):
            counts["warnings"] = n
        elif word.endswith("passed"):
            counts["passed"] = n
        elif word.endswith("failed"):
            counts["failed"] = n
        elif word.endswith("skipped"):
            counts["skipped"] = n
        elif word.endswith("deselected"):
            counts["deselected"] = n
        elif word.endswith("xfailed"):
            counts["xfailed"] = n
        elif word.endswith("xpassed"):
            counts["xpassed"] = n
    d = re.search(r"\bin\s+([\d.]+)s\b", tail)
    if d:
        counts["duration_s"] = float(d.group(1))
    counts["raw_summary"] = lines[-1] if lines else ""
    return counts


def error_lines(text: str) -> list[str]:
    """The per-file ``ERROR tests/... - reason`` lines pytest prints under -q."""
    return [ln.strip() for ln in text.splitlines() if ln.lstrip().startswith("ERROR ")]


def find_aborting_file(text: str) -> str | None:
    """The test file whose import killed collection, or None.

    Two shapes, both produced by a module-level ``sys.exit()``:
      * ``INTERNALERROR`` -- a session abort; the first ``tests/*.py`` frame in
        the traceback is the module pytest was importing, so that is the file to
        exclude;
      * ``ERROR tests/test_x.py - SystemExit: 2`` -- pytest caught the exit as a
        collection error and stopped collecting, which is why a bare run can
        report "0 collected" and look honest.
    """
    if "INTERNALERROR" in text:
        region = text[text.find("INTERNALERROR"):]
        m = _INTERNAL_FILE_RE.search(region)
        if m:
            # Return the path exactly as pytest printed it: it is what
            # `--ignore=` must receive, and pytest prints it relative to the
            # invocation cwd or absolute, both of which --ignore accepts.
            return m.group(1)
    if "SystemExit" in text:
        m = _ERROR_FILE_RE.search(text)
        if m:
            return m.group(1)
    return None


def _display_path(path: str) -> str:
    """Repo-relative form of an aborting path, for humans; the raw path is kept."""
    try:
        rel = os.path.relpath(path, os.getcwd())
    except ValueError:  # different drive on Windows
        return path.replace("\\", "/")
    return rel.replace("\\", "/")


def _run_collect(python: str, targets: list[str], ignores: list[str], budget: float) -> tuple:
    """One `pytest --collect-only` invocation. Returns (rc, output, elapsed)."""
    cmd = [python, "-m", "pytest", "--collect-only", "-q", *targets, "-p", "no:cacheprovider"]
    cmd.extend(f"--ignore={ig}" for ig in ignores)
    print("$ " + " ".join(cmd), flush=True)
    started = time.time()
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=budget,
            cwd=str(Path.cwd()),
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or ""), time.time() - started
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        return None, out + f"\n[budget exceeded: {budget:.0f}s]", time.time() - started


def collect_tree(python: str, tests_dir: str, max_aborts: int, budget: float) -> dict:
    ignores: list[str] = []
    aborted: list[dict] = []
    attempts = 0
    elapsed = 0.0
    last = {}
    status = "INCOMPLETE"

    while attempts <= max_aborts:
        attempts += 1
        rc, out, dt = _run_collect(python, [tests_dir], ignores, budget)
        elapsed += dt
        last = parse_pytest_counts(out)
        last["_output"] = out
        if rc is None:
            status = "INCOMPLETE"
            status_reason = f"collect-only exceeded its {budget:.0f}s budget"
            break
        offender = find_aborting_file(out) if (rc == _INTERNAL_ERROR or "SystemExit" in out) else None
        if offender and offender not in ignores:
            aborted.append({"file": _display_path(offender),
                            "path": offender,
                            "reason": ("import called sys.exit(); aborts the whole pytest session"
                                       if "INTERNALERROR" in out else
                                       "import called sys.exit(); pytest stopped collecting and reported it as a collection error")})
            ignores.append(offender)
            continue
        if rc == _INTERNAL_ERROR:
            status_reason = "pytest aborted the session (INTERNALERROR) with no new test file to exclude"
            status = "INCOMPLETE"
            break
        status_reason = None
        status = "COMPLETE" if rc in (_OK, 1, 2, _NO_TESTS) else "INCOMPLETE"
        if rc not in (_OK, 1, 2, _NO_TESTS):
            status_reason = f"pytest exited {rc} (usage/internal error) with no identifiable offender"
        elif rc in (1, 2) and last.get("collected", 0) == 0:
            # pytest failed before it collected anything *and* the error names no
            # test file (e.g. "ERROR ..\\..\\..\\.. - FileNotFoundError"): the
            # measurement did not happen, so 0 must not be published as the count.
            errs = error_lines(out)
            names_a_file = any(re.search(r"\.py\b", ln) for ln in errs)
            if errs and not names_a_file:
                status = "INCOMPLETE"
                status_reason = ("pytest could not collect the session (error names no test file): "
                                 + errs[0])
        break

    out = last.pop("_output", "")
    errors = error_lines(out)
    record = {
        "tests_dir": tests_dir,
        "test_files_on_disk": (1 if Path(tests_dir).is_file()
                               else len(list(Path(tests_dir).rglob("test_*.py")))),
        "collected": last.get("collected", 0),
        "errors": last.get("errors", 0),
        "error_lines": errors,
        "aborted_files": aborted,
        "pytest_invocations": attempts,
        "runtime_s": round(elapsed, 2),
        "raw_summary": last.get("raw_summary", ""),
        "status": status,
        "status_reason": status_reason,
        "excluded_from_count": list(ignores),
    }
    # The summary count and the printed ERROR lines should agree; record both so
    # a mismatch is visible instead of being averaged away.
    record["error_line_count"] = len(errors)
    return record


def collect_guard(python: str, guard_files: list[str], budget: float) -> dict:
    if not guard_files:
        return {}
    rc, out, dt = _run_collect(python, list(guard_files), [], budget)
    counts = parse_pytest_counts(out)
    return {
        "selected": counts.get("collected", 0),
        "errors": counts.get("errors", 0),
        "raw_summary": counts.get("raw_summary", ""),
        "runtime_s": round(dt, 2),
        "exit_code": rc,
    }


def parse_guard_log(path: str) -> dict:
    if not path or not os.path.exists(path):
        return {}
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    counts = parse_pytest_counts(text)
    return {
        "passed": counts["passed"],
        "failed": counts["failed"],
        "skipped": counts["skipped"],
        "deselected": counts["deselected"],
        "errors": counts["errors"],
        "raw_summary": counts["raw_summary"],
    }


def _print_report(rec: dict) -> None:
    print("=== Test scope: collect-only (nothing executed) ===")
    label = rec["tests_dir"].rstrip("/")
    if Path(label).is_file():
        label = str(Path(label).parent).rstrip("/") or "."
    print(f"test files under {label}/  : {rec['test_files_on_disk']}")
    print(f"tests collected         : {rec['collected']}")
    print(f"collection errors       : {rec['errors']} "
          f"({rec['error_line_count']} ERROR lines printed by pytest)")
    print(f"session-aborting files  : {len(rec['aborted_files'])} (excluded, listed below)")
    print(f"pytest invocations      : {rec['pytest_invocations']}")
    print(f"collect-only runtime    : {rec['runtime_s']}s")
    print(f"pytest summary          : {rec['raw_summary']}")

    guard = rec.get("guard") or {}
    if guard:
        print("")
        print("--- consistency guards ---")
        print(f"selected                : {guard.get('selected')}")
        run = rec.get("guard_run") or {}
        if run:
            print(f"passed                  : {run.get('passed')}")
            print(f"failed                  : {run.get('failed')}")
            print(f"skipped                 : {run.get('skipped')}")
            print(f"deselected              : {run.get('deselected')}")
            print(f"pytest summary          : {run.get('raw_summary')}")

    if rec["error_lines"]:
        print("")
        print(f"--- collection errors ({len(rec['error_lines'])}) ---")
        for line in rec["error_lines"]:
            print(line)

    if rec["aborted_files"]:
        print("")
        print(f"--- files whose import aborts the pytest session ({len(rec['aborted_files'])}) ---")
        for row in rec["aborted_files"]:
            print(f"{row['file']}  ({row['reason']})")

    print("")
    print(f"TEST SCOPE: {rec['collected']} collected / {rec['errors']} collection errors / "
          f"{len(rec['aborted_files'])} session-aborting files / {rec['runtime_s']}s")
    print(f"STATUS: {rec['status']}" + (f" -- {rec['status_reason']}" if rec.get("status_reason") else ""))


def _markdown(rec: dict, error_limit: int) -> str:
    guard = rec.get("guard") or {}
    run = rec.get("guard_run") or {}
    rows = [
        ("consistency guards selected", guard.get("selected", "unknown")),
        ("consistency guards passed", run.get("passed", "unknown")),
        ("consistency guards failed", run.get("failed", "unknown")),
        ("consistency guards deselected", run.get("deselected", "unknown")),
        ("test files under `tests/` (recursive `test_*.py`)", rec["test_files_on_disk"]),
        ("tests collected (`--collect-only tests/`)", rec["collected"]),
        ("collection errors", rec["errors"]),
        ("session-aborting files (excluded from count)", len(rec["aborted_files"])),
        ("collect-only runtime", f"{rec['runtime_s']}s"),
        ("measurement status", rec["status"]),
    ]
    lines = ["## Test scope", "", "| metric | value |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in rows]
    lines.append("")
    lines.append(f"pytest summary line: `{rec['raw_summary']}`")
    if rec.get("status_reason"):
        lines.append("")
        lines.append(f"> **INCOMPLETE**: {rec['status_reason']}")
    if rec["error_lines"]:
        lines.append("")
        lines.append(f"### Collection errors ({len(rec['error_lines'])})")
        lines.append("")
        lines.append("```")
        lines += rec["error_lines"][:error_limit]
        if len(rec["error_lines"]) > error_limit:
            lines.append(f"... {len(rec['error_lines']) - error_limit} more (see the step log)")
        lines.append("```")
    if rec["aborted_files"]:
        lines.append("")
        lines.append("### Files whose import aborts the pytest session")
        lines.append("")
        for row in rec["aborted_files"]:
            lines.append(f"- `{row['file']}` — {row['reason']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--collect-only", action="store_true", required=False,
                    help="required mode flag: measure the tree, execute nothing "
                         "(mirrors the pytest flag this tool wraps)")
    ap.add_argument("target", nargs="?", default="tests",
                    help="the tests directory or file to measure (default: tests)")
    ap.add_argument("--guard-file", nargs="*", default=[],
                    help="the files the gate executes; collected separately to report `selected`")
    ap.add_argument("--guard-log", default="", help="captured stdout of the guard pytest run")
    ap.add_argument("--json", dest="json_path", default="")
    ap.add_argument("--summary-file", default="",
                    help="append the markdown summary to this file ($GITHUB_STEP_SUMMARY)")
    ap.add_argument("--error-limit", type=int, default=40,
                    help="collection errors listed in the markdown summary")
    ap.add_argument("--max-aborts", type=int, default=12)
    ap.add_argument("--budget-seconds", type=float, default=240.0)
    ap.add_argument("--python", default=sys.executable)
    args = ap.parse_args(argv)
    if not args.collect_only:
        print("ERROR: this tool only measures; pass --collect-only <target> "
              "(it never executes a test).", file=sys.stderr)
        return 4

    rec = collect_tree(args.python, args.target, args.max_aborts, args.budget_seconds)
    rec["guard"] = collect_guard(args.python, args.guard_file, min(60.0, args.budget_seconds))
    rec["guard_run"] = parse_guard_log(args.guard_log)

    _print_report(rec)

    if args.json_path:
        Path(args.json_path).write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    if args.summary_file:
        with open(args.summary_file, "a", encoding="utf-8") as fh:
            fh.write(_markdown(rec, args.error_limit))

    return 0 if rec["status"] == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
