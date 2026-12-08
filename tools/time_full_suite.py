#!/usr/bin/env python3
"""Time ONE full-suite pytest execution and publish what the run actually did.

WHY THIS EXISTS
`.github/workflows/verification-tests.yml` (Consistency Guards) measures what the
tree *contains*: `pytest --collect-only tests/` -- 9,377 tests in ~20 s, nothing
executed. What no workflow measured is how long those tests take to *run*, and
that number is the only one that decides whether a full-suite job can block a
merge. This tool produces it in one pass and publishes three things:

  1. the wall-clock duration (measured here, not read from pytest's own clock),
  2. pytest's own summary line, verbatim (`N passed, M failed, K skipped, ...`),
  3. every failure classified as ENVIRONMENT / ASSERTION / OTHER, deduped by
     exception class, so a red run is a finding instead of a wall of text.

It is deliberately NOT a gate. Exit codes describe the measurement, not a verdict:

  0  measurement produced, pytest exited 0
  1  measurement produced, pytest exited non-zero (the failures are the finding)
  2  the wall-clock budget was exceeded; pytest was killed and the partial log parsed
  3  no measurement: pytest produced neither a summary line nor a failure line

The caller (.github/workflows/full-suite-timing.yml) is `continue-on-error: true`
and emits a `::warning` on every non-zero code, so a red run is visible without
being able to block anything.

WHY `--tb=line`
The selection and the summary line are identical to the plain command; `--tb=line`
changes traceback FORMATTING only. Without it a 9k-test run prints full tracebacks
for every failure (tens of MB of log) and buries the class of each failure. The
jobs summary and this tool both print the exact argv used, so the substitution is
never implicit.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys
import time
from typing import Iterable

SCHEMA_VERSION = 1

# pytest's summary line, e.g.
#   = 1 failed, 9586 passed, 67 skipped, 87 deselected, 2 xfailed, 4 warnings in 250.59s (0:04:10) =
#   === 12 passed in 0.42s ===
#   === no tests ran in 0.01s ===
_COUNT_TOKEN = re.compile(
    r"(\d+)\s+(passed|failed|errors?|skipped|deselected|xfailed|xpassed|warnings?)\b"
)
_SUMMARY_IN = re.compile(r"(?P<counts>.*?)\bin\s+(?P<seconds>\d+(?:\.\d+)?)s\b")

# `--tb=line` short summary entries. The detail is everything after the first
# " - ", because pytest joins the node id and the exception with " - " while the
# exception message itself may contain " - ".
_FAIL_LINE = re.compile(r"^(?P<kind>FAILED|ERROR)\s+(?P<nodeid>\S+?)(?:\s+-\s+(?P<detail>.*))?$")

# Failures caused by the machine rather than by the code. Kept small and explicit:
# a class that is not clearly environmental lands in "other" instead of being
# waved through as the code's fault (or the reverse).
ENVIRONMENT_CLASSES = frozenset({
    "ModuleNotFoundError",
    "ImportError",
    "FileNotFoundError",
    "PermissionError",
    "ConnectionError",
    "ConnectionRefusedError",
    "ConnectionResetError",
    "TimeoutError",
    "TimeoutExpired",
    "CalledProcessError",
    "OSError",
    "IOError",
    "MemoryError",
    "SSLError",
    "HTTPError",
    "RequestException",
    "OperationalError",
    "InterfaceError",
    "MaxRetryError",
    "NewConnectionError",
    "NameResolutionError",
    "ProxyError",
    "IsADirectoryError",
    "NotADirectoryError",
    "BrokenPipeError",
})

# Same idea for messages: some environment failures surface as a generic
# exception whose text names the missing machine resource.
ENVIRONMENT_MARKERS = (
    "No module named",
    "Can't connect to MySQL server",
    "Access denied for user",
    "Unknown MySQL server host",
    "Temporary failure in name resolution",
    "Connection refused",
    "Read-only file system",
    "No space left on device",
    "Network is unreachable",
    "urlopen error",
    "Max retries exceeded",
    "nodename nor servname",
)

ASSERTION_CLASSES = frozenset({"AssertionError", "Failed", "Assertexception"})

# The three published buckets, in report order.
BUCKETS = ("environment", "assertion", "other")

_CLASS_RE = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Exit|Timeout|Interrupt|Failed))\b")

# `----------------- ERROR collecting tests/test_bad.py -------------------`
# pytest's short summary prints a collection ERROR with NO detail, so the class
# has to be read from the traceback block pytest printed above it. Without this
# every collection error would bucket as "other/Unknown" and a missing module
# would be reported as a code defect.
_ERROR_HEADER = re.compile(r"^_+\s+ERROR(?: collecting)?\s+(?P<nodeid>\S+?)\s+_+$")
_INTERRUPTED = re.compile(r"^!+\s+Interrupted:\s+(?P<n>\d+)\s+errors?\s+during\s+collection", re.M)


def parse_summary_line(text: str) -> tuple[str | None, dict[str, int], float | None]:
    """Return (summary line, counts, pytest-reported seconds) from captured output.

    The summary is the LAST line that both carries a `<n> <status>` token and ends
    with `in <x>s`: a crashing test can print a pytest-looking line earlier, and
    the final summary is the one that describes the whole session.
    """
    best: tuple[str, dict[str, int], float] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if " in " not in line:
            continue
        m_in = _SUMMARY_IN.search(line)
        if not m_in:
            continue
        counts: dict[str, int] = {}
        for n, k in _COUNT_TOKEN.findall(line):
            key = _canon(k)
            counts[key] = counts.get(key, 0) + int(n)
        if not counts and "no tests ran" not in line:
            continue
        best = (line.strip("= ").strip(), counts, float(m_in.group("seconds")))
    if best is None:
        return None, {}, None
    return best


def _canon(status: str) -> str:
    status = status.lower()
    if status.startswith("error"):
        return "error"
    if status.startswith("warning"):
        return "warning"
    return status


def parse_interrupted(text: str) -> int | None:
    """Number of collection errors that aborted the session, if it did.

    A collection error makes pytest print `!!! Interrupted: N errors during
    collection !!!` and stop. The session's duration then covers collection of
    the files before the abort -- it is NOT the suite's runtime, and publishing
    it as one would be the same mistake as counting only 59 collected tests.
    """
    m = _INTERRUPTED.search(text)
    return int(m.group("n")) if m else None


def collection_error_details(text: str) -> dict[str, str]:
    """nodeid -> detail for collection errors, read from their traceback blocks."""
    found: dict[str, str] = {}
    current: str | None = None
    for raw in text.splitlines():
        line = raw.rstrip()
        header = _ERROR_HEADER.match(line)
        if header:
            current = header.group("nodeid")
            found.setdefault(current, "")
            continue
        if current is None:
            continue
        stripped = line.strip()
        if stripped.startswith("E   "):
            detail = stripped[4:].strip()
            if detail and not found.get(current):
                found[current] = detail
            continue
        if stripped.startswith("====") or stripped.startswith("____"):
            current = None
    return {k: v for k, v in found.items() if v}


def parse_failures(text: str) -> list[dict]:
    """Return [{kind, nodeid, detail, cls}] for every FAILED/ERROR summary entry."""
    details = collection_error_details(text)
    out: list[dict] = []
    for raw in text.splitlines():
        line = raw.strip()
        m = _FAIL_LINE.match(line)
        if not m:
            continue
        nodeid = m.group("nodeid")
        detail = (m.group("detail") or "").strip()
        if not detail:
            # Collection errors carry no detail in the short summary; the class
            # is in the traceback block. Match exactly first, then by suffix
            # (the header can hold an absolute path).
            detail = details.get(nodeid, "")
            if not detail:
                for key, value in details.items():
                    if key.endswith(nodeid) or nodeid.endswith(key):
                        detail = value
                        break
        out.append({
            "kind": m.group("kind"),
            "nodeid": nodeid,
            "detail": detail,
            "cls": exception_class(detail),
        })
    return out


def exception_class(detail: str) -> str:
    """Best-effort exception class for one short-summary detail string."""
    detail = (detail or "").strip()
    if not detail:
        return "Unknown"
    m = _CLASS_RE.match(detail)
    if m:
        return m.group(1)
    if detail.startswith("assert ") or detail.startswith("assert("):
        return "AssertionError"
    return "Unknown"


def bucket_for(entry: dict) -> str:
    """environment / assertion / other for one parsed failure."""
    cls = entry.get("cls") or "Unknown"
    detail = entry.get("detail") or ""
    if cls in ENVIRONMENT_CLASSES or any(marker in detail for marker in ENVIRONMENT_MARKERS):
        return "environment"
    if cls in ASSERTION_CLASSES or detail.startswith("assert "):
        return "assertion"
    return "other"


def classify(failures: Iterable[dict]) -> dict:
    """Bucket + per-class counts for a list of parsed failures."""
    buckets = {b: [] for b in BUCKETS}
    classes: dict[str, dict] = {}
    for f in failures:
        b = bucket_for(f)
        buckets[b].append(f)
        c = classes.setdefault(f["cls"], {"count": 0, "bucket": b, "example": None})
        c["count"] += 1
        if c["example"] is None:
            c["example"] = _format_failure(f)
    return {
        "total": sum(len(v) for v in buckets.values()),
        "buckets": {b: len(v) for b, v in buckets.items()},
        "classes": dict(sorted(classes.items(), key=lambda kv: (-kv[1]["count"], kv[0]))),
    }


def _format_failure(f: dict) -> str:
    detail = f" - {f['detail']}" if f["detail"] else ""
    return f"{f['kind']} {f['nodeid']}{detail}"


def dedupe_examples(failures: Iterable[dict], limit: int = 20) -> list[dict]:
    """First `limit` failures, deduped by exception class (first occurrence wins)."""
    seen: set[str] = set()
    out: list[dict] = []
    for f in failures:
        if f["cls"] in seen:
            continue
        seen.add(f["cls"])
        out.append(f)
        if len(out) >= limit:
            break
    return out


def human_duration(seconds: float) -> str:
    seconds = float(seconds)
    if seconds < 60:
        return f"{seconds:.1f} s"
    m, s = divmod(int(round(seconds)), 60)
    if m < 60:
        return f"{m} m {s:02d} s ({seconds:.1f} s)"
    h, m = divmod(m, 60)
    return f"{h} h {m:02d} m ({seconds:.1f} s)"


def build_command(target: str, extra: Iterable[str] = ()) -> list[str]:
    """The measured command: the card's pytest invocation plus --tb=line."""
    return [
        sys.executable, "-m", "pytest", target,
        "-q", "-p", "no:cacheprovider", "--tb=line",
        *extra,
    ]


