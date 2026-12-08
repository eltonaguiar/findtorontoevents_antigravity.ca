#!/usr/bin/env python3
"""Deterministically clear GitHub Actions workflows using cached job logs.

`run_jobs.conclusion == "success"` is NOT evidence of a healthy job. This repo
has at least one workflow (now-scanner) that reported success while every run
silently raised ModuleNotFoundError inside a broad `except` and printed
"Discord notify failed (non-fatal)". So a workflow is only cleared here when:

  1. every sampled recent run concluded `success`, AND
  2. every job in those runs concluded `success`, AND
  3. the cached job log contains no failure signature.

Anything that passes all three is CLEAN with evidence. Anything that fails (3)
is SUSPECT and stays on the to-review list. No model, no network, read-only.
"""
from __future__ import annotations

import gzip
import json
import os
import re
import sqlite3
import sys
from collections import defaultdict

DB = "reports/gha_tracker/gha_job_tracker.sqlite3"
OUT = "reports/gha_tracker/health_verify_2026-12-08.json"

# (regex, label, severity) - HIGH means "a success report you cannot trust"
SIGNATURES = [
    (re.compile(r"Traceback \(most recent call last\)"), "python-traceback", "HIGH"),
    (re.compile(r"ModuleNotFoundError|ImportError: cannot import"), "missing-module", "HIGH"),
    (re.compile(r"##\[error\]|::error::"), "workflow-error-annotation", "HIGH"),
    (re.compile(r"Process completed with exit code [1-9]"), "nonzero-exit", "HIGH"),
    (re.compile(r"error_perm|530 Login|Login denied|authentication failed", re.I), "ftp-auth", "HIGH"),
    (re.compile(r"\bNo such file or directory\b"), "missing-path", "HIGH"),
    (re.compile(r"sqlite3\.OperationalError|OperationalError: no such"), "db-schema", "HIGH"),
    (re.compile(r"KeyError:|ZeroDivisionError:|TypeError:|ValueError:"), "runtime-exception", "MED"),
    (re.compile(r"(\W|^)ERROR(\W|$)|\[ERROR\]|level=error"), "error-log-line", "MED"),
    (re.compile(r"failed (to|with)|non-fatal|swallowed|WARN: could not", re.I), "soft-failure", "LOW"),
]

SAMPLED_RUNS = 3

# The runner echoes the workflow's own `script:` heredoc into the log, so naive
# matching hits SOURCE CODE instead of output - e.g. `echo "::error::TOKEN is
# missing"` or `except ftplib.error_perm:`. Those are not failures. A real
# emitted annotation appears as `::error::message` with no shell/python quoting
# in front of it, so drop any line that is visibly source.
SOURCE_MARKERS = (
    'echo "::error::',
    'echo "##[error]',
    'print(f"::error::',
    'print("::error::',
    'print(f\'::error::',
    'except ftplib.error_perm',
    'except ftplib.all_errors',
    'except Exception as',
    "print('::error::",
    'print(f\'::error::',
    'python3 -c "',
)

# Lines whose payload (after the runner's timestamp) is a shell/python COMMENT
# are prose about failures, not failures. e.g.
#   "...# ModuleNotFoundError and `|| true` swallowed it. G8 then always reported"
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T[\d:.]+Z\s?")

# The runner writes ANSI colour escapes into the log (\x1b[36;1m). Left in, they
# sit between the timestamp and the payload, so a comment never starts at column
# zero and source lines are misread as real failures. Strip before any matching.
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def is_source_or_comment(line: str) -> bool:
    if any(m in line for m in SOURCE_MARKERS):
        return True
    return TIMESTAMP.sub("", line).lstrip().startswith("#")


def load(conn):
    runs = defaultdict(list)
    for run_id, path, conclusion, created, event in conn.execute(
        "SELECT run_id, path, conclusion, created_at, event FROM runs"
    ):
        runs[path].append((created or "", run_id, conclusion, event))
    for path in runs:
        runs[path].sort(reverse=True)
    jobs = defaultdict(list)
    for run_id, name, conclusion, log_path, log_bytes in conn.execute(
        "SELECT run_id, name, conclusion, log_path, log_bytes FROM run_jobs"
    ):
        jobs[run_id].append((name, conclusion, log_path, log_bytes))
    return runs, jobs


