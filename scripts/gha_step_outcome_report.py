#!/usr/bin/env python3
"""Report masked step failures inside otherwise-green GitHub Actions runs.

The gap this closes
-------------------
`continue-on-error: true` lets a step exit non-zero while the job — and the whole
workflow run — still conclude ``success``. The bug ships as a green badge and
nobody looks. The production case that motivated this tool: ``alpha-engine-live.yml``
exported ``DB_PASS`` while the script read ``AUDIT_DB_PASS``, so every run
authenticated with the literal default and got MySQL 1045 Access denied, for
months, inside a green run.

Why this tool scans logs (measured, not assumed)
------------------------------------------------
The REST jobs endpoint does **not** expose these masked failures: a step that
failed under ``continue-on-error`` is reported with ``"conclusion": "success"``
and there is no ``outcome`` field on steps in either
``GET /repos/{owner}/{repo}/actions/runs/{run_id}/jobs`` or
``GET /repos/{owner}/{repo}/actions/jobs/{job_id}``. Verified against this repo:
run 46784614232 (Audit Drift Telemetry) shows every step ``conclusion=success``
while its log contains ``##[error]Process completed with exit code 1.`` for the
``pending_spa_scan.py`` step. The only place the failure is visible is the
runner log, so this tool downloads ``/repos/{owner}/{repo}/actions/runs/{run_id}/logs``
(a zip) and scans it.

What it reports
---------------
1. *Masked step failures* — a step whose log shows ``##[error]`` / ``::error`` /
   ``Process completed with exit code N`` while the enclosing job concluded
   ``success`` (the ``continue-on-error`` silent-green case).
2. *Step failures inside successful jobs* — a step whose jobs-endpoint
   ``conclusion`` is ``failure``/``timed_out``/``cancelled`` while its job
   concluded ``success`` (skipped-required-step and similar false greens).
3. *Jobs that failed inside a successful run* — a job concluded ``failure``/
   ``timed_out`` while the run concluded ``success`` (orphan/leaf job failures).

Usage
-----
    python scripts/gha_step_outcome_report.py --repo owner/name --run-id 12345
    python scripts/gha_step_outcome_report.py --repo owner/name --workflow .github/workflows/x.yml
    python scripts/gha_step_outcome_report.py --repo owner/name --run-id 1 --strict

Env
---
    GITHUB_TOKEN / GH_TOKEN   required (or pass --token)
    GITHUB_STEP_SUMMARY       if set, a "Masked step failures" markdown section
                              is appended.

Exit codes
----------
    0   report produced (masked failures may or may not exist)
    1   --strict and at least one masked failure exists
    2   usage/operational error (missing token, unknown run, malformed repo)
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import zipfile
from typing import Any, Dict, List, Optional, Tuple

API = "https://api.github.com"

# Steps counted as "failed" for the jobs-endpoint signals.
STEP_FAIL_CONCLUSIONS = {"failure", "timed_out", "cancelled"}
# Jobs counted as "failed" for the run-is-green-but-job-failed signal.
JOB_FAIL_CONCLUSIONS = {"failure", "timed_out", "cancelled"}

# Failure evidence in a raw runner log. Real errors are emitted by the runner or
# the workflow-command toolchain at the START of a line (after the timestamp
# prefix); anchoring here avoids matching `echo "::error ..."` string literals
# that merely appear inside a step's displayed script source.
_TS_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}T[\d:.]+Z\s*")


def _is_error_line(line: str) -> bool:
    return line.startswith("##[error]") or line.startswith("::error")


# --------------------------------------------------------------------------- #
# HTTP (stdlib urllib only — no new dependency)
# --------------------------------------------------------------------------- #
def _http_get(url: str, token: str, timeout: int = 60) -> Tuple[int, Optional[Any]]:
    """Return (status_code, parsed_json) or (status_code, None)."""
    req = __import__("urllib.request").request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "gha-step-outcome-report/1.0",
        },
    )
    try:
        with __import__("urllib.request").request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except __import__("urllib.error").error.HTTPError as e:
        return e.code, None
    except Exception:
        return 0, None
    try:
        return 200, json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return 200, None


def fetch_jobs(token: str, repo: str, run_id: int) -> List[Dict[str, Any]]:
    """Fetch every job for a run, following pagination."""
    jobs: List[Dict[str, Any]] = []
    for page in range(1, 101):  # hard cap: 100 * 100 = 10k jobs, far beyond any run
        status, body = _http_get(
            f"{API}/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100&page={page}",
            token,
        )
        if status != 200 or not body:
            break
        batch = body.get("jobs") or []
        jobs.extend(batch)
        if len(batch) < 100:
            break
    return jobs


def fetch_run(token: str, repo: str, run_id: int) -> Optional[Dict[str, Any]]:
    status, body = _http_get(f"{API}/repos/{repo}/actions/runs/{run_id}", token)
    if status != 200:
        return None
    return body


def resolve_workflow_latest_run(token: str, repo: str, workflow: str) -> Optional[Dict[str, Any]]:
    """Map a workflow file (basename or full path) to its latest run."""
    status, body = _http_get(f"{API}/repos/{repo}/actions/workflows?per_page=100", token)
    if status != 200 or not body:
        return None
    wf_target = workflow.rstrip("/")
    match = None
    for wf in body.get("workflows") or []:
        path = wf.get("path") or ""
        if path == wf_target or path.endswith(wf_target) or path.endswith("/" + wf_target):
            match = wf
            break
        if os.path.basename(path) == os.path.basename(wf_target):
            match = wf  # keep last (first) basename match as fallback
    if match is None:
        return None
    wf_id = match.get("id")
    status, body = _http_get(
        f"{API}/repos/{repo}/actions/workflows/{wf_id}/runs?per_page=1", token
    )
    if status != 200 or not body:
        return None
    runs = body.get("workflow_runs") or []
    return runs[0] if runs else None


def fetch_log_zip(token: str, repo: str, run_id: int) -> Optional[zipfile.ZipFile]:
    status_code = 0
    try:
        req = __import__("urllib.request").request.Request(
            f"{API}/repos/{repo}/actions/runs/{run_id}/logs",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "gha-step-outcome-report/1.0",
            },
        )
        with __import__("urllib.request").request.urlopen(req, timeout=120) as resp:
            status_code = resp.status
            blob = resp.read()
    except __import__("urllib.error").error.HTTPError as e:
        status_code = e.code
        blob = b""
    except Exception:
        return None
    if status_code != 200 or not blob:
        return None
    try:
        return zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile:
        return None


# --------------------------------------------------------------------------- #
# Pure analysis (unit-testable, no network)
# --------------------------------------------------------------------------- #
def analyze_jobs(jobs: List[Dict[str, Any]], run_conclusion: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    """Detect masked failures from the jobs-endpoint shape alone.

    ``jobs`` is the parsed ``jobs`` array from
    ``GET /repos/{owner}/{repo}/actions/runs/{run_id}/jobs``. Returns a dict with
    ``masked_steps`` (step failure inside a successful job) and ``failed_jobs``
    (job failure while the run concluded success).
    """
    masked_steps: List[Dict[str, Any]] = []
    failed_jobs: List[Dict[str, Any]] = []
    for job in jobs:
        jname = job.get("name") or "?"
        jconcl = job.get("conclusion")
        jurl = job.get("html_url") or ""
        for step in job.get("steps") or []:
            sconcl = step.get("conclusion")
            if sconcl in STEP_FAIL_CONCLUSIONS and jconcl == "success":
                masked_steps.append(
                    {
                        "job": jname,
                        "step": step.get("name") or "?",
                        "conclusion": sconcl,
                        "evidence": "",
                        "url": jurl,
                    }
                )
        if jconcl in JOB_FAIL_CONCLUSIONS and run_conclusion == "success":
            failed_jobs.append(
                {"job": jname, "conclusion": jconcl, "evidence": "", "url": jurl}
            )
    return {"masked_steps": masked_steps, "failed_jobs": failed_jobs}


def strict_exit(findings: Dict[str, List[Dict[str, Any]]]) -> int:
    """Exit code for --strict: 1 when any masked failure exists, else 0."""
    return 1 if (findings["masked_steps"] or findings["failed_jobs"]) else 0


# --------------------------------------------------------------------------- #
# Log scanning (the actual continue-on-error detector)
# --------------------------------------------------------------------------- #
def _job_by_name(jobs: List[Dict[str, Any]], filename: str) -> Optional[Dict[str, Any]]:
    """Attribute a log file to a job by filename substring match."""
    low = filename.lower()
    for job in jobs:
        name = (job.get("name") or "").lower()
        if name and name in low:
            return job
    return None


def scan_logs(zf: zipfile.ZipFile, jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return masked step failures found in a run's raw logs.

    Only failures inside jobs that concluded ``success`` are returned — a job
    that already concluded ``failure`` is red on its own and needs no masking
    report. The step is identified by the most recent ``##[group]Run <command>``
    block; the evidence is the full error line (timestamp stripped).
    """
    findings: List[Dict[str, Any]] = []
    seen: set = set()
    for info in zf.infolist():
        if info.is_dir() or info.file_size == 0 or info.file_size > 20 * 1024 * 1024:
            continue
        try:
            text = zf.read(info).decode("utf-8", errors="replace")
        except Exception:
            continue
        # Attribute the file to a job by filename; fall back to the job map key
        # embedded in the filename (GitHub names job logs "<idx>_<job>.txt").
        job = _job_by_name(jobs, info.filename)
        if job is None:
            stem = os.path.basename(info.filename).lower()
            for j in jobs:
                jname = (j.get("name") or "").lower()
                if jname and jname in stem:
                    job = j
                    break
        if job is None or job.get("conclusion") != "success":
            continue

        current_step = "?"
        for raw_line in text.splitlines():
            line = _TS_PREFIX.sub("", raw_line, count=1).strip()
            if line.startswith("##[group]Run "):
                current_step = line[len("##[group]Run "):].strip()
                continue
            if _is_error_line(line):
                key = (job.get("name"), current_step)
                if key in seen:
                    continue
                seen.add(key)
                findings.append(
                    {
                        "job": job.get("name") or "?",
                        "step": current_step,
                        "conclusion": "success",
                        "evidence": line[:200],
                        "url": job.get("html_url") or "",
                    }
                )
    return findings


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def _trunc(s: str, n: int = 200) -> str:
    return s if len(s) <= n else s[: n - 1] + "\u2026"


