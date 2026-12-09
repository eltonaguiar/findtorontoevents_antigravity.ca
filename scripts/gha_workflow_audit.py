#!/usr/bin/env python3
"""Workflow-level audit of the whole GitHub Actions estate.

The gap this closes
-------------------
`gh run list --limit 200` (and the failure guardian built on it) can only see
workflows that ran recently. It cannot see:

  * a workflow that has never run, or has not run since it was added
  * a workflow whose latest run is green while required jobs were skipped
  * a step that failed but was masked by `continue-on-error`
  * a workflow that emits `::error` annotations yet exits 0

Those are the four failure shapes that produce false greens. This script starts
from the workflow registry (so nothing is invisible), takes the latest run per
workflow on one branch, and only then spends API calls on jobs and logs.

Cost per audit (411 workflows in this repo): ~5 workflow-list calls, one
`runs?per_page=5` call per workflow, plus jobs/logs for the flagged set and a
bounded sample. That stays inside the 1,000 req/hour GITHUB_TOKEN budget.

Usage
-----
    GITHUB_TOKEN=... GITHUB_REPOSITORY=owner/repo python scripts/gha_workflow_audit.py
    python scripts/gha_workflow_audit.py --limit 20 --no-logs      # quick check
    python scripts/gha_workflow_audit.py --strict                  # exit 1 on HIGH

Env:
    GITHUB_TOKEN / GH_TOKEN      required
    GITHUB_REPOSITORY            required unless --repo
    AUDIT_BRANCH                 default "main"
    AUDIT_LOG_SAMPLE             successful runs to log-scan (default 25)
    AUDIT_JOB_SAMPLE             green runs to inspect jobs for (default 80)
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import statistics
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    import requests
except ImportError:  # pragma: no cover - CI installs it
    print("requests is required: pip install requests", file=sys.stderr)
    raise

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# One implementation of "which cron does this guard compare against", shared with
# the PR gate (scripts/schedule_guard_lint.py). Importable both as a script
# (scripts/ on sys.path) and as `scripts.gha_workflow_audit` from a test.
try:  # pragma: no cover - exercised by both import paths
    from schedule_guard_lint import scan_text
except ImportError:  # pragma: no cover
    from scripts.schedule_guard_lint import scan_text

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
API = "https://api.github.com"
BAD_CONCLUSIONS = {
    "failure",
    "timed_out",
    "action_required",
    "startup_failure",
    "cancelled",
}
# `stale` is a real API value but is assigned by GitHub, not a freshness policy.
<<<<<<< HEAD
<<<<<<< HEAD
HIGH_SEVERITY = {"FAILED", "STUCK", "STALE", "SILENT_ERROR", "FALSE_GREEN_JOBS", "DEAD_SCHEDULE_GUARD"}
MED_SEVERITY = {"SKIPPED_JOBS", "SKIPPED_LATEST", "NEVER_RUN", "LOG_UNAVAILABLE", "HEAD_UNCOVERED",
                "RUN_QUERY_FAILED", "JOBS_QUERY_FAILED"}
=======
HIGH_SEVERITY = {"FAILED", "STUCK", "STALE", "SILENT_ERROR", "MASKED_STEP_FAILURE", "FALSE_GREEN_JOBS", "DEAD_SCHEDULE_GUARD"}
MED_SEVERITY = {"SKIPPED_JOBS", "SKIPPED_LATEST", "NEVER_RUN", "LOG_UNAVAILABLE", "HEAD_UNCOVERED"}
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
HIGH_SEVERITY = {"FAILED", "STUCK", "STALE", "SILENT_ERROR", "FALSE_GREEN_JOBS", "DEAD_SCHEDULE_GUARD"}
MED_SEVERITY = {"SKIPPED_JOBS", "SKIPPED_LATEST", "NEVER_RUN", "LOG_UNAVAILABLE", "HEAD_UNCOVERED",
                "RUN_QUERY_FAILED", "JOBS_QUERY_FAILED"}
>>>>>>> origin/main
# A workflow record with no YAML on the branch can never be fixed in the repo: its
# red badge is permanent history. Keep it out of the failure counts.
GHOST_CODES = {"GHOST_RECORD", "GHOST_MANAGED"}
# Informational: expected by construction, kept out of the alert tiers.
INFO_CODES = {"SKIPPED_CONDITIONAL", "SUPERSEDED_CANCEL", "ONEOFF_DORMANT",
              "PR_ONLY_NEVER_RUN", "HEAD_UNCOVERED_PATHFILTERED", "MANUAL_NEVER_RUN"}

# Runner log lines are prefixed with an ISO timestamp, so anchored patterns only
# match after the prefix is stripped (see scan_logs).
TIMESTAMP_PREFIX = re.compile(r"^\[?\d{4}-\d{2}-\d{2}T[\d:.]+Z?\]?\s*")
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# The top-level trigger key may be quoted in YAML: `on:`, `'on':` and `"on":`
# are all valid, and `quant-auditor-fast-pr.yml` uses the single-quoted form.
# An unparsed key silently downgraded that PR-only workflow to NEVER_RUN.
ON_KEY = r"^['\"]?on['\"]?\s*:"
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
LOG_PATTERNS = [
    ("workflow_command_error", re.compile(r"^::error\b")),
    ("runner_error_marker", re.compile(r"^##\[error\]")),
    ("nonzero_exit", re.compile(r"Process completed with exit code ([1-9]\d*)\.")),
]
# Single-pass union; scanning 60 job logs line-by-line with three separate
# regexes is measurably slower than one alternation.
LOG_SCAN = re.compile(
    r"(?P<cmd>^::error\b)|(?P<marker>^##\[error\])|(?P<exit>Process completed with exit code [1-9]\d*\.)"
)
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# A monitor that quotes a marker it found prints it inside backticks
# (`- cause: `##[error]Process completed with exit code 1.``) or cites it with a
# grep-style `path:line:` prefix. Those are not runner events: counting them made
# gha-failure-digest flag itself for reporting failures it observed elsewhere
# (run 47751073079, run conclusion success). The guard ignores them and records
# them under IGNORED_MARKER_KEY so the exclusion is visible, not silent.
QUOTED_MARKER = re.compile(r"`\s*$")
REPORTER_ANNOTATION = re.compile(r"^[^\s:]+(?:\.[A-Za-z0-9]+)?:\d+:")
IGNORED_MARKER_KEY = "quoted_marker_ignored"
MAX_LOG_FILE_BYTES = 10 * 1024 * 1024
MAX_LOG_TOTAL_BYTES = 200 * 1024 * 1024

# The jobs and steps API cannot see the class `SILENT_ERROR` names: for a `run:`
# block whose last command succeeded, GitHub reports the step (and the job) as
# `success` with `outcome: None` even when the log carries `##[error]`. That is
# why MASKED_STEP_FAILURE - keyed on step.conclusion - was retired; it fired on
# 0 of 425 workflows while the text scan saw 7. Do not reintroduce it.

<<<<<<< HEAD
=======
MAX_LOG_FILE_BYTES = 10 * 1024 * 1024
MAX_LOG_TOTAL_BYTES = 200 * 1024 * 1024

>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def make_session(token: str) -> requests.Session:
    s = requests.Session()
    s.headers.update(
        {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "gha-workflow-audit/1.0",
        }
    )
    return s


class Budget:
    """Stop before we become the thing that exhausts the quota."""

    def __init__(self, floor: int = 150) -> None:
        self.floor = floor
        self.calls = 0
        self.exhausted = False

    def note(self, remaining: Optional[int]) -> None:
        if remaining is not None and remaining < self.floor:
            self.exhausted = True
            print(
                f"::warning::audit: rate limit floor reached (remaining={remaining}); "
<<<<<<< HEAD
<<<<<<< HEAD
                "stopping the census - no partial census will be published",
=======
                "stopping new requests and reporting partial results",
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
                "stopping the census - no partial census will be published",
>>>>>>> origin/main
                file=sys.stderr,
            )

    def check(self) -> None:
        if self.exhausted:
            raise RuntimeError("rate limit floor reached")


def api_json(
    session: requests.Session,
    path: str,
    budget: Budget,
    params: Optional[Dict[str, Any]] = None,
    retries: int = 3,
) -> Tuple[int, Any]:
    url = path if path.startswith("http") else f"{API}{path}"
    for attempt in range(retries):
        budget.check()
        resp = session.get(url, params=params, timeout=45)
        budget.calls += 1
        try:
            budget.note(int(resp.headers.get("x-ratelimit-remaining", "")))
        except (TypeError, ValueError):
            pass
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        if budget.exhausted:
            # The quota is gone, so a retry window cannot help: waiting out the
            # advertised reset (up to 300 s) and then aborting only makes the run
            # longer while telling the reader nothing new. Abort on this response
            # instead - the census is re-run once quota is available.
            raise RuntimeError("rate limit floor reached")
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
        if resp.status_code in (200, 404, 410, 451):
            try:
                return resp.status_code, resp.json()
            except ValueError:
                return resp.status_code, None
        if resp.status_code in (403, 429):
            retry_after = resp.headers.get("retry-after")
            reset = resp.headers.get("x-ratelimit-reset")
            wait = 60
            if retry_after and retry_after.isdigit():
                wait = min(int(retry_after), 300)
            elif reset and reset.isdigit():
                wait = max(5, min(int(reset) - int(time.time()) + 2, 300))
            if attempt == retries - 1:
                raise RuntimeError(f"{path}: {resp.status_code} {resp.text[:200]}")
            print(f"::warning::audit: {resp.status_code} on {path}; sleeping {wait}s", file=sys.stderr)
            time.sleep(wait)
            continue
        raise RuntimeError(f"{path}: {resp.status_code} {resp.text[:200]}")
    raise RuntimeError(f"{path}: exhausted retries")


def paginate(
    session: requests.Session, path: str, budget: Budget, key: str, per_page: int = 100, max_pages: int = 20
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for page in range(1, max_pages + 1):
        status, body = api_json(session, path, budget, {"per_page": per_page, "page": page})
        if status != 200 or not body:
            break
        batch = body.get(key) or []
        out.extend(batch)
        if len(batch) < per_page:
            break
    return out


# --------------------------------------------------------------------------- #
# Workflow definitions (triggers + declared cadence)
# --------------------------------------------------------------------------- #
def parse_definition(path: str) -> Dict[str, Any]:
    """Read the trigger block without a YAML dependency.

    PyYAML maps bare `on:` to True (YAML 1.1), and the repo has no yaml pin, so a
    regex pass over the top block is both safer and dependency-free here.
    """
    info: Dict[str, Any] = {"triggers": [], "cron": [], "expected_interval_h": None, "found": False}
    candidates = [path]
    if not path.endswith((".yml", ".yaml")):
        candidates.append(path + ".yml")
    text = None
    for cand in candidates:
        p = Path(cand)
        if p.is_file():
            text = p.read_text(encoding="utf-8", errors="ignore")
            break
    if text is None:
        return info
    info["found"] = True

    # Triggers: keys nested under the top-level `on:`.
<<<<<<< HEAD
<<<<<<< HEAD
    on_match = re.search(rf"{ON_KEY}\s*$", text, re.M)
=======
    on_match = re.search(r"^on:\s*$", text, re.M)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    on_match = re.search(rf"{ON_KEY}\s*$", text, re.M)
>>>>>>> origin/main
    if on_match:
        block = []
        for line in text[on_match.end() :].splitlines():
            if line.startswith((" ", "\t")):
                block.append(line)
            elif line.strip() == "":
                continue
            else:
                break
        for line in block:
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
            m = re.match(r"^  ['\"]?([A-Za-z_]+)['\"]?:", line)
            if m and m.group(1) not in info["triggers"]:
                info["triggers"].append(m.group(1))
    else:
        inline = re.search(rf"{ON_KEY}\s*\[([^\]]*)\]", text, re.M)
        if inline:
            info["triggers"] = [t.strip().strip("'\"") for t in inline.group(1).split(",") if t.strip()]
        else:
            m = re.search(rf"{ON_KEY}\s*([A-Za-z_]+)\s*$", text, re.M)
<<<<<<< HEAD
=======
            m = re.match(r"^  ([A-Za-z_]+):", line)
            if m and m.group(1) not in info["triggers"]:
                info["triggers"].append(m.group(1))
    else:
        inline = re.search(r"^on:\s*\[([^\]]*)\]", text, re.M)
        if inline:
            info["triggers"] = [t.strip() for t in inline.group(1).split(",") if t.strip()]
        else:
            m = re.search(r"^on:\s*([A-Za-z_]+)\s*$", text, re.M)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
            if m:
                info["triggers"] = [m.group(1)]

    for raw in text.splitlines():
        line = raw.lstrip()
        if line.startswith("#"):        # commented-out crons are not schedules
            continue
        for cron in re.findall(r"cron:\s*['\"]([^'\"]+)['\"]", line):
            info["cron"].append(cron.strip())
    # A push/PR workflow with a `paths:` filter only fires for its own subtree,
    # so "latest run is on an older SHA" is expected, not a defect.
    info["paths_filtered"] = bool(re.search(r"^\s{2,}paths(-ignore)?:", text, re.M))
    # A workflow that tolerates step failures can look green with its work broken.
    # Those must always have their jobs inspected, whatever the sampling says.
    info["tolerates_failure"] = "continue-on-error: true" in text
    # A fully-pinned date (minute hour day month all fixed) fires once, ever.
    info["oneoff"] = bool(info["cron"]) and all(
        len(c.split()) == 5 and all(x.isdigit() for x in (c.split()[0], c.split()[1], c.split()[2], c.split()[3]))
        for c in info["cron"]
    )
    intervals = [i for i in (cron_interval_hours(c) for c in info["cron"]) if i]
    if intervals:
        info["expected_interval_h"] = min(intervals)

    # A job or step guarded on `github.event.schedule` only runs when the trigger's
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    # cron string matches. Editing the cron without editing the guard leaves a job
    # that silently never runs. The comparison serves two audiences, so it lives in
    # one place: the audit reports it daily, the PR gate (schedule-guard-gate.yml)
    # fails on it. Both spellings are collected - `==` in expressions and `= "..."`
    # in shell - and `contains(...)` is treated as the partial match it is.
    refs = scan_text(path, text)
    info["guards"] = sorted({g.literal for g in refs})
    info["dead_guards"] = sorted({g.literal for g in refs if not g.matches(info["cron"])})
<<<<<<< HEAD
=======
    # exact cron string matches. Editing the cron without editing the guard leaves a
    # job that silently never runs. Collect both and diff them.
    guards = []
    for raw in text.splitlines():
        line = raw.lstrip()
        if line.startswith("#"):
            continue
        for m in re.finditer(r"github\.event\.schedule\s*==\s*['\"]([^'\"]+)['\"]", line):
            guards.append(m.group(1).strip())
        for m in re.finditer(r"github\.event\.schedule[^\n]*?=\s*\"([^\"]+)\"", line):
            guards.append(m.group(1).strip())
    info["guards"] = sorted(set(guards))
    info["dead_guards"] = sorted(g for g in set(guards) if g not in info["cron"])
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    return info


def cron_interval_hours(expr: str) -> Optional[float]:
    """Interval for the common schedule shapes; None when we cannot be sure."""
    parts = expr.split()
    if len(parts) != 5:
        return None
    minute, hour, dom, month, dow = parts

    def every(field: str, unit_hours: float) -> Optional[float]:
        m = re.fullmatch(r"\*/(\d+)", field)
        if m:
            return float(m.group(1)) * unit_hours
        return None

    if dom == "*" and month == "*" and dow == "*":
        if minute.startswith("*/"):
            return every(minute, 1 / 60)
        if hour == "*":
            return 1.0
        if hour.startswith("*/"):
            return every(hour, 1.0)
        if hour.isdigit():
            return 24.0
    if dom == "*" and month == "*" and dow != "*" and hour.isdigit():
        # A weekday range like 1-5 fires 5 days a week, not once a week.
        days = _dow_days(dow)
        return 24.0 * 7 / days if days else 24.0 * 7
    if month == "*" and dow == "*" and dom != "*" and hour.isdigit():
        # Monthly: "1" or "*/14" or "1,15". Treat as calendar days.
        if dom.startswith("*/"):
            step = dom[2:]
            return 24.0 * float(step) if step.isdigit() else 24.0 * 30
        if dom.isdigit() or "," in dom:
            n = len([d for d in dom.split(",") if d.strip()]) or 1
            return 24.0 * 30.4 / n
    return None


def _dow_days(dow: str) -> int:
    """Count distinct weekdays in a cron day-of-week field."""
    days: set[int] = set()
    for part in dow.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            if a.isdigit() and b.isdigit():
                lo, hi = int(a), int(b)
                days.update(range(lo, hi + 1))
        elif part.isdigit():
            days.add(int(part))
    return len(days) or 7


def classify_freshness(age_h: float, interval_h: Optional[float], triggers: List[str]) -> Optional[str]:
    """Return 'STALE' only when the workflow is expected to fire on a cadence."""
    if "schedule" in triggers:
        base = interval_h or 24.0
        limit = max(base * 2.5, base + 2.0, 1.5)
        return "STALE" if age_h > limit else None
    if age_h > 24 * 14 and ("push" in triggers or "pull_request" in triggers):
        return "STALE"
    return None


# --------------------------------------------------------------------------- #
# Runs / jobs / logs
# --------------------------------------------------------------------------- #
def iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def hours_since(value: Optional[str]) -> Optional[float]:
    dt = iso(value)
    if dt is None:
        return None
    return (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def fetch_runs(session, repo: str, wf_id: int, branch: str, budget: Budget) -> Optional[List[Dict[str, Any]]]:
    """Return the latest runs, or None when the query itself did not succeed.

    `None` and `[]` are different facts: `[]` is a successful query that measured
    zero runs, `None` is an unverified query (non-200, empty body, or a body with
    no `workflow_runs` key). Collapsing them is what let a transient API result
    become a permanent NEVER_RUN claim.
    """
    try:
        status, body = api_json(
            session,
            f"/repos/{repo}/actions/workflows/{wf_id}/runs",
            budget,
            {"branch": branch, "per_page": 5},
        )
    except RuntimeError:
        # One failed query must not abort the census of the other 426 workflows
        # (or turn into a never-ran claim). Rate-limit exhaustion still stops it.
        if budget.exhausted:
            raise
        return None
    if status != 200 or not isinstance(body, dict):
        return None
    runs = body.get("workflow_runs")
    if runs is None:
        return None
    return runs


def fetch_jobs(session, repo: str, run_id: int, budget: Budget) -> Optional[List[Dict[str, Any]]]:
    """Return the run's jobs, or None when the query itself did not succeed.

    Same three-state contract as `fetch_runs`: `None` is an unverified query
    (non-200, non-dict body, missing `jobs` key, transient error), `[]` is a
    successful query that measured zero jobs. Collapsing the first into the
    second made a failed jobs query read as "every job fine" - no SKIPPED_JOBS
    and no SILENT_ERROR evidence was added, so the row looked clean.
    """
    try:
        status, body = api_json(
            session,
            f"/repos/{repo}/actions/runs/{run_id}/jobs",
            budget,
            {"per_page": 100, "filter": "latest"},
        )
    except RuntimeError:
        # One failed query must not abort the census of the other workflows.
        # Rate-limit exhaustion still stops it, exactly as in fetch_runs.
        if budget.exhausted:
            raise
        return None
    if status != 200 or not isinstance(body, dict):
        return None
    jobs = body.get("jobs")
    if jobs is None:
        return None
    return jobs
<<<<<<< HEAD
=======
def fetch_runs(session, repo: str, wf_id: int, branch: str, budget: Budget) -> List[Dict[str, Any]]:
    status, body = api_json(
        session,
        f"/repos/{repo}/actions/workflows/{wf_id}/runs",
        budget,
        {"branch": branch, "per_page": 5},
    )
    if status != 200 or not body:
        return []
    return body.get("workflow_runs") or []


def fetch_jobs(session, repo: str, run_id: int, budget: Budget) -> List[Dict[str, Any]]:
    status, body = api_json(
        session,
        f"/repos/{repo}/actions/runs/{run_id}/jobs",
        budget,
        {"per_page": 100, "filter": "latest"},
    )
    if status != 200 or not body:
        return []
    return body.get("jobs") or []
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main


def fetch_log_zip(session, repo: str, run_id: int, budget: Budget) -> Optional[zipfile.ZipFile]:
    budget.check()
    url = f"{API}/repos/{repo}/actions/runs/{run_id}/logs"
    resp = session.get(url, timeout=120, allow_redirects=True)
    budget.calls += 1
    if resp.status_code != 200 or not (resp.headers.get("content-type", "").startswith("application/zip")):
        return None
    try:
        return zipfile.ZipFile(io.BytesIO(resp.content))
    except zipfile.BadZipFile:
        return None


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def _quoted_or_reported(line: str) -> bool:
    """True when a matched marker is a reporter's quote, not a runner event.

    Two shapes separate the digest's printed quote from the six real hits:
    the line ends in a backtick (it was wrapped for markdown) or it carries a
    grep-style `path:line:` prefix (it is a citation of another file's log).
    """
    stripped = line.rstrip()
    return bool(QUOTED_MARKER.search(stripped) or REPORTER_ANNOTATION.match(stripped))


def scan_logs(zf: zipfile.ZipFile) -> Dict[str, List[str]]:
    """Return pattern -> up to 3 sample lines (file:line).

    `IGNORED_MARKER_KEY` holds quoted/cited markers that were deliberately not
    counted as evidence (see `_quoted_or_reported`).
    """
<<<<<<< HEAD
=======
def scan_logs(zf: zipfile.ZipFile) -> Dict[str, List[str]]:
    """Return pattern -> up to 3 sample lines (file:line)."""
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    hits: Dict[str, List[str]] = {}
    total = 0
    for info in zf.infolist():
        if info.is_dir() or info.file_size == 0 or info.file_size > MAX_LOG_FILE_BYTES:
            continue
        total += info.file_size
        if total > MAX_LOG_TOTAL_BYTES:
            break
        with zf.open(info) as fh:
            try:
                text = fh.read().decode("utf-8", errors="replace")
            except Exception:
                continue
        for raw_line in text.splitlines():
            line = TIMESTAMP_PREFIX.sub("", raw_line, count=1)
            m = LOG_SCAN.search(line)
            if not m:
                continue
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
            if _quoted_or_reported(line):
                # A reporter printing/citing a marker, not a runner event. Keep a
                # sample so the exclusion is auditable instead of silent.
                ignored = hits.setdefault(IGNORED_MARKER_KEY, [])
                sample = f"{info.filename}: {line.strip()[:240]}"
                if len(ignored) < 3 and sample not in ignored:
                    ignored.append(sample)
                continue
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
            name = "workflow_command_error" if m.group("cmd") else (
                "runner_error_marker" if m.group("marker") else "nonzero_exit"
            )
            bucket = hits.setdefault(name, [])
            if len(bucket) >= 3 or line in bucket:
                continue
            bucket.append(f"{info.filename}: {line.strip()[:240]}")
    return hits


# --------------------------------------------------------------------------- #
# Audit
# --------------------------------------------------------------------------- #
def audit(
    repo: str,
    token: str,
    branch: str,
    log_sample: int,
    job_sample: int,
    do_logs: bool,
    limit: Optional[int],
    out_dir: Path,
    only: str = "",
) -> Dict[str, Any]:
    session = make_session(token)
    budget = Budget()

    workflows = paginate(session, f"/repos/{repo}/actions/workflows", budget, key="workflows")
    if only:
        wanted = [w.strip().lower() for w in only.split(",") if w.strip()]
        workflows = [
            w for w in workflows
            if any(t in (w.get("path") or "").lower() or t in (w.get("name") or "").lower() for t in wanted)
        ]
        print(f"[audit] filtered to {len(workflows)} workflows by --only", file=sys.stderr)
    # Which paths actually exist on the branch? Anything the API knows but the tree
    # does not is a deleted-YAML orphan (or a GitHub-managed dynamic workflow).
    on_branch: set[str] = set()
    try:
        import subprocess

        out = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", f"origin/{branch}", ".github/workflows"],
            capture_output=True, text=True, timeout=30,
        )
        if out.returncode == 0:
            on_branch = {ln.strip() for ln in out.stdout.splitlines() if ln.strip()}
    except Exception:
        pass
    if limit:
        workflows = workflows[:limit]
    print(f"[audit] workflows={len(workflows)} branch={branch}", file=sys.stderr)

    head_sha = None
    status, body = api_json(session, f"/repos/{repo}/commits/{branch}", budget)
    if status == 200 and body:
        head_sha = body.get("sha")

    rows: List[Dict[str, Any]] = []
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    # Unverified run queries: recorded separately and never reported as never-ran.
    failed_run_queries: List[Dict[str, Any]] = []
    # Unverified jobs queries: a failed query is its own state, not "all jobs fine".
    failed_job_queries: List[Dict[str, Any]] = []
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    # Deterministic subsample of green runs so the log scan spreads across workflows.
    green_candidates: List[Dict[str, Any]] = []

    for idx, wf in enumerate(sorted(workflows, key=lambda w: (w.get("path") or "")), 1):
        path = wf.get("path") or ""
        name = wf.get("name") or Path(path).stem
        state = wf.get("state") or "unknown"
        row: Dict[str, Any] = {
            "workflow": name,
            "path": path,
            "id": wf.get("id"),
            "state": state,
            "html_url": wf.get("html_url"),
            "run": None,
            "last_success": None,
            "age_hours": None,
            "cadence_hours": None,
            "triggers": [],
            "findings": [],
            "skipped_jobs": [],
<<<<<<< HEAD
<<<<<<< HEAD
            "log_hits": {},
            "run_query": "not_queried",
            "jobs_query": "not_queried",
=======
            "masked_steps": [],
            "log_hits": {},
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
            "log_hits": {},
            "run_query": "not_queried",
            "jobs_query": "not_queried",
>>>>>>> origin/main
            "run_count_considered": 0,
            # set below once the YAML is parsed; ghost/disabled rows never get that far
            "tolerates_failure": False,
            "dead_guards": [],
        }

        if on_branch and path not in on_branch:
            row["findings"].append("GHOST_MANAGED" if path.startswith("dynamic/") else "GHOST_RECORD")
            rows.append(row)
            continue

        if state != "active":
            row["findings"].append("DISABLED" if state.startswith("disabled") else "INACTIVE")
            rows.append(row)
            continue

        definition = parse_definition(path)
        row["tolerates_failure"] = bool(definition.get("tolerates_failure"))
        row["triggers"] = definition["triggers"]
        row["cadence_hours"] = definition["expected_interval_h"]
        row["dead_guards"] = definition.get("dead_guards", [])
        if row["dead_guards"]:
            row["findings"].append("DEAD_SCHEDULE_GUARD")

        runs = fetch_runs(session, repo, int(wf["id"]), branch, budget)
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        if runs is None:
            # The query failed, so we have no measurement. This is its own state:
            # a third tier, not a never-ran claim and not a zero.
            row["run_query"] = "failed"
            row["findings"].append("RUN_QUERY_FAILED")
            failed_run_queries.append({"workflow": name, "path": path, "id": wf.get("id")})
            rows.append(row)
            continue
        row["run_query"] = "ok"
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
        row["run_count_considered"] = len(runs)
        if not runs:
            # A `workflow_call`-only template is expected to have no runs of its own.
            reusable_only = definition["triggers"] == ["workflow_call"] or Path(path).name.startswith("_")
            # Distinguish "never ran because nobody asked" from "should have run and did not".
            if reusable_only:
                row["findings"].append("NO_RUNS_REUSABLE")
            elif definition["triggers"] == ["pull_request"]:
                row["findings"].append("PR_ONLY_NEVER_RUN")
            elif definition["triggers"] == ["workflow_dispatch"]:
                row["findings"].append("MANUAL_NEVER_RUN")
            else:
                row["findings"].append("NEVER_RUN")
            rows.append(row)
            continue

        runs.sort(key=lambda r: r.get("created_at") or "", reverse=True)
        latest = runs[0]
        row["run"] = {
            "id": latest.get("id"),
            "status": latest.get("status"),
            "conclusion": latest.get("conclusion"),
            "created_at": latest.get("created_at"),
            "head_sha": latest.get("head_sha"),
            "event": latest.get("event"),
            "url": latest.get("html_url"),
        }
        age = hours_since(latest.get("created_at"))
        row["age_hours"] = round(age, 2) if age is not None else None

        success = next((r for r in runs if r.get("conclusion") == "success"), None)
        if success:
            row["last_success"] = {
                "id": success.get("id"),
                "created_at": success.get("created_at"),
                "head_sha": success.get("head_sha"),
                "url": success.get("html_url"),
            }

        conclusion = latest.get("conclusion")
        if latest.get("status") in ("queued", "in_progress", "waiting", "pending", "requested"):
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
            # t_158bcd32: an in-flight latest run has NO conclusion to read, so it can
            # never be "OK". Before this, an in-flight run younger than an hour added
            # no finding at all and `findings` fell back to ["OK"] below - which
            # reported 17 of 19 busy rows clean in the 13:46Z census, with no
            # measurement and no log scan. RUN_IN_FLIGHT is its own state: the query
            # succeeded and returned a run, so it is NOT RUN_QUERY_FAILED, and the run
            # has no conclusion, so it is not a pass either. It scores LOW on its own;
            # STUCK / RUNNING_LONG still add once it outlives its cadence.
            row["findings"].append("RUN_IN_FLIGHT")
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
            if age is not None and age > 6:
                row["findings"].append("STUCK")
            elif age is not None and age > 1:
                row["findings"].append("RUNNING_LONG")
        elif conclusion in BAD_CONCLUSIONS:
            row["findings"].append(
                {"failure": "FAILED", "timed_out": "FAILED", "action_required": "FAILED"}.get(
                    conclusion, "FAILED"
                )
            )
            row["findings"].append(f"CONCLUSION_{str(conclusion).upper()}")
        elif conclusion == "skipped":
            row["findings"].append("SKIPPED_LATEST")
        elif conclusion == "neutral":
            row["findings"].append("NEUTRAL_LATEST")

        if definition.get("oneoff"):
            # Fires on a fixed historic date; it can never be "late" again.
            row["findings"].append("ONEOFF_DORMANT")
        else:
            stale = classify_freshness(age or 0.0, definition["expected_interval_h"], definition["triggers"])
            if stale:
                row["findings"].append(stale)

        # Head coverage: only meaningful for commit-triggered workflows. A scheduled
        # workflow always runs the tip at fire time, so "SHA != HEAD" is normal there
        # and must not be reported as a defect.
        if head_sha and row["run"] and row["run"].get("conclusion") == "success":
            commit_triggered = bool({"push", "pull_request"} & set(definition["triggers"]))
            if commit_triggered and row["run"].get("head_sha") != head_sha and (age or 0) > 2:
                row["findings"].append(
                    "HEAD_UNCOVERED_PATHFILTERED" if definition.get("paths_filtered") else "HEAD_UNCOVERED"
                )

        # Jobs: always for non-green, sampled for green.
        # A cancel that lands within two hours of a successful run of the same
        # workflow is contention, not a defect (manual re-dispatch, duplicate
        # schedule, concurrency cancel-in-progress).
        if conclusion == "cancelled" and success:
            succ_age = hours_since(success.get("created_at"))
            if succ_age is not None and age is not None and abs(age - succ_age) <= 2:
                row["findings"] = [f for f in row["findings"] if f not in ("FAILED", "CONCLUSION_CANCELLED")]
                row["findings"].append("SUPERSEDED_CANCEL")

        needs_jobs = (
            bool(set(row["findings"]) - {"OK"})
            or definition.get("tolerates_failure", False)
            or (idx % max(1, len(workflows) // max(job_sample, 1)) == 0)
        )
        if needs_jobs:
            jobs = fetch_jobs(session, repo, int(latest["id"]), budget)
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
            if jobs is None:
                # The query failed, so we have no measurement. Record the third
                # state instead of reading it as "every job fine" and moving on.
                row["jobs_query"] = "failed"
                row["findings"].append("JOBS_QUERY_FAILED")
                failed_job_queries.append(
                    {"workflow": name, "path": path, "run_id": latest.get("id")}
                )
            else:
                row["jobs_query"] = "ok"
                skipped = [j.get("name") for j in jobs if j.get("conclusion") == "skipped"]
                row["skipped_jobs"] = skipped[:20]
                if skipped:
                    # Only an unexplained skip is a false green. Workflows with
                    # day/input-gated jobs (e.g. "Sunday only") skip by design.
                    conditional = "if:" in _job_if_source(row["path"])
                    row["findings"].append("SKIPPED_CONDITIONAL" if conditional else "SKIPPED_JOBS")
                    if not conditional:
                        row["findings"].append("FALSE_GREEN_JOBS")
<<<<<<< HEAD
=======
            skipped = [j.get("name") for j in jobs if j.get("conclusion") == "skipped"]
            masked = []
            for j in jobs:
                for step in j.get("steps") or []:
                    # A step that failed inside a job that still concluded success
                    # cannot come from `continue-on-error` in the API shape, but a
                    # skipped required step shows up here.
                    if step.get("conclusion") in ("failure", "timed_out") and j.get("conclusion") == "success":
                        masked.append(f"{j.get('name')} / {step.get('name')}")
            row["skipped_jobs"] = skipped[:20]
            row["masked_steps"] = masked[:20]
            if skipped:
                # Only an unexplained skip is a false green. Workflows with
                # day/input-gated jobs (e.g. "Sunday only") skip by design.
                conditional = "if:" in _job_if_source(row["path"])
                row["findings"].append("SKIPPED_CONDITIONAL" if conditional else "SKIPPED_JOBS")
                if not conditional:
                    row["findings"].append("FALSE_GREEN_JOBS")
            if masked:
                row["findings"].append("MASKED_STEP_FAILURE")
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

        if conclusion == "success":
            green_candidates.append(
                {
                    "row": row,
                    "run_id": latest["id"],
                    "created_at": latest.get("created_at") or "",
                }
            )

        rows.append(row)

    # ---- log scan: all failed/stale latest runs + a spread of green runs ----
    log_targets: List[Dict[str, Any]] = []
    seen = set()
    for row in rows:
        findings = set(row["findings"])
<<<<<<< HEAD
<<<<<<< HEAD
        if findings & {"FAILED", "STUCK", "SKIPPED_JOBS", "FALSE_GREEN_JOBS", "JOBS_QUERY_FAILED"}:
=======
        if findings & {"FAILED", "STUCK", "SKIPPED_JOBS", "MASKED_STEP_FAILURE", "FALSE_GREEN_JOBS"}:
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        if findings & {"FAILED", "STUCK", "SKIPPED_JOBS", "FALSE_GREEN_JOBS", "JOBS_QUERY_FAILED"}:
>>>>>>> origin/main
            rid = (row["run"] or {}).get("id")
            if rid and rid not in seen:
                seen.add(rid)
                log_targets.append({"row": row, "run_id": rid})
    if do_logs:
        # A `continue-on-error: true` step is reported by the jobs API as SUCCESS even
        # when it logs "##[error]Process completed with exit code N" — measured on
        # audit-dashboard run 46802491714. So the ONLY way to see those failures is the
        # log text, and every workflow that tolerates failure must be scanned, not a
        # sample of greens. 75 of 413 workflows carry the flag.
        tolerated = [
            c for c in green_candidates
            if (c["row"].get("tolerates_failure") or (c["row"].get("definition") or {}).get("tolerates_failure"))
        ]
        for cand in tolerated:
            if cand["run_id"] in seen:
                continue
            seen.add(cand["run_id"])
            log_targets.append(cand)
        green_candidates.sort(key=lambda g: g["created_at"], reverse=True)
        step = max(1, len(green_candidates) // max(log_sample, 1))
        for cand in green_candidates[::step][:log_sample]:
            if cand["run_id"] in seen:
                continue
            seen.add(cand["run_id"])
            log_targets.append(cand)

    print(f"[audit] log targets={len(log_targets)} api_calls_so_far={budget.calls}", file=sys.stderr)
    for i, target in enumerate(log_targets, 1):
        if budget.exhausted:
            break
        row = target["row"]
        zf = fetch_log_zip(session, repo, int(target["run_id"]), budget)
        if zf is None:
            if row.get("run") and row["run"].get("id") == target["run_id"]:
                row["findings"].append("LOG_UNAVAILABLE")
            continue
        hits = scan_logs(zf)
        zf.close()
        if not hits:
            continue
        row["log_hits"] = hits
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        real_hits = {k: v for k, v in hits.items() if k != IGNORED_MARKER_KEY}
        # Any error-shaped evidence inside a run that concluded success is a
        # candidate false green: ::error annotations, ##[error] runner markers, or
        # "Process completed with exit code N" from a masked step. Quoted/cited
        # markers are excluded: a reporter printing what it found is not evidence
        # of a masked failure (see _quoted_or_reported).
        if (row.get("run") or {}).get("conclusion") == "success" and real_hits:
<<<<<<< HEAD
=======
        # Any error-shaped evidence inside a run that concluded success is a
        # candidate false green: ::error annotations, ##[error] runner markers, or
        # "Process completed with exit code N" from a masked step.
        if (row.get("run") or {}).get("conclusion") == "success" and hits:
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
            row["findings"].append("SILENT_ERROR")
        if i % 10 == 0:
            print(f"[audit] scanned {i}/{len(log_targets)}", file=sys.stderr)

    # ---- severity roll-up ----
    for row in rows:
        codes = set(row["findings"])
        if codes & HIGH_SEVERITY:
            row["severity"] = "HIGH"
        elif codes & MED_SEVERITY:
            row["severity"] = "MED"
        elif codes & (GHOST_CODES | INFO_CODES):
            row["severity"] = "LOW"
        elif codes - {"OK"}:
            row["severity"] = "LOW"
        else:
            row["severity"] = "OK"
        row["findings"] = sorted(row["findings"]) or ["OK"]

    counts: Dict[str, int] = {}
    for row in rows:
        counts[row["severity"]] = counts.get(row["severity"], 0) + 1

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    never_run_tier = {
        # Which tier was re-derived, and on what evidence. A row only lands in
        # NEVER_RUN when a 200 response actually returned an empty run list.
        "re_derived": "MED never-ran (never_run / pr_only_never_run / manual_never_run / no_runs_reusable)",
        "query_state": "verified" if not failed_run_queries else "partial",
        "never_run": sum(1 for r in rows if "NEVER_RUN" in r["findings"]),
        "pr_only_never_run": sum(1 for r in rows if "PR_ONLY_NEVER_RUN" in r["findings"]),
        "manual_never_run": sum(1 for r in rows if "MANUAL_NEVER_RUN" in r["findings"]),
        "no_runs_reusable": sum(1 for r in rows if "NO_RUNS_REUSABLE" in r["findings"]),
        "run_query_failed": len(failed_run_queries),
    }

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo": repo,
        "branch": branch,
        "head_sha": head_sha,
        "api_calls": budget.calls,
        "budget_exhausted": budget.exhausted,
        "workflow_count": len(rows),
        "severity_counts": counts,
        "logs_scanned": len(log_targets),
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        "never_run_tier": never_run_tier,
        "run_query_failed_count": len(failed_run_queries),
        "run_query_failed": failed_run_queries[:50],
        "jobs_query_failed_count": len(failed_job_queries),
        "jobs_query_failed": failed_job_queries[:50],
        # t_158bcd32: the fourth state. An in-flight run is unverified - neither a
        # pass nor a failed query - so its size must be published next to the two
        # query-failure counts or the OK total silently absorbs it.
        "run_in_flight_count": sum(
            1 for r in rows if "RUN_IN_FLIGHT" in (r.get("findings") or [])
        ),
        "silent_error_guard": {
            "rule": "ignore markers ending in a backtick or prefixed by a path:line: annotation",
            "ignored_rows": [
                {"workflow": r["workflow"], "samples": r["log_hits"][IGNORED_MARKER_KEY]}
                for r in rows if IGNORED_MARKER_KEY in (r.get("log_hits") or {})
            ],
        },
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
        "workflows": rows,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "gha_audit.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (out_dir / "gha_audit.md").write_text(render_markdown(result), encoding="utf-8")
    return result


def _job_if_source(path: str) -> str:
    """Return the `jobs:` block text so we can see whether any job is gated by `if:`."""
    for cand in (path, path + ".yml"):
        f = Path(cand)
        if f.is_file():
            text = f.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"^jobs:\s*$", text, re.M)
            return text[m.start():] if m else ""
    return ""


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def _finding_distribution_line(rows: List[Dict[str, Any]]) -> str:
    """Every finding code with its count, so a class that quietly disappears shows.

    The delta that matters is usually not a new finding but a class that stopped
    being reported - the retired MASKED_STEP_FAILURE read as 0/425 for months while
    the text scan saw 7. A count change per code makes that visible on the summary
    instead of only to someone who downloads the JSON.
    """
    counts: Dict[str, int] = {}
    for row in rows:
        for code in row["findings"]:
            counts[code] = counts.get(code, 0) + 1
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return ", ".join(f"{code}={n}" for code, n in ordered) or "_none_"


<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
def render_markdown(result: Dict[str, Any]) -> str:
    rows = result["workflows"]
    order = {"HIGH": 0, "MED": 1, "LOW": 2, "OK": 3}
    flagged = sorted([r for r in rows if r["severity"] != "OK"], key=lambda r: (order[r["severity"]], r["workflow"]))
    lines = [
        "# GitHub Actions workflow audit",
        "",
        f"- generated: `{result['generated_at']}`",
        f"- repo/branch: `{result['repo']}` @ `{result['branch']}` (`{str(result['head_sha'])[:12]}`)",
        f"- workflows inspected: **{result['workflow_count']}**",
        f"- severity: " + ", ".join(f"{k}={v}" for k, v in sorted(result["severity_counts"].items())),
        f"- API calls: {result['api_calls']} (budget exhausted: {result['budget_exhausted']})",
        f"- runs log-scanned: {result['logs_scanned']}",
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        f"- run-query failures: **{result.get('run_query_failed_count', 0)}** "
        "(MED, state `RUN_QUERY_FAILED` — unverified, never counted as never-ran)",
        f"- jobs-query failures: **{result.get('jobs_query_failed_count', 0)}** "
        "(MED, state `JOBS_QUERY_FAILED` — unverified, never read as \"all jobs fine\")",
        f"- latest runs in flight: **{result.get('run_in_flight_count', 0)}** "
        "(LOW, state `RUN_IN_FLIGHT` — no conclusion to read yet, never counted as OK)",
        f"- quoted markers ignored: **{len((result.get('silent_error_guard') or {}).get('ignored_rows') or [])}** "
        "(reporter output, not runner events)",
        "- finding distribution: " + _finding_distribution_line(rows),
        "- re-derived tier: **" + str((result.get("never_run_tier") or {}).get("re_derived", "never-ran")) + "**"
        f" (query state: {(result.get('never_run_tier') or {}).get('query_state', 'n/a')})",
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
        "",
        "## Flagged workflows",
        "",
        "| severity | workflow | state | latest | age | cadence | findings | run |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in flagged[:60]:
        run = r.get("run") or {}
        age = r.get("age_hours")
        cadence = r.get("cadence_hours")
        lines.append(
            "| {sev} | {wf} | {state} | {concl} | {age} | {cad} | {find} | {url} |".format(
                sev=r["severity"],
                wf=(r["workflow"] or "")[:48].replace("|", "/"),
                state=r["state"],
                concl=run.get("conclusion") or run.get("status") or "-",
                age=f"{age:.1f}h" if isinstance(age, (int, float)) else "-",
                cad=f"{cadence:g}h" if cadence else "-",
                find=", ".join(r["findings"]),
                url=run.get("url") or "",
            )
        )
    if not flagged:
        lines.append("| OK | _none_ | - | - | - | - | - | - |")

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    tier = result.get("never_run_tier") or {}
    if tier:
        lines += [
            "",
            "## Never-ran tier (re-derived)",
            "",
            "A row is `NEVER_RUN` only when a successful run query returned zero runs.",
            "Rows whose query did not return are `RUN_QUERY_FAILED` (MED, unverified) instead.",
            "",
            f"- never_run: **{tier.get('never_run', 0)}**",
            f"- pr_only_never_run: **{tier.get('pr_only_never_run', 0)}**",
            f"- manual_never_run: **{tier.get('manual_never_run', 0)}**",
            f"- no_runs_reusable: **{tier.get('no_runs_reusable', 0)}**",
            f"- run_query_failed: **{tier.get('run_query_failed', 0)}**",
        ]
        failed = [r for r in rows if "RUN_QUERY_FAILED" in r["findings"]]
        if failed:
            lines += ["", "Unverified run queries (not never-ran):", ""]
            for r in failed[:30]:
                lines.append(f"- {r['workflow']} (`{r['path']}`, id `{r['id']}`)")

    failed_jobs = [r for r in rows if "JOBS_QUERY_FAILED" in r["findings"]]
    if failed_jobs:
        lines += ["", "## Unverified jobs queries (not \"all jobs fine\")", ""]
        for r in failed_jobs[:30]:
            lines.append(f"- {r['workflow']} (`{r['path']}`, run `{(r.get('run') or {}).get('id')}`)")

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    silent = [r for r in rows if "SILENT_ERROR" in r["findings"]]
    if silent:
        lines += ["", "## Silent errors (green run, error evidence in logs)", ""]
        for r in silent[:20]:
            lines.append(f"### {r['workflow']} — {(r.get('run') or {}).get('url', '')}")
            for pattern, samples in r.get("log_hits", {}).items():
                for s in samples[:2]:
                    lines.append(f"- `{pattern}`: {s}")
            lines.append("")
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main

    guard = result.get("silent_error_guard") or {}
    if guard.get("ignored_rows"):
        lines += ["", "## Quoted markers ignored (reporter output, not runner events)", ""]
        for g in guard["ignored_rows"][:10]:
            sample = (g.get("samples") or [""])[0]
            lines.append(f"- {g['workflow']}: {sample}")
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    ap.add_argument("--branch", default=os.environ.get("AUDIT_BRANCH", "main"))
    ap.add_argument("--limit", type=int, default=None, help="inspect only the first N workflows")
    ap.add_argument("--log-sample", type=int, default=int(os.environ.get("AUDIT_LOG_SAMPLE", "25")))
    ap.add_argument("--job-sample", type=int, default=int(os.environ.get("AUDIT_JOB_SAMPLE", "80")))
    ap.add_argument("--no-logs", action="store_true", help="skip log download and scanning")
    ap.add_argument("--only", default="", help="comma-separated path/name substrings to audit")
    ap.add_argument("--out", default="reports", help="output directory")
    ap.add_argument("--strict", action="store_true", help="exit 1 when any HIGH finding exists")
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("GITHUB_TOKEN or GH_TOKEN is required", file=sys.stderr)
        return 2
    if not args.repo:
        print("--repo or GITHUB_REPOSITORY is required", file=sys.stderr)
        return 2

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    try:
        result = audit(
            repo=args.repo,
            token=token,
            branch=args.branch,
            log_sample=args.log_sample,
            job_sample=args.job_sample,
            do_logs=not args.no_logs,
            limit=args.limit,
            out_dir=Path(args.out),
            only=args.only,
        )
    except RuntimeError as exc:
        # An abort is a measurement failure, not a census. Writing counts here
        # would publish one exhausted quota as hundreds of `RUN_QUERY_FAILED`
        # rows, which reads as hundreds of defects. Fail loudly and say why.
        print(f"::error::audit aborted before publishing a census: {exc}", file=sys.stderr)
        print(
            "::error::No counts were produced. This is NOT a zero-failure census: the API "
            "was not read. Re-run once the GitHub API quota resets.",
            file=sys.stderr,
        )
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary_path:
            try:
                Path(summary_path).write_text(
                    "## gha-workflow-audit aborted\n\n"
                    f"No census was written: `{exc}`.\n\n"
                    "This is a measurement failure, not a clean estate. "
                    "Re-run once the GitHub API quota resets.\n",
                    encoding="utf-8",
                )
            except OSError:
                pass
        return 3
<<<<<<< HEAD
=======
    result = audit(
        repo=args.repo,
        token=token,
        branch=args.branch,
        log_sample=args.log_sample,
        job_sample=args.job_sample,
        do_logs=not args.no_logs,
        limit=args.limit,
        out_dir=Path(args.out),
        only=args.only,
    )
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

    counts = result["severity_counts"]
    print(
        f"AUDIT workflows={result['workflow_count']} "
        f"HIGH={counts.get('HIGH', 0)} MED={counts.get('MED', 0)} "
        f"LOW={counts.get('LOW', 0)} OK={counts.get('OK', 0)} "
<<<<<<< HEAD
<<<<<<< HEAD
        f"RUN_QUERY_FAILED={result.get('run_query_failed_count', 0)} "
        f"JOBS_QUERY_FAILED={result.get('jobs_query_failed_count', 0)} "
        f"RUN_IN_FLIGHT={result.get('run_in_flight_count', 0)} "
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        f"RUN_QUERY_FAILED={result.get('run_query_failed_count', 0)} "
        f"JOBS_QUERY_FAILED={result.get('jobs_query_failed_count', 0)} "
        f"RUN_IN_FLIGHT={result.get('run_in_flight_count', 0)} "
>>>>>>> origin/main
        f"api_calls={result['api_calls']}"
    )
    for row in sorted(
        [r for r in result["workflows"] if r["severity"] in ("HIGH", "MED")],
        key=lambda r: (r["severity"] != "HIGH", r["workflow"]),
    )[:40]:
        run = row.get("run") or {}
        print(
            f"  {row['severity']:4s} | {row['workflow'][:44]:44s} | "
            f"{(run.get('conclusion') or run.get('status') or '-'):12s} | "
            + ",".join(row["findings"])[:90]
        )

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        try:
            Path(summary_path).write_text(render_markdown(result), encoding="utf-8")
        except OSError:
            pass

    if args.strict and counts.get("HIGH", 0):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