def scan_log(path):
    """Return list of (label, severity, matched_line) for a job log."""
    if not path or not os.path.exists(path):
        return None
    hits = []
    try:
        opener = gzip.open if path.endswith(".gz") else open
        with opener(path, "rt", errors="replace") as fh:
            for line in fh:
                line = ANSI.sub("", line)
                if not line.strip():
                    continue
                if is_source_or_comment(line):
                    continue
                for rx, label, sev in SIGNATURES:
                    if rx.search(line):
                        hits.append((label, sev, line.strip()[:160]))
                        break
                if len(hits) >= 12:
                    break
    except Exception as exc:  # unreadable log is not evidence of health
        return [("log-unreadable", "HIGH", "%s: %s" % (type(exc).__name__, exc))]
    return hits


def main():
    conn = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(DB), uri=True)
    runs, jobs = load(conn)
    wf_names = dict(conn.execute("SELECT path, name FROM workflows"))

    results = []
    for path, run_list in runs.items():
        sampled = run_list[:SAMPLED_RUNS]
        entry = {
            "workflow": path,
            "name": wf_names.get(path),
            "runs_sampled": len(sampled),
            "runs_success": sum(1 for r in sampled if r[2] == "success"),
            "newest": sampled[0][0] if sampled else None,
            "jobs": 0,
            "logs_scanned": 0,
            "signatures": [],
        }
        if not sampled or entry["runs_success"] != len(sampled):
            entry["status"] = "NOT-CLEARED"
            entry["reason"] = "not every sampled run succeeded"
            results.append(entry)
            continue

        job_conclusions = []
        for _created, run_id, _c, _e in sampled:
            for name, conclusion, log_path, _lb in jobs.get(run_id, []):
                entry["jobs"] += 1
                job_conclusions.append(conclusion)
                if conclusion != "success":
                    continue
                hits = scan_log(log_path)
                if hits is None:
                    continue
                entry["logs_scanned"] += 1
                for label, sev, line in hits:
                    if sev == "HIGH":
                        entry["signatures"].append(
                            {"job": name, "label": label, "line": line}
                        )

        if any(c != "success" for c in job_conclusions):
            entry["status"] = "NOT-CLEARED"
            entry["reason"] = "a sampled job did not conclude success"
        elif entry["logs_scanned"] == 0:
            entry["status"] = "NO-LOG"
            entry["reason"] = "no cached log to verify against"
        elif entry["signatures"]:
            entry["status"] = "SUSPECT"
            entry["reason"] = "log contains a high-severity failure signature"
        else:
            entry["status"] = "CLEAN"
            entry["reason"] = "runs success, jobs success, logs free of failure signatures"
        results.append(entry)

    counts = defaultdict(int)
    for r in results:
        counts[r["status"]] += 1

    summary = {
        "generated": __import__("datetime").datetime.utcnow().isoformat() + "Z",
        "db": DB,
        "workflows_tracked": len(results),
        "counts": dict(counts),
        "signature_hits_total": sum(len(r["signatures"]) for r in results),
        "results": sorted(
            results,
            key=lambda r: ({"SUSPECT": 0, "NOT-CLEARED": 1, "NO-LOG": 2, "CLEAN": 3}[r["status"]],
                           -(r["runs_success"])),
        ),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as fh:
        json.dump(summary, fh, indent=1)

    print("workflows tracked :", summary["workflows_tracked"])
    for k in ("CLEAN", "SUSPECT", "NOT-CLEARED", "NO-LOG"):
        print("  %-12s %d" % (k, counts.get(k, 0)))
    print("high-severity signature hits:", summary["signature_hits_total"])
    print("\nSUSPECT (silent failure hiding behind success):")
    for r in results:
        if r["status"] == "SUSPECT":
            labels = sorted({s["label"] for s in r["signatures"]})
            print("  %-58s %s" % (r["workflow"][-58:], ",".join(labels)))
    print("\nwrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