def render_table(masked_steps: List[Dict[str, Any]], failed_jobs: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    total = len(masked_steps) + len(failed_jobs)
    lines.append(f"Masked step failures: {total} "
                 f"({len(masked_steps)} masked step(s), {len(failed_jobs)} failed job(s))")
    if masked_steps:
        lines.append("")
        lines.append("MASKED STEPS (failed inside a job that concluded success):")
        for f in masked_steps:
            lines.append(
                f"  - job={f['job']!r} step={f['step']!r} "
                f"conclusion={f['conclusion']}"
                + (f"  evidence={f['evidence']!r}" if f.get("evidence") else "")
            )
    if failed_jobs:
        lines.append("")
        lines.append("FAILED JOBS (job failed while the RUN concluded success):")
        for f in failed_jobs:
            lines.append(f"  - job={f['job']!r} conclusion={f['conclusion']}")
    if not total:
        lines.append("  (none)")
    return "\n".join(lines)


def emit_warnings(masked_steps: List[Dict[str, Any]], failed_jobs: List[Dict[str, Any]]) -> None:
    for f in masked_steps:
        msg = _trunc(f"masked step failure in job '{f['job']}' step '{f['step']}'"
                     + (f" ({f['evidence']})" if f.get("evidence") else ""))
        print(f"::warning::{msg}")
    for f in failed_jobs:
        msg = _trunc(f"job '{f['job']}' failed ({f['conclusion']}) while the run concluded success")
        print(f"::warning::{msg}")


def render_summary_markdown(masked_steps: List[Dict[str, Any]], failed_jobs: List[Dict[str, Any]],
                            repo: str, run_id: int) -> str:
    lines = [
        "## Masked step failures",
        "",
        f"> repo `{repo}`, run #{run_id}",
        "",
        "| type | job | step / conclusion | evidence |",
        "| --- | --- | --- | --- |",
    ]
    for f in masked_steps:
        lines.append(
            f"| masked step | {f['job']} | {f['step']} | {f.get('evidence') or '-'} |"
        )
    for f in failed_jobs:
        lines.append(
            f"| failed job | {f['job']} | conclusion={f['conclusion']} | - |"
        )
    if not masked_steps and not failed_jobs:
        lines.append("| _none_ | - | - | - |")
    return "\n".join(lines) + "\n"


def append_step_summary(markdown: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(markdown)
            fh.write("\n")
    except OSError:
        pass


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--run-id", type=int, default=None, help="workflow run id")
    ap.add_argument("--workflow", default=None, help="workflow file (take its latest run)")
    ap.add_argument("--token", default=None, help="GitHub token (or GITHUB_TOKEN/GH_TOKEN)")
    ap.add_argument("--strict", action="store_true", help="exit 1 when any masked failure exists")
    ap.add_argument("--no-logs", action="store_true", help="skip log download/scan")
    args = ap.parse_args(argv)

    token = args.token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("error: GITHUB_TOKEN (or --token) is required", file=sys.stderr)
        return 2
    if "/" not in args.repo:
        print("error: --repo must be 'owner/name'", file=sys.stderr)
        return 2
    if args.run_id is None and not args.workflow:
        print("error: provide --run-id or --workflow", file=sys.stderr)
        return 2

    # Resolve the run.
    run = None
    run_id = args.run_id
    if run_id is not None:
        run = fetch_run(token, args.repo, run_id)
        if run is None:
            print(f"error: run {run_id} not found in {args.repo}", file=sys.stderr)
            return 2
    else:
        run = resolve_workflow_latest_run(token, args.repo, args.workflow)
        if run is None:
            print(f"error: no run found for workflow {args.workflow!r} in {args.repo}", file=sys.stderr)
            return 2
        run_id = int(run.get("id") or 0)
        if not run_id:
            print(f"error: workflow run for {args.workflow!r} has no id", file=sys.stderr)
            return 2

    run_conclusion = (run or {}).get("conclusion")
    jobs = fetch_jobs(token, args.repo, run_id)
    if not jobs:
        print(f"No jobs found for run {run_id} (run conclusion={run_conclusion}). Nothing to report.")
        return 0

    findings = analyze_jobs(jobs, run_conclusion)

    if not args.no_logs:
        zf = fetch_log_zip(token, args.repo, run_id)
        if zf is not None:
            try:
                findings["masked_steps"].extend(scan_logs(zf, jobs))
            finally:
                zf.close()
        else:
            print("::notice::step-outcome-report: logs unavailable; log-based masking check skipped",
                  file=sys.stderr)

    masked_steps = findings["masked_steps"]
    failed_jobs = findings["failed_jobs"]

    print(f"run {run_id} ({args.repo}) run_conclusion={run_conclusion} "
          f"jobs={len(jobs)} masked_steps={len(masked_steps)} failed_jobs={len(failed_jobs)}")
    print(render_table(masked_steps, failed_jobs))
    emit_warnings(masked_steps, failed_jobs)
    append_step_summary(render_summary_markdown(masked_steps, failed_jobs, args.repo, run_id))

    if args.strict:
        return strict_exit(findings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