def measure(cmd: list[str], budget_seconds: float, log_path: str) -> dict:
    """Run `cmd`, streaming output to `log_path`; kill it at the budget."""
    started = time.monotonic()
    timed_out = False
    # PYTHONUNBUFFERED so a run killed at the budget still leaves the output it
    # had produced: block-buffered stdout would lose the partial log with the
    # process, and the partial log is the only evidence a timeout run has.
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    with open(log_path, "w", encoding="utf-8", errors="replace") as log:
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, text=True, env=env)
        try:
            exit_code = proc.wait(timeout=budget_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:  # pragma: no cover - kill is not SIGKILL on Windows
                proc.terminate()
            exit_code = proc.returncode if proc.returncode is not None else -1
    duration = time.monotonic() - started
    with open(log_path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    return {
        "command": cmd,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "duration_s": round(duration, 2),
        "output": text,
        "log_path": log_path,
    }


def build_result(run: dict, target: str, budget_seconds: float) -> dict:
    """Turn a raw run into the published result (pure; unit-tested)."""
    output = run.get("output") or ""
    summary_line, counts, pytest_seconds = parse_summary_line(output)
    failures = parse_failures(output)
    classification = classify(failures)
    examples = dedupe_examples(failures)
    interrupted = parse_interrupted(output)
    rc = run.get("exit_code")

    if run.get("timed_out"):
        status_rc = 2
    elif interrupted is not None:
        # Collection aborted: the duration is not a suite runtime.
        status_rc = 3
    elif summary_line is None and not failures:
        status_rc = 3
    elif counts.get("failed", 0) or counts.get("error", 0) or (rc not in (0, None)):
        status_rc = 1
    else:
        status_rc = 0

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target": target,
        "command": run.get("command"),
        "python": sys.version.split()[0],
        "budget_seconds": budget_seconds,
        "duration_s": run.get("duration_s"),
        "duration_human": human_duration(run.get("duration_s") or 0.0),
        "exit_code": rc,
        "timed_out": bool(run.get("timed_out")),
        "pytest_summary_line": summary_line,
        "pytest_reported_seconds": pytest_seconds,
        "interrupted_at_collection": interrupted,
        "counts": counts,
        "failures": classification,
        "examples": examples,
        "status_rc": status_rc,
        "log_path": run.get("log_path"),
    }


def shell_join(cmd: Iterable[str]) -> str:
    return " ".join(part if re.fullmatch(r"[\w@%+=:,./\\-]+", part) else f"'{part}'" for part in cmd)


def render_summary(result: dict, max_examples: int = 20) -> str:
    """The job-summary markdown (also printed to stdout, so it reaches the log)."""
    counts = result.get("counts") or {}
    faces = result.get("failures") or {"total": 0, "buckets": {b: 0 for b in BUCKETS}, "classes": {}}
    lines: list[str] = []
    lines.append("## Full-suite timing (measurement, not a gate)")
    lines.append("")
    lines.append("| | |")
    lines.append("| --- | --- |")
    lines.append(f"| target | `{result.get('target')}` |")
    lines.append(f"| command | `{shell_join(result.get('command') or [])}` |")
    lines.append(f"| **wall clock** | **{result.get('duration_human')}** |")
    lines.append(f"| pytest summary | `{result.get('pytest_summary_line') or 'none produced'}` |")
    if counts:
        lines.append("| pytest counts | " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + " |")
    lines.append(f"| exit code | `{result.get('exit_code')}` |")
    lines.append(f"| budget | {result.get('budget_seconds')} s (hard stop) |")
    lines.append(f"| timed out | {'**yes**' if result.get('timed_out') else 'no'} |")
    if result.get("interrupted_at_collection") is not None:
        lines.append(f"| collection aborted | **yes** ({result['interrupted_at_collection']} error(s)) |")
    lines.append("")
    if result.get("interrupted_at_collection") is not None:
        lines.append("> **The session was interrupted during collection, so this duration is NOT the "
                     "suite's runtime.** pytest stops the whole session on a collection error; the "
                     "wall clock above covers only the files collected before the abort. Fix the "
                     "collection error (class below) before quoting any full-suite duration.")
        lines.append("")
    lines.append("### Failures by class")
    lines.append("")
    lines.append("| bucket | failures | exception classes |")
    lines.append("| --- | --- | --- |")
    for b in BUCKETS:
        cls = [f"`{name}` ({info['count']})" for name, info in (faces.get("classes") or {}).items()
               if info.get("bucket") == b]
        lines.append(f"| {b} | {faces.get('buckets', {}).get(b, 0)} | {', '.join(cls) if cls else '-'} |")
    lines.append("")
    lines.append(f"total failing/erroring tests: **{faces.get('total', 0)}**")
    lines.append("")
    if result.get("examples"):
        lines.append(f"### First failures, deduped by exception class (max {max_examples})")
        lines.append("")
        for f in result["examples"]:
            entry = f'- `{bucket_for(f)}` / `{f["cls"]}` — `{_format_failure(f)}`'
            lines.append(entry if len(entry) < 500 else entry[:497] + "...`")
        lines.append("")
    lines.append("### Method and caveats")
    lines.append("")
    lines.append("- CI installs `requirements.txt` before this run; that install is what makes collection clean. "
                 "Locally, without those dependencies, the same tree yields **8,148 collected + 116 collection "
                 "errors** — local numbers are not CI's, and this measurement is taken on a CI runner.")
    lines.append("- `--tb=line` changes traceback *formatting* only; the selected tests and pytest's summary line "
                 "are identical to `pytest tests/ -q -p no:cacheprovider`.")
    lines.append("- Buckets: `environment` = missing module, unreachable service, unreadable file, timeout; "
                 "`assertion` = `AssertionError`/`pytest.fail`; `other` = any other exception (code defect). "
                 "The rule is in `tools/time_full_suite.py` (`ENVIRONMENT_CLASSES` / `ENVIRONMENT_MARKERS`).")
    lines.append("- Non-blocking by design: `continue-on-error: true`, its own `concurrency.group`, "
                 "and a `::warning` on every non-zero measurement code.")
    lines.append("")
    return "\n".join(lines)


def write_json(path: str, result: dict) -> None:
    payload = {k: v for k, v in result.items() if k != "output"}
    payload["examples"] = payload.get("examples") or []
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")


def append_summary(path: str, markdown: str) -> None:
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(markdown)
        if not markdown.endswith("\n"):
            fh.write("\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Time one full-suite pytest run and publish the measurement.")
    ap.add_argument("--target", default="tests/", help="pytest target (default: tests/)")
    ap.add_argument("--budget-seconds", type=float, default=1440.0,
                    help="wall-clock budget; pytest is killed at this point (default 1440, under `timeout 1500`)")
    ap.add_argument("--json", default="full_suite_timing.json", help="machine-readable result path")
    ap.add_argument("--summary-file", default="", help="append the markdown to this file (GITHUB_STEP_SUMMARY)")
    ap.add_argument("--markdown-file", default="",
                    help="also write the markdown here; a LATER step cannot read the "
                         "previous step's $GITHUB_STEP_SUMMARY (it is per-step)")
    ap.add_argument("--log-file", default="", help="captured pytest output (default: alongside --json)")
    ap.add_argument("--max-examples", type=int, default=20)
    ap.add_argument("--pytest-arg", action="append", default=[], help="extra pytest argument (repeatable)")
    args = ap.parse_args(argv)

    log_path = args.log_file or os.path.splitext(args.json)[0] + ".log"
    cmd = build_command(args.target, args.pytest_arg)
    print(f"[timing] target: {args.target}")
    print(f"[timing] command: {shell_join(cmd)}")
    print(f"[timing] budget: {args.budget_seconds} s")

    run = measure(cmd, args.budget_seconds, log_path)
    result = build_result(run, args.target, args.budget_seconds)

    markdown = render_summary(result, args.max_examples)
    print(markdown)
    print(f"[timing] exit code {result['exit_code']}, wall clock {result['duration_human']}, "
          f"timed_out={result['timed_out']}, failures={result['failures']['total']}")
    print(f"[timing] pytest log: {log_path}")

    write_json(args.json, result)
    if args.summary_file:
        append_summary(args.summary_file, markdown)
        print(f"[timing] job summary appended ({len(markdown)} bytes)")
    if args.markdown_file:
        with open(args.markdown_file, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(markdown)
        print(f"[timing] markdown copy: {args.markdown_file} ({len(markdown)} bytes)")
    return result["status_rc"]


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
