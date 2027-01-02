#!/usr/bin/env python3
"""
Actions Failure Guardian

Finds failed workflow runs whose workflow/branch has not had a newer run,
and triggers rerun of failed jobs to self-heal transient failures.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests


API_BASE = "https://api.github.com"
BAD_CONCLUSIONS = {"failure", "timed_out", "action_required", "startup_failure", "stale"}


def _iso_to_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def gh_request(method: str, path: str, token: str, **kwargs) -> requests.Response:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "actions-failure-guardian/1.0",
    }
    # Retry transient server errors (502/503/504) and transient transport errors
    # (timeout, connection reset) with backoff — the guardian is this repo's own
    # health watchdog, so a transient GitHub 5xx or a single read timeout must not
    # kill it (observed: run 46865746362, 2026-12-02 10:54Z — "Failed to fetch runs
    # page 4: 502" turned the watchdog red and left the failure unmonitored; run
    # 52077493831, 2026-12-27 07:51Z — requests.exceptions.ReadTimeout in
    # _get_last_commit_dt did the same, because only HTTP statuses were retried and
    # the exception escaped the loop before any retry could happen).
    _last_resp = None
    for _attempt in range(4):
        try:
            _last_resp = requests.request(
                method, f"{API_BASE}{path}", headers=headers, timeout=30, **kwargs
            )
        except requests.RequestException as exc:
            if _attempt == 3:
                raise
            print(f"::warning::guardian: {method} {path} failed on attempt "
                  f"{_attempt + 1}/4 ({type(exc).__name__}: {exc}) - retrying")
            time.sleep(2 * (_attempt + 1))
            continue
        if _last_resp.status_code not in (500, 502, 503, 504):
            break
        if _attempt < 3:
            time.sleep(2 * (_attempt + 1))
    return _last_resp


def load_runs(repo: str, token: str, pages: int, per_page: int) -> List[Dict[str, Any]]:
    runs: List[Dict[str, Any]] = []
    for page in range(1, pages + 1):
        resp = gh_request(
            "GET",
            f"/repos/{repo}/actions/runs",
            token,
            params={"per_page": per_page, "page": page},
        )
        if resp.status_code != 200:
            if resp.status_code == 403 and "rate limit" in resp.text.lower():
                print("::warning::guardian: GitHub REST rate limit hit — skipping this cycle")
                return []
            raise RuntimeError(f"Failed to fetch runs page {page}: {resp.status_code} {resp.text[:300]}")
        payload = resp.json()
        chunk = payload.get("workflow_runs", [])
        if not chunk:
            break
        runs.extend(chunk)
    return runs


def load_workflows(repo: str, token: str, pages: int = 5, per_page: int = 100) -> List[Dict[str, Any]]:
    workflows: List[Dict[str, Any]] = []
    for page in range(1, pages + 1):
        resp = gh_request(
            "GET",
            f"/repos/{repo}/actions/workflows",
            token,
            params={"per_page": per_page, "page": page},
        )
        if resp.status_code != 200:
            if resp.status_code == 403 and "rate limit" in resp.text.lower():
                print("::warning::guardian: GitHub REST rate limit hit (workflows) — skipping this cycle")
                return []
            raise RuntimeError(f"Failed to fetch workflows page {page}: {resp.status_code} {resp.text[:300]}")
        payload = resp.json()
        chunk = payload.get("workflows", [])
        if not chunk:
            break
        workflows.extend(chunk)
        if len(chunk) < per_page:
            break
    return workflows


def find_unresolved_latest_failures(
    runs: List[Dict[str, Any]],
    target_branch: str,
) -> List[Dict[str, Any]]:
    grouped: Dict[Tuple[int, str], List[Dict[str, Any]]] = defaultdict(list)
    for run in runs:
        wid = run.get("workflow_id")
        branch = run.get("head_branch")
        if wid is None or not branch:
            continue
        if target_branch and branch != target_branch:
            continue
        grouped[(int(wid), branch)].append(run)

    unresolved: List[Dict[str, Any]] = []
    for (_wid, _branch), items in grouped.items():
        items.sort(key=lambda r: r.get("created_at", ""), reverse=True)
        latest = items[0]
        if latest.get("status") != "completed":
            continue
        if latest.get("conclusion") not in BAD_CONCLUSIONS:
            continue
        unresolved.append(
            {
                "run_id": latest.get("id"),
                "run_number": latest.get("run_number"),
                "workflow_id": latest.get("workflow_id"),
                "workflow_name": latest.get("name"),
                "branch": latest.get("head_branch"),
                "conclusion": latest.get("conclusion"),
                "created_at": latest.get("created_at"),
                "run_attempt": latest.get("run_attempt", 1),
                "html_url": latest.get("html_url"),
            }
        )

    unresolved.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return unresolved


def find_chronic_cancelled_workflows(
    runs: List[Dict[str, Any]],
    target_branch: str,
    *,
    window: int = 15,
    min_cancelled: int = 4,
    min_runs_in_window: int = 5,
    min_hours_since_success: float = 48.0,
    now: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """
    Flag workflows that keep finishing as *cancelled* on *target_branch* with no
    recent *success* — typical of concurrency preemption, queue overload, or
    timeouts killing every run.

    Uses only runs present in *runs* (same pages as the main scan); tune
    FAILURE_GUARD_PAGES / per_page if you need a longer lookback.
    """
    now = now or datetime.now(timezone.utc)
    grouped: Dict[Tuple[int, str], List[Dict[str, Any]]] = defaultdict(list)
    for run in runs:
        wid = run.get("workflow_id")
        branch = run.get("head_branch")
        if wid is None or not branch:
            continue
        if target_branch and branch != target_branch:
            continue
        grouped[(int(wid), branch)].append(run)

    alerts: List[Dict[str, Any]] = []
    for (wid, branch), items in grouped.items():
        items.sort(key=lambda r: r.get("created_at", ""), reverse=True)
        if not items:
            continue
        latest = items[0]
        if latest.get("status") != "completed":
            continue
        if latest.get("conclusion") != "cancelled":
            continue

        window_items = items[:window]
        if len(window_items) < min_runs_in_window:
            continue

        n_cancel = sum(
            1
            for r in window_items
            if r.get("status") == "completed" and r.get("conclusion") == "cancelled"
        )
        n_success = sum(
            1
            for r in window_items
            if r.get("status") == "completed" and r.get("conclusion") == "success"
        )
        if n_cancel < min_cancelled or n_success > 0:
            continue

        last_success_at: Optional[str] = None
        for r in items:
            if r.get("status") == "completed" and r.get("conclusion") == "success":
                last_success_at = r.get("created_at")
                break

        hours_since_success: Optional[float] = None
        if last_success_at:
            dt_succ = _iso_to_dt(last_success_at)
            if dt_succ:
                hours_since_success = (now - dt_succ).total_seconds() / 3600.0
        else:
            hours_since_success = None

        if last_success_at is not None and hours_since_success is not None:
            if hours_since_success < min_hours_since_success:
                continue

        wf_name = latest.get("name") or f"workflow-{wid}"
        alerts.append(
            {
                "workflow_id": wid,
                "workflow_name": wf_name,
                "branch": branch,
                "latest_run_id": latest.get("id"),
                "latest_created_at": latest.get("created_at"),
                "window_size": len(window_items),
                "cancelled_in_window": n_cancel,
                "success_in_window": n_success,
                "last_success_at": last_success_at,
                "hours_since_success": round(hours_since_success, 2)
                if hours_since_success is not None
                else None,
            }
        )

    alerts.sort(key=lambda x: (-(x.get("cancelled_in_window") or 0), x.get("workflow_name", "")))
    return alerts


def evaluate_workflow_health(
    workflows: List[Dict[str, Any]],
    runs: List[Dict[str, Any]],
    stale_hours: float,
    now: Optional[datetime] = None,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    now = now or datetime.now(timezone.utc)

    latest_by_workflow: Dict[int, Dict[str, Any]] = {}
    for run in runs:
        wid = run.get("workflow_id")
        if wid is None:
            continue
        wid_i = int(wid)
        existing = latest_by_workflow.get(wid_i)
        if not existing or (run.get("created_at", "") > existing.get("created_at", "")):
            latest_by_workflow[wid_i] = run

    # How far back the loaded sample actually reaches. This repo produces ~188 runs
    # per 30 minutes, so FAILURE_GUARD_PAGES=6 (600 runs) is a ~1.6-hour lookback.
    # A workflow absent from that window has NOT never run — it just ran earlier than
    # the sample (#1966). Reporting the two as the same thing made the monitor claim
    # 208 of 440 workflows had never run, which cannot be used to decide what to
    # re-enable.
    _created = [c for c in (_iso_to_dt(r.get("created_at")) for r in runs) if c]
    window_hours = round((now - min(_created)).total_seconds() / 3600.0, 1) if _created else 0.0

    disabled: List[Dict[str, Any]] = []
    stale: List[Dict[str, Any]] = []
    for wf in workflows:
        wid = int(wf.get("id", 0))
        name = wf.get("name") or wf.get("path") or f"workflow-{wid}"
        path = wf.get("path", "")
        state = wf.get("state", "unknown")

        if state in {"disabled_manually", "disabled_inactivity"}:
            disabled.append(
                {
                    "workflow_id": wid,
                    "workflow_name": name,
                    "path": path,
                    "state": state,
                }
            )
            continue

        latest = latest_by_workflow.get(wid)
        if not latest:
            stale.append(
                {
                    "workflow_id": wid,
                    "workflow_name": name,
                    "path": path,
                    "state": state,
                    "created_at": None,
                    "age_hours": None,
                    "reason": "not_in_window",
                    "window_hours": window_hours,
                    "note": (
                        "no run in the fetched sample; this is not evidence the "
                        "workflow never ran (see window_hours)"
                    ),
                }
            )
            continue

        created = _iso_to_dt(latest.get("created_at"))
        if not created:
            continue
        age_h = (now - created).total_seconds() / 3600.0
        if age_h > stale_hours:
            stale.append(
                {
                    "workflow_id": wid,
                    "workflow_name": name,
                    "path": path,
                    "state": state,
                    "created_at": latest.get("created_at"),
                    "age_hours": round(age_h, 2),
                    "reason": f"latest_run_older_than_{stale_hours:.0f}h",
                }
            )

    disabled.sort(key=lambda x: (x.get("state", ""), x.get("workflow_name", "")))
    stale.sort(key=lambda x: (x.get("age_hours") is None, -(x.get("age_hours") or 0.0)))
    return disabled, stale


def rerun_failed_jobs(repo: str, token: str, run_id: int) -> tuple[bool, str]:
    resp = gh_request("POST", f"/repos/{repo}/actions/runs/{run_id}/rerun-failed-jobs", token)
    if resp.status_code in (201, 202):
        return True, f"rerun requested ({resp.status_code})"
    return False, f"{resp.status_code}: {resp.text[:250]}"


def failed_step_names(repo: str, token: str, run_id: int) -> list[str]:
    """Names of the failed steps in a run. One API call, no log download.

    Used to skip re-running failures that are known to be non-transient. A name
    match is coarser than a log annotation, but it costs one request and covers
    the case the guardian kept hitting: a workflow whose single failing step fails
    the same way on every attempt (#1966).
    """
    resp = gh_request("GET", f"/repos/{repo}/actions/runs/{run_id}/jobs", token, params={"per_page": 100})
    if resp.status_code != 200:
        return []
    names: list[str] = []
    try:
        payload = resp.json()
    except ValueError:
        return []
    for job in payload.get("jobs", []) or []:
        for step in job.get("steps") or []:
            if step.get("conclusion") == "failure":
                names.append(str(step.get("name") or ""))
    return names


def post_discord_summary(webhook: str, report: Dict[str, Any]) -> None:
    if not webhook:
        return
    unresolved = report.get("unresolved_failures", [])
    disabled = report.get("disabled_workflows", [])
    stale_workflows = report.get("stale_workflows", [])
    chronic_cancel = report.get("chronic_cancel_workflows", [])
    rerun_ok = [r for r in unresolved if r.get("rerun_triggered")]
    rerun_fail = [r for r in unresolved if r.get("rerun_attempted") and not r.get("rerun_triggered")]

    lines = [
        f"Scanned runs: {report.get('runs_scanned', 0)}",
        f"Unresolved failures: {len(unresolved)}",
        f"Reruns triggered: {len(rerun_ok)}",
        f"Rerun failures: {len(rerun_fail)}",
        f"Chronic cancel (no recent success): {len(chronic_cancel)}",
        f"Disabled workflows: {len(disabled)}",
        f"Stale workflows: {len(stale_workflows)}",
    ]
    if unresolved:
        lines.append("")
        lines.append("Latest unresolved:")
        for row in unresolved[:5]:
            lines.append(
                f"- {row.get('workflow_name')} #{row.get('run_number')} ({row.get('conclusion')})"
            )
    if disabled:
        lines.append("")
        lines.append("Disabled workflows:")
        for row in disabled[:5]:
            lines.append(f"- {row.get('workflow_name')} ({row.get('state')})")
    if stale_workflows:
        lines.append("")
        lines.append("Stale workflows:")
        for row in stale_workflows[:5]:
            age = row.get("age_hours")
            age_txt = f"{age:.1f}h" if isinstance(age, (int, float)) else "never"
            lines.append(f"- {row.get('workflow_name')} ({age_txt})")
    if chronic_cancel:
        lines.append("")
        lines.append("Chronic cancellations (latest=cancelled, no success in window):")
        for row in chronic_cancel[:5]:
            hs = row.get("hours_since_success")
            hs_txt = f"last ok {hs:.0f}h ago" if isinstance(hs, (int, float)) else "no success in scan"
            lines.append(
                f"- {row.get('workflow_name')} "
                f"({row.get('cancelled_in_window')}/{row.get('window_size')} cancelled, {hs_txt})"
            )

    payload = {
        "embeds": [
            {
                "title": "GitHub Actions Failure Guardian",
                "description": "\n".join(lines),
                "color": 15158332 if (unresolved or chronic_cancel) else 3066993,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ]
    }
    import time as _time
    for _attempt in range(3):
        try:
            r = requests.post(webhook, json=payload, timeout=10)
            if r.status_code in (200, 204):
                break
            if r.status_code == 429:
                _time.sleep(r.json().get("retry_after", 3))
                continue
            if _attempt < 2:
                _time.sleep(2 * (_attempt + 1))
                continue
            break
        except Exception:
            if _attempt < 2:
                _time.sleep(2 * (_attempt + 1))


## ---------------------------------------------------------------------------
#  Stale Data Watchdog
## ---------------------------------------------------------------------------

STALE_THRESHOLDS: Dict[str, float] = {
    "alpha_engine/data/active_picks.json": 3.0,
    "alpha_engine/data/contrarian_picks.json": 8.0,
    "claude_gainer_ml/tracker/short_term_active.json": 3.0,
    "battleground/data/active_picks.json": 3.0,
    "cross_aggregation/data/super_signals.json": 3.0,
}


def _get_last_commit_dt(repo: str, token: str, filepath: str) -> datetime | None:
    """Return the datetime of the most recent commit that touched *filepath*."""
    resp = gh_request(
        "GET",
        f"/repos/{repo}/commits",
        token,
        params={"path": filepath, "per_page": 1, "sha": "main"},
    )
    if resp.status_code != 200:
        return None
    commits = resp.json()
    if not commits:
        return None
    date_str = (
        commits[0]
        .get("commit", {})
        .get("committer", {})
        .get("date")
    )
    return _iso_to_dt(date_str)


def check_stale_data(repo: str, token: str) -> List[Dict[str, Any]]:
    """Check critical data files for staleness and return alerts."""
    now = datetime.now(timezone.utc)
    stale_files: List[Dict[str, Any]] = []

    for filepath, threshold_hours in STALE_THRESHOLDS.items():
        last_modified = _get_last_commit_dt(repo, token, filepath)
        if last_modified is None:
            stale_files.append({
                "file": filepath,
                "threshold_hours": threshold_hours,
                "age_hours": None,
                "reason": "file not found or API error",
            })
            continue

        age_hours = (now - last_modified).total_seconds() / 3600.0
        if age_hours > threshold_hours:
            stale_files.append({
                "file": filepath,
                "threshold_hours": threshold_hours,
                "age_hours": round(age_hours, 2),
                "reason": f"stale ({age_hours:.1f}h > {threshold_hours:.0f}h threshold)",
            })

    return stale_files


def post_discord_stale_alert(webhook: str, stale_files: List[Dict[str, Any]]) -> None:
    """Post a Discord embed listing stale data files."""
    if not webhook or not stale_files:
        return

    lines = [f"**{len(stale_files)}** critical data file(s) are stale:\n"]
    for entry in stale_files:
        age = entry.get("age_hours")
        age_str = f"{age:.1f}h" if age is not None else "unknown"
        lines.append(
            f"- `{entry['file']}` — age {age_str} "
            f"(threshold {entry['threshold_hours']:.0f}h)"
        )

    payload = {
        "embeds": [
            {
                "title": "Stale Data Watchdog Alert",
                "description": "\n".join(lines),
                "color": 15105570,  # orange
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ]
    }

    for _attempt in range(3):
        try:
            r = requests.post(webhook, json=payload, timeout=10)
            if r.status_code in (200, 204):
                break
            if r.status_code == 429:
                time.sleep(r.json().get("retry_after", 3))
                continue
            if _attempt < 2:
                time.sleep(2 * (_attempt + 1))
                continue
            break
        except Exception:
            if _attempt < 2:
                time.sleep(2 * (_attempt + 1))


def detect_masked_failures(
    repo: str,
    token: str,
    runs: List[Dict[str, Any]],
    *,
    max_runs: int = 120,
    masker_workflows: frozenset = frozenset(),
    max_annotation_checks: int = 30,
) -> List[Dict[str, Any]]:
    """Detect "green but lying" runs: a job with conclusion=success that contains
    a step which actually failed (masked by continue-on-error: true) or emitted
    failure-level error annotations. The top-level guardian keys only on job
    conclusion, so these are otherwise invisible.

    Bounded to the most recent *max_runs* completed-success runs to stay within the
    API quota. If *masker_workflows* is non-empty, only those workflow names are probed.
    """
    masked: List[Dict[str, Any]] = []
    ann_checks = 0
    candidates = [
        r for r in runs
        if r.get("status") == "completed" and r.get("conclusion") == "success"
        and (not masker_workflows or r.get("name") in masker_workflows)
    ][:max_runs]
    for run in candidates:
        rid = run.get("id")
        if rid is None:
            continue
        resp = gh_request(
            "GET", f"/repos/{repo}/actions/runs/{rid}/jobs", token,
            params={"per_page": 100},
        )
        if resp.status_code != 200:
            continue
        for job in resp.json().get("jobs", []):
            if job.get("conclusion") != "success":
                continue
            failed = [
                {"name": st.get("name"), "conclusion": st.get("conclusion"), "number": st.get("number")}
                for st in (job.get("steps") or [])
                if st.get("conclusion") in ("failure", "timed_out", "cancelled")
            ]
            if not failed and job.get("id") and ann_checks < max_annotation_checks:
                ann_checks += 1
                ann_resp = gh_request(
                    "GET", f"/repos/{repo}/check-runs/{job['id']}/annotations", token,
                    params={"per_page": 50},
                )
                if ann_resp.status_code == 200:
                    failed = [
                        {
                            "name": (a.get("title") or "error annotation")[:80],
                            "conclusion": "error_annotation",
                            "number": a.get("start_line") or 0,
                        }
                        for a in ann_resp.json()
                        if a.get("annotation_level") == "failure"
                        and "Process completed with exit code" not in (a.get("message") or "")
                    ]
            if failed:
                masked.append({
                    "run_id": rid,
                    "run_number": run.get("run_number"),
                    "workflow_name": run.get("name"),
                    "branch": run.get("head_branch"),
                    "created_at": run.get("created_at"),
                    "html_url": run.get("html_url"),
                    "job_name": job.get("name"),
                    "failed_step_count": len(failed),
                    "failed_steps": failed,
                })
        time.sleep(0.2)
    masked.sort(key=lambda x: (-x.get("failed_step_count", 0), x.get("workflow_name") or ""))
    return masked


def post_discord_masked_alert(webhook: str, masked: List[Dict[str, Any]]) -> None:
    """Post an amber Discord embed listing masked failures (green job, failed step)."""
    if not webhook or not masked:
        return
    lines = [f"**{len(masked)}** masked failure(s) detected (green job, failed step):"]
    for e in masked[:10]:
        steps = ", ".join((st.get("name") or "?") for st in e.get("failed_steps", [])[:3])
        lines.append(f"- `{e['workflow_name']}` / `{e['job_name']}` — {e['failed_step_count']} failed: {steps}")
    if len(masked) > 10:
        lines.append(f"... and {len(masked) - 10} more")
    payload = {"embeds": [{
        "title": "Masked Failures (green but lying)",
        "description": "\n".join(lines),
        "color": 16750848,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }]}
    try:
        requests.post(webhook, json=payload, timeout=10)
    except Exception:
        pass


def main() -> int:
    token = os.getenv("GIT_PAT_CLASSIC") or os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    repo = os.getenv("GITHUB_REPOSITORY", "eltonaguiar/findtorontoevents_antigravity.ca")
    branch = os.getenv("FAILURE_GUARD_BRANCH", "main")
    pages = int(os.getenv("FAILURE_GUARD_PAGES", "6"))
    per_page = int(os.getenv("FAILURE_GUARD_PER_PAGE", "100"))
    max_age_hours = float(os.getenv("FAILURE_GUARD_MAX_AGE_HOURS", "72"))
    # Comma-separated workflow names that must never be auto-retried (e.g.
    # verification jobs that fail by design until infra is fixed). Lowercased.
    excluded = {
        s.strip().lower()
        for s in os.getenv("FAILURE_GUARD_EXCLUDE", "").split(",")
        if s.strip()
    }
    # Comma-separated substrings matched against the NAMES of failed steps. A
    # workflow can be worth monitoring but pointless to auto-retry: alpha-engine-fast
    # failed every 2 h on a persistent geo-block, and each fire bought ~15 min of
    # runner time in retries no attempt could clear (#1966).
    excluded_signatures = [
        s.strip().lower()
        for s in os.getenv("FAILURE_GUARD_EXCLUDE_SIGNATURES", "").split(",")
        if s.strip()
    ]
    # Hard cap on re-runs per workflow run, so a permanent failure cannot be
    # retried forever (this is what created dozens of duplicate issues).
    max_attempt = int(os.getenv("FAILURE_GUARD_MAX_ATTEMPT", "3"))
    workflow_stale_hours = float(os.getenv("FAILURE_GUARD_WORKFLOW_STALE_HOURS", "168"))
    workflow_pages = int(os.getenv("FAILURE_GUARD_WORKFLOW_PAGES", "5"))
    chronic_window = int(os.getenv("FAILURE_GUARD_CHRONIC_WINDOW", "15"))
    chronic_min_cancelled = int(os.getenv("FAILURE_GUARD_CHRONIC_MIN_CANCELLED", "4"))
    chronic_min_runs = int(os.getenv("FAILURE_GUARD_CHRONIC_MIN_RUNS", "5"))
    chronic_min_hours_no_success = float(
        os.getenv("FAILURE_GUARD_CHRONIC_MIN_HOURS_NO_SUCCESS", "48")
    )

    if not token:
        print("Missing GITHUB_TOKEN/GH_TOKEN")
        return 1

    runs = load_runs(repo, token, pages=pages, per_page=per_page)
    workflows = load_workflows(repo, token, pages=workflow_pages, per_page=100)
    # 2026-12-24: load_runs()/load_workflows() return [] when GitHub answers 403
    # "rate limit", so a blind scan fell straight through and published -- and the
    # next step committed -- a clean bill of health. reports/actions_failure_guardian.json
    # at commit 16724e81 (12-24 07:24Z) has runs_scanned: 0, workflows_scanned: 0 and
    # every bucket empty, 30 min after a cycle that scanned 600 runs / 447 workflows.
    # An all-zero scan means "I could not see", never "all clear": fail loudly and
    # skip the commit so the last good report survives.
    if not runs:
        print(
            "::error::guardian: 0 workflow runs scanned (GitHub REST rate limit or "
            "API outage) -- refusing to publish a clean report"
        )
        return 1
    if not workflows:
        print(
            "::warning::guardian: 0 workflows scanned -- workflow-health buckets "
            "are blind this cycle"
        )
    unresolved = find_unresolved_latest_failures(runs, target_branch=branch)
    disabled_workflows, stale_workflows = evaluate_workflow_health(
        workflows=workflows,
        runs=runs,
        stale_hours=workflow_stale_hours,
    )
    chronic_cancel_workflows = find_chronic_cancelled_workflows(
        runs,
        target_branch=branch,
        window=chronic_window,
        min_cancelled=chronic_min_cancelled,
        min_runs_in_window=chronic_min_runs,
        min_hours_since_success=chronic_min_hours_no_success,
    )

    now = datetime.now(timezone.utc)
    for row in unresolved:
        row["rerun_attempted"] = False
        row["rerun_triggered"] = False
        row["rerun_message"] = ""

        created = _iso_to_dt(row.get("created_at"))
        age_h = ((now - created).total_seconds() / 3600.0) if created else 9999.0
        row["age_hours"] = round(age_h, 2)
        if age_h > max_age_hours:
            row["rerun_message"] = f"skipped (age {age_h:.1f}h > {max_age_hours:.1f}h)"
            continue

        _name = (row.get("workflow_name") or "").strip().lower()
        if _name in excluded:
            row["rerun_message"] = "skipped (workflow in FAILURE_GUARD_EXCLUDE)"
            continue
        if int(row.get("run_attempt") or 1) >= max_attempt:
            row["rerun_message"] = (
                f"skipped (run_attempt {row.get('run_attempt')} >= cap {max_attempt})"
            )
            continue
        if excluded_signatures:
            _steps = " | ".join(failed_step_names(repo, token, int(row["run_id"]))).lower()
            _hit = next((s for s in excluded_signatures if s in _steps), "")
            if _hit:
                row["rerun_message"] = (
                    f"skipped (failed step matches FAILURE_GUARD_EXCLUDE_SIGNATURES '{_hit}')"
                )
                continue

        run_id = int(row["run_id"])
        ok, msg = rerun_failed_jobs(repo, token, run_id)
        row["rerun_attempted"] = True
        row["rerun_triggered"] = ok
        row["rerun_message"] = msg
        # small pacing to avoid burst abuse
        time.sleep(0.4)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "repo": repo,
        "branch": branch,
        "runs_scanned": len(runs),
        "workflows_scanned": len(workflows),
        "unresolved_failures_count": len(unresolved),
        "unresolved_failures": unresolved,
        "disabled_workflows_count": len(disabled_workflows),
        "disabled_workflows": disabled_workflows,
        "stale_workflows_count": len(stale_workflows),
        "stale_workflows": stale_workflows,
        "chronic_cancel_workflows_count": len(chronic_cancel_workflows),
        "chronic_cancel_workflows": chronic_cancel_workflows,
    }

    report_path = Path("reports/actions_failure_guardian.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps(report, indent=2))

    post_discord_summary(os.getenv("DISCORD_WEBHOOK_URL", ""), report)

    if disabled_workflows:
        print(f"\n[Workflow Health] Disabled workflows: {len(disabled_workflows)}")
        for row in disabled_workflows[:20]:
            print(f"  - {row['workflow_name']} ({row['state']})")
    else:
        print("\n[Workflow Health] No disabled workflows found.")

    if stale_workflows:
        print(f"[Workflow Health] Stale workflows: {len(stale_workflows)}")
        for row in stale_workflows[:20]:
            age = row.get("age_hours")
            age_txt = f"{age:.1f}h" if isinstance(age, (int, float)) else "never"
            print(f"  - {row['workflow_name']} ({age_txt})")
    else:
        print("[Workflow Health] No stale workflows above threshold.")

    if chronic_cancel_workflows:
        print(
            f"\n[Chronic cancellations] {len(chronic_cancel_workflows)} workflow(s) "
            f"(latest=cancelled, ≥{chronic_min_cancelled} in last {chronic_window}, "
            f"0 success in window, no success in {chronic_min_hours_no_success:.0f}h+):"
        )
        for row in chronic_cancel_workflows[:25]:
            hs = row.get("hours_since_success")
            hs_txt = f"{hs:.1f}h since last success" if isinstance(hs, (int, float)) else "no success in scan range"
            print(
                f"  - {row['workflow_name']}: "
                f"{row['cancelled_in_window']}/{row['window_size']} cancelled — {hs_txt}"
            )
    else:
        print("\n[Chronic cancellations] No repeating cancel + stale-success pattern on scanned runs.")

    # --- Stale Data Watchdog ---
    stale_files = check_stale_data(repo, token)
    if stale_files:
        print(f"\n[Stale Data Watchdog] {len(stale_files)} stale file(s) detected:")
        for entry in stale_files:
            print(f"  - {entry['file']}: {entry['reason']}")
        post_discord_stale_alert(os.getenv("DISCORD_WEBHOOK_URL", ""), stale_files)
    else:
        print("\n[Stale Data Watchdog] All critical data files are fresh.")

    report["stale_data"] = stale_files

    # --- Masked Failures (green job, failed step or error annotation) ---
    masked_max = int(os.getenv("FAILURE_GUARD_MASKED_MAX_RUNS", "120"))
    _maskers_env = os.getenv("FAILURE_GUARD_MASKER_WORKFLOWS", "").strip()
    maskers = frozenset(x.strip() for x in _maskers_env.split(",") if x.strip())
    masked_failures = detect_masked_failures(repo, token, runs, max_runs=masked_max, masker_workflows=maskers)
    if masked_failures:
        print(f"\n[Masked Failures] {len(masked_failures)} green job(s) with failed steps:")
        for e in masked_failures[:15]:
            steps = ", ".join((st.get("name") or "?") for st in e.get("failed_steps", [])[:3])
            print(f"  - {e['workflow_name']} / {e['job_name']} ({e['failed_step_count']} failed: {steps})")
        post_discord_masked_alert(os.getenv("DISCORD_WEBHOOK_URL", ""), masked_failures)
    else:
        print("\n[Masked Failures] No green-but-lying jobs in scanned success runs.")
    report["masked_failures_count"] = len(masked_failures)
    report["masked_failures"] = masked_failures
    # Re-write report with stale data included
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return 0


if __name__ == "__main__":
    sys.exit(main())
