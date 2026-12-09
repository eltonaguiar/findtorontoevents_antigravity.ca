#!/usr/bin/env python3
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
"""GHA Queue & Duration Audit + stale-queue reaper (Phase 3)

Surfaces, without auto-fixing by default:
- Runs stuck `queued`/`waiting`/`pending` beyond a threshold (phantom queue)
<<<<<<< HEAD
=======
"""GHA Queue & Duration Audit (Phase 3)

Surfaces, without auto-fixing:
- Jobs/runs stuck `queued` or `pending` beyond a threshold (phantom queue)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
- `in_progress` jobs running beyond a duration threshold (runner hogs)
- Workflows whose latest completed run is a failure AND no success after it
- Per-workflow duration p50/p90 from recent completed runs

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
Optionally reaps the phantom queue (`--cancel-stale-queued`): a queued run never
expires on GitHub, so one zombie that enters a `cancel-in-progress: false`
concurrency group blocks every later run in that group forever. This repo has
already paid for that once: run 36580338652 sat queued from 2026-09-29T14:07:55Z
to 2026-10-04T04:55:26Z (4.6 days) and starved the `github-pages` group; only an
explicit cancel ended it. The reaper force-cancels queued/waiting/pending runs
older than `--max-queued-min` (default 30) and records every cancellation in the
report so the reaper's own effect is auditable. force-cancel answers 202
Accepted, not 204 — both are success.

Two measured variants of a stale queue entry exist on this repo:
- `pending` (blocked behind its concurrency group, zero jobs): force-cancel
  answers 202 and the run ends — proven by the deliberate-starvation harness in
  updates/2026-12-08-gha-queue-reaper.md.
- `queued` with zero jobs (GitHub's orphaned-run variant): the record never
  entered the scheduler queue, so cancel and force-cancel both answer 409
  "has not been queued yet" and delete is refused while queued. These do not
  block a group; they are recorded under `orphaned` with non-blocking proof,
  not retried as failures every cycle.

`queued_stuck` in the report is computed from the *status-scoped* listing the
reaper uses (`load_queued_runs`), unioned with the recency scan — never from the
recency scan alone. Until 2026-12-08 the audit counted stuck runs from the page
window while the reaper counted them by status, so one run printed
``Queued stuck >30m: 0`` next to ``[REAP] stale>30m=2``: the two phantoms were
11 h old and outside 400 newer runs. The report also carries
``queued_stuck_summary``, which splits the stuck count into orphaned (zero-job,
non-cancellable) and cancellable, so a permanently-true orphan count is not
misread as a new regression.

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
Reuses scripts/actions_failure_guardian.py helpers (load_runs, gh_request).

Usage:
  python tools/gha_queue_audit.py
  python tools/gha_queue_audit.py --out reports/gha_queue_audit.json
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
  # what the reaper would do (safe in CI, issues no writes):
  python tools/gha_queue_audit.py --cancel-stale-queued --max-queued-min 30 --dry-run
  # actually reap:
  python tools/gha_queue_audit.py --cancel-stale-queued --max-queued-min 30 \
      --self-run-id "$GITHUB_RUN_ID" --out reports/gha_queue_audit.json
  # prove the token has actions: write (hard-fails on 401/403):
  python tools/gha_queue_audit.py --verify-write-permission
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

Env:
  GITHUB_TOKEN / GH_TOKEN / GIT_PAT_CLASSIC
  GHA_AUDIT_REPO (default eltonaguiar/findtorontoevents_antigravity.ca)
  GHA_AUDIT_BRANCH (default main)
  GHA_AUDIT_PAGES (default 4)
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
  GHA_AUDIT_QUEUE_MINUTES (default 30; legacy fallback for --max-queued-min —
      the report uses one threshold for stuck runs, the reaper's)
  GHA_AUDIT_LONG_MINUTES (default 90)
  GHA_AUDIT_P90_MINUTES (default 60)  # flag workflows whose p90 exceeds this
  GHA_REAPER_MAX_QUEUED_MIN (default 30)   # CLI --max-queued-min wins
  GHA_REAPER_MAX_CANCELS (default 20)      # CLI --max-cancels wins
<<<<<<< HEAD
=======
  GHA_AUDIT_QUEUE_MINUTES (default 30)
  GHA_AUDIT_LONG_MINUTES (default 90)
  GHA_AUDIT_P90_MINUTES (default 60)  # flag workflows whose p90 exceeds this
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
"""
from __future__ import annotations

import argparse
import json
import os
<<<<<<< HEAD
<<<<<<< HEAD
import re
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
import re
>>>>>>> origin/main
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
<<<<<<< HEAD
<<<<<<< HEAD
from typing import Any, Dict, List, Optional, Sequence, Tuple
=======
from typing import Any, Dict, List, Tuple
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
from typing import Any, Dict, List, Optional, Sequence, Tuple
>>>>>>> origin/main

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.actions_failure_guardian import (  # noqa: E402
    gh_request,
    load_runs,
)

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# A run in any of these states has not been handed to a runner yet. `pending` is
# the legacy/CDP spelling of `queued`; `waiting` appears when a run is parked on
# a concurrency group or an environment gate.
QUEUE_STATUSES: Tuple[str, ...] = ("queued", "waiting", "pending")

# The reaper's own workflow is excluded from reaping: its concurrency group is
# dedicated and uses cancel-in-progress: true, so GitHub already supersedes a
# stale queued reaper run; force-cancelling ourselves adds no safety.
DEFAULT_EXCLUDED_WORKFLOWS: Tuple[str, ...] = (".github/workflows/gha-queue-audit.yml",)

# A queued run can be *legitimately* waiting behind a long job in its concurrency
# group (discord-bot.yml runs 355 min with cancel-in-progress: false, so a newer
# trigger sitting `pending` for hours is by design, not starvation). The reaper
# therefore never fires before the blocking run could have ended: a workflow's
# own job timeout plus a margin sets the floor. GitHub's default job timeout is
# 360 min, used when the workflow file or its timeout cannot be read.
DEFAULT_WORKFLOW_TIMEOUT_MIN = 360
QUEUE_TIMEOUT_MARGIN_MIN = 15

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

def _iso_to_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def _duration_minutes(started: str | None, completed: str | None, now: datetime) -> float:
    s = _iso_to_dt(started)
    if s is None:
        return 0.0
    e = _iso_to_dt(completed) or now
    return max(0.0, (e - s).total_seconds() / 60.0)


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def _normalize_run(run: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a run from either the REST API shape or the CDP-embedded
    Actions-page shape (state.status / createdAt.timestamp / enum names)."""
    def _ts(field: str, nested: str) -> str | None:
        v = run.get(field)
        if isinstance(v, str):
            return v
        obj = run.get(nested)
        if isinstance(obj, dict):
            return obj.get("timestamp")
        return None

    state = run.get("state") or {}
    status = run.get("status") or state.get("status")
    conclusion = run.get("conclusion") or state.get("conclusion")
    if isinstance(status, str) and status.startswith("WORKFLOW_RUN_STATUS_"):
        status = status.replace("WORKFLOW_RUN_STATUS_", "").lower()
    if isinstance(conclusion, str) and conclusion.startswith("WORKFLOW_RUN_CONCLUSION_"):
        conclusion = conclusion.replace("WORKFLOW_RUN_CONCLUSION_", "").lower()

    branch = run.get("head_branch") or run.get("headBranch")
    if not branch:
        b = run.get("branch")
        if isinstance(b, dict):
            branch = b.get("title") or b.get("name")
    if isinstance(branch, str) and branch.startswith("refs/heads/"):
        branch = branch[len("refs/heads/"):]

    wf_key = run.get("workflow_id") or run.get("workflowId") or run.get("workflowFilePath")

    return {
        "id": run.get("id"),
        "run_number": run.get("runNumber") or run.get("run_number"),
        "workflow_id": wf_key,
        "workflow_name": run.get("name") or run.get("workflowName"),
<<<<<<< HEAD
<<<<<<< HEAD
        "workflow_path": run.get("workflowFilePath") or run.get("path"),
=======
        "workflow_path": run.get("workflowFilePath"),
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        "workflow_path": run.get("workflowFilePath") or run.get("path"),
>>>>>>> origin/main
        "status": status,
        "conclusion": conclusion,
        "created_at": _ts("created_at", "createdAt"),
        "started_at": run.get("run_started_at") or _ts("created_at", "createdAt"),
        "completed_at": run.get("updated_at") or _ts("updated_at", "updatedAt"),
        "branch": branch,
        "html_url": run.get("html_url") or run.get("htmlUrl") or run.get("runUrl"),
    }


def audit(
    runs: List[Dict[str, Any]],
    now: datetime,
    queue_minutes: float,
    long_minutes: float,
    p90_minutes: float,
) -> Dict[str, Any]:
    queued_stuck: List[Dict[str, Any]] = []
    long_running: List[Dict[str, Any]] = []
    durations_by_wf: Dict[Any, List[float]] = defaultdict(list)
    latest_by_wf: Dict[Any, Dict[str, Any]] = {}

    for raw in runs:
        run = _normalize_run(raw)
        wid = run["workflow_id"]
        status = run["status"]
        dur = _duration_minutes(run["started_at"], run["completed_at"] if status == "completed" else None, now)

        if status == "completed":
            if wid is not None and dur > 0:
                durations_by_wf[wid].append(dur)
            if wid is not None:
                prev = latest_by_wf.get(wid)
                if prev is None or (run["created_at"] or "") > (prev["created_at"] or ""):
                    latest_by_wf[wid] = run
            continue

<<<<<<< HEAD
<<<<<<< HEAD
        if status in ("queued", "pending", "waiting"):
=======
        if status in ("queued", "pending"):
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        if status in ("queued", "pending", "waiting"):
>>>>>>> origin/main
            age = _duration_minutes(run["created_at"], None, now)
            if age >= queue_minutes:
                queued_stuck.append({
                    "run_id": run["id"],
                    "run_number": run["run_number"],
                    "workflow_name": run["workflow_name"],
<<<<<<< HEAD
<<<<<<< HEAD
                    "workflow_path": run["workflow_path"],
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
                    "workflow_path": run["workflow_path"],
>>>>>>> origin/main
                    "workflow_id": wid,
                    "status": status,
                    "branch": run["branch"],
                    "created_at": run["created_at"],
                    "age_minutes": round(age, 1),
                })
            continue

        if status == "in_progress":
            if dur >= long_minutes:
                long_running.append({
                    "run_id": run["id"],
                    "run_number": run["run_number"],
                    "workflow_name": run["workflow_name"],
                    "workflow_id": wid,
                    "branch": run["branch"],
                    "started_at": run["started_at"],
                    "duration_minutes": round(dur, 1),
                })

    duration_stats: List[Dict[str, Any]] = []
    for wid, vals in durations_by_wf.items():
        if not vals:
            continue
        p50 = _percentile(vals, 50)
        p90 = _percentile(vals, 90)
        if p90 >= p90_minutes:
            latest = latest_by_wf.get(wid) or {}
            duration_stats.append({
                "workflow_id": wid,
                "workflow_name": latest.get("workflow_name"),
                "n": len(vals),
                "p50_minutes": round(p50, 1),
                "p90_minutes": round(p90, 1),
                "max_minutes": round(max(vals), 1),
            })
    duration_stats.sort(key=lambda x: -x["p90_minutes"])

    failed_no_success: List[Dict[str, Any]] = []
    for wid, latest in latest_by_wf.items():
        if latest.get("status") != "completed":
            continue
        if latest.get("conclusion") in ("failure", "timed_out", "startup_failure", "stale", "action_required"):
            failed_no_success.append({
                "workflow_id": wid,
                "workflow_name": latest.get("workflow_name"),
                "run_id": latest.get("id"),
                "run_number": latest.get("run_number"),
                "conclusion": latest.get("conclusion"),
                "created_at": latest.get("created_at"),
                "html_url": latest.get("html_url"),
            })
    failed_no_success.sort(key=lambda x: x.get("created_at") or "")

    return {
        "queued_stuck": queued_stuck,
        "long_running": long_running,
        "duration_stats": duration_stats,
        "failed_no_success": failed_no_success,
    }


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# ---------------------------------------------------------------------------
# stale-queue reaper
# ---------------------------------------------------------------------------

def workflow_queue_floor(
    workflow_path: str | None,
    repo_root: Path,
    margin_min: float = QUEUE_TIMEOUT_MARGIN_MIN,
) -> float:
    """Minutes a run may legitimately sit queued behind the workflow's own job.

    Reads the workflow file's `timeout-minutes:` values (plain regex, no PyYAML
    dependency in the Actions runner) and returns the largest plus a margin. If
    the file is absent or declares no timeout, GitHub's 360-minute default is
    assumed — conservative, but it still catches multi-hour/day zombies.
    """
    if not workflow_path:
        return DEFAULT_WORKFLOW_TIMEOUT_MIN + margin_min
    candidate = (repo_root / workflow_path.lstrip("/")).resolve()
    try:
        candidate.relative_to(repo_root.resolve())
    except ValueError:
        return DEFAULT_WORKFLOW_TIMEOUT_MIN + margin_min
    if not candidate.is_file():
        return DEFAULT_WORKFLOW_TIMEOUT_MIN + margin_min
    try:
        text = candidate.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return DEFAULT_WORKFLOW_TIMEOUT_MIN + margin_min
    timeouts = [int(m) for m in re.findall(r"^\s*timeout-minutes:\s*['\"]?(\d+)", text, re.MULTILINE)]
    if not timeouts:
        return DEFAULT_WORKFLOW_TIMEOUT_MIN + margin_min
    return float(max(timeouts)) + margin_min


def load_queued_runs(
    repo: str,
    token: str,
    statuses: Sequence[str] = QUEUE_STATUSES,
    per_page: int = 100,
    max_pages: int = 20,
    meta: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    """List runs by *status*, not by recency.

    `GET /actions/runs` with no filter returns the newest runs first, so a run
    that has been queued for days drops out of any fixed page window as soon as
    the repo produces enough newer runs. That is precisely how a silent
    multi-day starvation hides. The status filter is not time-bounded: GitHub
    keeps returning a queued run until it is cancelled, however old it is, so
    this call sees a 5-day-old zombie that a recency scan would miss.
    """
    seen: set = set()
    out: List[Dict[str, Any]] = []
    reported_total = 0
    for status in statuses:
        status_seen = 0
        page = 1
        while page <= max_pages:
            resp = gh_request(
                "GET",
                f"/repos/{repo}/actions/runs",
                token,
                params={"status": status, "per_page": per_page, "page": page},
            )
            if resp.status_code != 200:
                if resp.status_code == 403 and "rate limit" in resp.text.lower():
                    print(f"::warning::queue reaper: rate limit listing status={status} — using what was fetched")
                    break
                raise RuntimeError(
                    f"Failed to list status={status} runs (page {page}): "
                    f"{resp.status_code} {resp.text[:300]}"
                )
            payload = resp.json()
            page_total = int(payload.get("total_count") or 0)
            reported_total = max(reported_total, page_total)
            chunk = payload.get("workflow_runs", [])
            if not chunk:
                break
            status_seen += len(chunk)
            for raw in chunk:
                rid = raw.get("id")
                if rid is None or rid in seen:
                    continue
                seen.add(rid)
                out.append(raw)
            # Do NOT stop on a short page: GitHub returned a 1-item page for a
            # 109-run queue during a burst (page 2 short, items on page 3), which
            # would hide exactly the old entry the reaper is looking for. Page
            # until total_count is reached (bounded by max_pages).
            if page_total and status_seen >= page_total:
                break
            if not page_total and len(chunk) < per_page:
                break
            page += 1
    if meta is not None:
        meta["api_reported_total"] = reported_total
        # GitHub can omit runs that its record still reports as queued (the
        # orphaned variant, seen during queue bursts). Never let that look like
        # an empty queue: expose it so the report and the log say so.
        meta["listing_truncated"] = reported_total > len(out)
    return out


def _queue_candidate(run: Dict[str, Any], age_minutes: float, threshold_minutes: float | None = None) -> Dict[str, Any]:
    return {
        "run_id": run["id"],
        "run_number": run["run_number"],
        "workflow": run["workflow_name"],
        "workflow_name": run["workflow_name"],
        "workflow_path": run["workflow_path"],
        "workflow_id": run["workflow_id"],
        "branch": run["branch"],
        "status_before": run["status"],
        "created_at": run["created_at"],
        "queued_age_minutes": round(age_minutes, 1),
        "effective_threshold_minutes": round(threshold_minutes, 1) if threshold_minutes is not None else None,
        "html_url": run["html_url"],
    }


def select_stale_queued(
    runs: Sequence[Dict[str, Any]],
    now: datetime,
    max_queued_min: float,
    *,
    exclude_workflow_paths: Sequence[str] = (),
    exclude_run_ids: Sequence[str] = (),
    only_workflow_paths: Sequence[str] = (),
    repo_root: Path | None = None,
    timeout_margin_min: float = QUEUE_TIMEOUT_MARGIN_MIN,
) -> List[Dict[str, Any]]:
    """Runs still queued/waiting past the threshold after creation.

    Threshold = max(max_queued_min, workflow job timeout + margin) when
    `repo_root` is given, so a run parked behind a deliberately long job is not
    mistaken for a zombie. A run with no parseable created_at is skipped rather
    than cancelled blind.
    """
    floors: Dict[str, float] = {}
    excluded_paths = {p for p in exclude_workflow_paths if p}
    excluded_ids = {str(i) for i in exclude_run_ids if str(i)}
    only_paths = {p for p in only_workflow_paths if p}
    stale: List[Dict[str, Any]] = []
    for raw in runs:
        run = _normalize_run(raw)
        if run["status"] not in QUEUE_STATUSES:
            continue
        if run["id"] is None or str(run["id"]) in excluded_ids:
            continue
        if run["workflow_path"] in excluded_paths:
            continue
        if only_paths and run["workflow_path"] not in only_paths:
            continue
        created = _iso_to_dt(run["created_at"])
        if created is None:
            continue
        age = max(0.0, (now - created).total_seconds() / 60.0)
        threshold = max_queued_min
        if repo_root is not None:
            path = run["workflow_path"] or ""
            if path not in floors:
                floors[path] = workflow_queue_floor(path, repo_root, timeout_margin_min)
            threshold = max(max_queued_min, floors[path])
        if age < threshold:
            continue
        stale.append(_queue_candidate(run, age, threshold))
    stale.sort(key=lambda x: -x["queued_age_minutes"])
    return stale


def _jobs_count(repo: str, token: str, run_id: Any) -> Any:
    resp = gh_request("GET", f"/repos/{repo}/actions/runs/{run_id}/jobs", token, params={"per_page": 1})
    if resp.status_code != 200:
        return None
    try:
        return resp.json().get("total_count")
    except Exception:
        return None


def _latest_completed_by_workflow(runs: Sequence[Dict[str, Any]]) -> Dict[Any, str]:
    latest: Dict[Any, str] = {}
    for raw in runs:
        run = _normalize_run(raw)
        if run["status"] != "completed":
            continue
        wid = run["workflow_id"]
        ts = run["created_at"] or ""
        if wid is not None and ts > latest.get(wid, ""):
            latest[wid] = ts
    return latest


def reap_stale_queued(
    candidates: Sequence[Dict[str, Any]],
    repo: str,
    token: str,
    now: datetime,
    *,
    dry_run: bool,
    max_cancels: int,
    recent_runs: Sequence[Dict[str, Any]] = (),
) -> Dict[str, List[Dict[str, Any]]]:
    """Force-cancel stale queued runs (or just report them in dry-run mode).

    `force-cancel` is used instead of `cancel` because a queued run has no runner
    to receive the polite cancel request; GitHub's own docs note plain cancel can
    be a no-op there.

    Immediately before each cancel the run is re-read: if it started while we
    were scanning, we must NOT force-cancel it (that would kill a running job).
    """
    cancelled: List[Dict[str, Any]] = []
    would_cancel: List[Dict[str, Any]] = []
    orphaned: List[Dict[str, Any]] = []
    failed: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    latest_completed = _latest_completed_by_workflow(recent_runs)

    for cand in candidates:
        if not dry_run and (len(cancelled) + len(failed)) >= max_cancels:
            skipped.append({**cand, "skip_reason": "max_cancels", "max_cancels": max_cancels})
            continue

        rid = cand["run_id"]
        check = gh_request("GET", f"/repos/{repo}/actions/runs/{rid}", token)
        if check.status_code != 200:
            failed.append({
                **cand,
                "mode": "force-cancel",
                "http_status": check.status_code,
                "ok": False,
                "reaped_at": now.isoformat(),
                "error": f"status re-check failed: {check.status_code} {check.text[:200]}",
            })
            continue
        live = _normalize_run(check.json())
        if live["status"] not in QUEUE_STATUSES:
            skipped.append({
                **cand,
                "skip_reason": "started_since_scan",
                "status_now": live["status"],
            })
            continue

        if dry_run:
            would_cancel.append({**cand, "mode": "dry-run", "reaped_at": now.isoformat()})
            continue

        resp = gh_request("POST", f"/repos/{repo}/actions/runs/{rid}/force-cancel", token)
        record = {
            **cand,
            "mode": "force-cancel",
            "http_status": resp.status_code,
            "reaped_at": now.isoformat(),
            "ok": resp.status_code in (200, 202, 204),
        }
        # force-cancel answers 202 Accepted (cancel answers 204); both mean the
        # queue entry is gone. 200 is accepted defensively.
        if resp.status_code in (200, 202, 204):
            cancelled.append(record)
            continue

        body = (resp.text or "").lower()
        if resp.status_code == 409 and "has not been queued yet" in body:
            # Known GitHub variant: the run record reports `queued` but never
            # entered the scheduler queue (zero jobs), so there is nothing for
            # cancel or force-cancel to remove and both answer 409. GitHub's
            # only suggested remedy (delete) is refused with 403 while the run
            # is queued. Such a phantom cannot starve a group: record it, prove
            # non-blocking from the run history, and stop calling it a failure
            # so the reaper does not cry wolf every cycle.
            jobs = _jobs_count(repo, token, rid)
            newer = latest_completed.get(cand.get("workflow_id"), "")
            non_blocking = bool(newer and newer > (cand.get("created_at") or ""))
            orphaned.append({
                **record,
                "ok": False,
                "jobs": jobs,
                "orphan_reason": "record says queued but it never entered the scheduler queue (zero jobs); "
                                 "cancel and force-cancel both answer 409 'has not been queued yet'",
                "delete_http_status": None,
                "newer_run_completed_after": newer or None,
                "non_blocking": non_blocking,
            })
            continue
        if resp.status_code == 409 and "completed" in body:
            # Raced with the run finishing between the re-check and the POST.
            skipped.append({**cand, "skip_reason": "became_terminal", "http_status": 409})
            continue
        record["error"] = resp.text[:300]
        failed.append(record)

    return {
        "cancelled": cancelled,
        "would_cancel": would_cancel,
        "orphaned": orphaned,
        "failed": failed,
        "skipped": skipped,
    }


def verify_write_permission(repo: str, token: str) -> Dict[str, Any]:
    """Prove the token can call the write endpoint without cancelling anything.

    Picks an already-completed run and POSTs force-cancel. A terminal run can
    never be cancelled, so GitHub answers 409 ("Cannot cancel a workflow run
    that is completed") — that is proof the write scope was accepted. A token
    without `actions: write` gets 403 ("Resource not accessible by
    integration") before the run state is even considered.
    """
    listing = gh_request(
        "GET",
        f"/repos/{repo}/actions/runs",
        token,
        params={"status": "completed", "per_page": 1, "page": 1},
    )
    if listing.status_code != 200:
        return {
            "ok": False,
            "http_status": listing.status_code,
            "error": f"could not list completed runs: {listing.status_code} {listing.text[:200]}",
        }
    runs = listing.json().get("workflow_runs", [])
    if not runs:
        return {"ok": False, "error": "no completed run available to probe"}
    probe_id = runs[0]["id"]
    probe = gh_request("POST", f"/repos/{repo}/actions/runs/{probe_id}/force-cancel", token)
    authorized = probe.status_code in (200, 202, 204, 409, 422)
    return {
        "ok": authorized,
        "probe_run_id": probe_id,
        "http_status": probe.status_code,
        "detail": probe.text[:300],
        "interpretation": (
            "write scope accepted (terminal run rejected the cancel)"
            if authorized and probe.status_code == 409
            else "write scope accepted" if authorized
            else "write scope missing — declare `actions: write` in the workflow permissions block"
        ),
    }


def _empty_audit() -> Dict[str, Any]:
    return {"queued_stuck": [], "long_running": [], "duration_stats": [], "failed_no_success": []}


def _merge_runs(*groups: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Union run listings, keeping the first copy of each run id.

    The recency scan and the status-scoped queue listing overlap: a queued run
    recent enough to be in the first 400 runs appears in both. Dedupe by id so
    `audit()` never sees (and never double-counts) the same run twice.
    """
    seen: set = set()
    out: List[Dict[str, Any]] = []
    for group in groups:
        for raw in group:
            rid = raw.get("id") if isinstance(raw, dict) else None
            key = ("id", str(rid)) if rid is not None else ("obj", id(raw))
            if key in seen:
                continue
            seen.add(key)
            out.append(raw)
    return out


def summarize_queued_stuck(
    stuck: Sequence[Dict[str, Any]],
    *,
    cancelled: Sequence[Dict[str, Any]],
    orphaned: Sequence[Dict[str, Any]],
    failed: Sequence[Dict[str, Any]],
    reaper_enabled: bool,
    dry_run: bool,
    incomplete: bool = False,
) -> Dict[str, Any]:
    """Split `queued_stuck` into orphaned (non-cancellable) and cancellable.

    A bare count cannot distinguish a new regression from the two known 11-hour
    zero-job phantoms that answer 409 to every cancel. The reap outcome already
    separates `orphaned` from `cancelled`; this is the report-level split a
    human (or an alert) reads.
    """
    total = len(stuck)
    orphan_ids = [o.get("run_id") for o in orphaned]
    cancelled_ids = [c.get("run_id") for c in cancelled]
    failed_ids = [f.get("run_id") for f in failed]
    summary: Dict[str, Any] = {
        "total": total,
        "orphaned": None,
        "orphaned_run_ids": [],
        "cancelled": 0,
        "failed": 0,
        "cancellable": None,
        "unresolved": None,
        "unresolved_run_ids": [],
        "split_known": False,
        "incomplete": bool(incomplete),
    }
    if not reaper_enabled:
        summary["note"] = (
            "reaper disabled: run with --cancel-stale-queued to split orphaned "
            "(zero-job, non-cancellable) from cancellable stuck runs"
        )
        return summary
    if dry_run:
        summary["cancellable"] = total
        summary["unresolved"] = total
        summary["unresolved_run_ids"] = [s.get("run_id") for s in stuck]
        summary["note"] = (
            "dry-run: the orphan split is only proven by the force-cancel 409, "
            "which a dry run does not issue"
        )
        return summary
    resolved = set(orphan_ids) | set(cancelled_ids) | set(failed_ids)
    unresolved = [s.get("run_id") for s in stuck if s.get("run_id") not in resolved]
    summary.update({
        "orphaned": len(orphaned),
        "orphaned_run_ids": orphan_ids,
        "cancelled": len(cancelled),
        "failed": len(failed),
        "cancellable": total - len(orphaned),
        "unresolved": len(unresolved),
        "unresolved_run_ids": unresolved,
        "split_known": True,
        "note": (
            f"{len(orphaned)} of {total} stuck runs are zero-job phantoms: the record "
            "says queued but it never entered the scheduler queue, so cancel and "
            "force-cancel answer 409. They are recorded as orphaned + non_blocking, "
            "not as failures."
            if orphaned
            else "no zero-job phantoms among the stuck runs"
        ),
    })
    return summary


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="reports/gha_queue_audit.json")
    ap.add_argument(
        "--cancel-stale-queued",
        action="store_true",
        help="force-cancel queued/waiting runs older than --max-queued-min",
    )
    ap.add_argument(
        "--max-queued-min",
        type=float,
        # One threshold feeds both the report and the reaper. GHA_AUDIT_QUEUE_MINUTES
        # is the pre-reaper spelling; kept as a fallback so an older invoker does
        # not silently revert to 30.
        default=float(
            os.getenv("GHA_REAPER_MAX_QUEUED_MIN")
            or os.getenv("GHA_AUDIT_QUEUE_MINUTES")
            or "30"
        ),
        help="queued age after which a run is stuck/reaped (default 30)",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="with --cancel-stale-queued: report what would be cancelled, issue no writes",
    )
    ap.add_argument(
        "--queue-timeout-margin-min",
        type=float,
        default=QUEUE_TIMEOUT_MARGIN_MIN,
        help="minutes added to a workflow's own job timeout when deriving its queue threshold",
    )
    ap.add_argument(
        "--no-timeout-floor",
        action="store_true",
        help="diagnostics only: ignore each workflow's own job timeout when deriving the queue threshold",
    )
    ap.add_argument(
        "--max-cancels",
        type=int,
        default=int(os.getenv("GHA_REAPER_MAX_CANCELS", "20")),
        help="hard cap on cancellations per run (safety valve, default 20)",
    )
    ap.add_argument(
        "--self-run-id",
        default=os.getenv("GITHUB_RUN_ID", ""),
        help="this run's id, never reaped",
    )
    ap.add_argument(
        "--exclude-workflow",
        action="append",
        default=list(DEFAULT_EXCLUDED_WORKFLOWS),
        help="workflow file path to never reap (repeatable)",
    )
    ap.add_argument(
        "--only-workflow",
        action="append",
        default=[],
        help="restrict reaping to this workflow file path (repeatable; default: every workflow)",
    )
    ap.add_argument(
        "--verify-write-permission",
        action="store_true",
        help="probe actions: write with a force-cancel of a completed run; exit 1 on 401/403",
    )
    args = ap.parse_args(argv)
<<<<<<< HEAD
=======
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="reports/gha_queue_audit.json")
    args = ap.parse_args()
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN") or os.getenv("GIT_PAT_CLASSIC")
    if not token:
        print("Missing GITHUB_TOKEN/GH_TOKEN/GIT_PAT_CLASSIC")
        return 1

    repo = os.getenv("GHA_AUDIT_REPO", "eltonaguiar/findtorontoevents_antigravity.ca")
    branch = os.getenv("GHA_AUDIT_BRANCH", "main")
    pages = int(os.getenv("GHA_AUDIT_PAGES", "4"))
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    long_minutes = float(os.getenv("GHA_AUDIT_LONG_MINUTES", "90"))
    p90_minutes = float(os.getenv("GHA_AUDIT_P90_MINUTES", "60"))
    # `queued_stuck` and the reaper's `stale>Nm` are the same question about the
    # same queue, so they use the same threshold. Two knobs meant the report
    # could print 0 while the reaper printed 2 for the identical queue.
    queue_minutes = args.max_queued_min

    now = datetime.now(timezone.utc)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    if args.verify_write_permission:
        check = verify_write_permission(repo, token)
        report = {
            "generated_at": now.isoformat(),
            "repo": repo,
            "permission_check": check,
        }
        out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        if check.get("ok"):
            print(
                "OK actions: write — force-cancel probe returned "
                f"{check.get('http_status')} on completed run {check.get('probe_run_id')} "
                f"({check.get('interpretation')})"
            )
            return 0
        print(f"::error::actions: write check failed: {check}")
        return 1

    runs = load_runs(repo, token, pages=pages, per_page=100)

    # Queue membership is a *status* question, not a recency question (see the
    # load_queued_runs docstring). The recency scan still feeds long_running /
    # duration_stats / failed_no_success, but a queued run 11 h old is outside
    # any fixed page window, so queued_stuck must come from the status listing.
    # Union both views: a run visible in either is one run, counted once.
    queue_meta: Dict[str, Any] = {"status_loader_ok": True}
    try:
        queue_runs = load_queued_runs(repo, token, meta=queue_meta)
    except Exception as exc:  # API/network failure: never claim a clean queue
        queue_runs = []
        queue_meta["status_loader_ok"] = False
        queue_meta["status_loader_error"] = f"{type(exc).__name__}: {exc}"
        print(
            "::error::queue audit: status-scoped queue listing failed "
            f"({queue_meta['status_loader_error']}); queued_stuck falls back to the "
            "recency scan and its count is INCOMPLETE"
        )
    status_loader_ok = bool(queue_meta.get("status_loader_ok", True))

    scope_runs = _merge_runs(runs, queue_runs)
    if scope_runs:
        result = audit(scope_runs, now, queue_minutes, long_minutes, p90_minutes)
    else:
        print("::warning::queue audit: no runs returned (rate limit?) — audit section empty, reaper still runs")
        result = _empty_audit()

    # Compute the stuck set once, with the reaper's exact selection rules, and
    # publish it as `queued_stuck`. The reaper below reuses this same list, so
    # the report and the [REAP] line cannot describe different queues.
    exclude_ids = [args.self_run_id] if args.self_run_id else []
    stuck_candidates = select_stale_queued(
        scope_runs,
        now,
        queue_minutes,
        exclude_workflow_paths=args.exclude_workflow,
        exclude_run_ids=exclude_ids,
        only_workflow_paths=args.only_workflow,
        repo_root=None if args.no_timeout_floor else REPO_ROOT,
        timeout_margin_min=args.queue_timeout_margin_min,
    )
    result["queued_stuck"] = [
        {**cand, "status": cand["status_before"], "age_minutes": cand["queued_age_minutes"]}
        for cand in stuck_candidates
    ]

    reaper: Dict[str, Any] = {
        "enabled": bool(args.cancel_stale_queued),
        "dry_run": bool(args.dry_run),
        "max_queued_minutes": args.max_queued_min,
        "timeout_margin_minutes": args.queue_timeout_margin_min,
        "max_cancels": args.max_cancels,
        "statuses": list(QUEUE_STATUSES),
        "self_run_id": args.self_run_id or None,
        "excluded_workflows": list(args.exclude_workflow),
        "only_workflows": list(args.only_workflow),
        "status_loader_ok": status_loader_ok,
        "queued_scanned": 0,
        "stale_found": 0,
        "cancelled_count": 0,
        "orphaned_count": 0,
        "failed_count": 0,
        "skipped_started_since_scan": 0,
        "skipped_max_cancels": 0,
    }
    reaper["queued_scanned"] = len(queue_runs)
    reaper["stale_found"] = len(stuck_candidates)
    cancelled: List[Dict[str, Any]] = []
    would_cancel: List[Dict[str, Any]] = []
    orphaned: List[Dict[str, Any]] = []
    cancel_failures: List[Dict[str, Any]] = []
    reap_skipped: List[Dict[str, Any]] = []

    if args.cancel_stale_queued:
        reaper["api_reported_total"] = queue_meta.get("api_reported_total")
        reaper["queue_listing_truncated"] = queue_meta.get("listing_truncated")
        if queue_meta.get("listing_truncated"):
            print(
                "::warning::queue reaper: GitHub reported "
                f"{queue_meta.get('api_reported_total')} queued/waiting/pending runs but only "
                f"{len(queue_runs)} were listable; an old entry may be hidden by the queue burst"
            )
        if not status_loader_ok:
            print(
                "::error::queue reaper: status-scoped listing failed — stale set is "
                "INCOMPLETE; this run must not be read as a clean queue"
            )
        outcome = reap_stale_queued(
            stuck_candidates,
            repo,
            token,
            now,
            dry_run=args.dry_run,
            max_cancels=args.max_cancels,
            recent_runs=runs,
        )
        cancelled = outcome["cancelled"]
        would_cancel = outcome["would_cancel"]
        orphaned = outcome["orphaned"]
        cancel_failures = outcome["failed"]
        reap_skipped = outcome["skipped"]
        reaper["cancelled_count"] = len(cancelled)
        reaper["orphaned_count"] = len(orphaned)
        reaper["failed_count"] = len(cancel_failures)
        reaper["skipped_started_since_scan"] = sum(
            1 for s in reap_skipped if s.get("skip_reason") == "started_since_scan"
        )
        reaper["skipped_max_cancels"] = sum(
            1 for s in reap_skipped if s.get("skip_reason") == "max_cancels"
        )
        for o in orphaned:
            print(
                f"::warning::reaper: run {o.get('run_id')} ({o.get('workflow')}) reports queued but never "
                f"entered the scheduler queue (jobs={o.get('jobs')}); cancel/force-cancel 409, "
                f"non_blocking={o.get('non_blocking')} (newer run {o.get('newer_run_completed_after')})"
            )
        for f in cancel_failures:
            print(f"::error::reaper: force-cancel of run {f.get('run_id')} failed: {f.get('error')}")

    stuck_summary = summarize_queued_stuck(
        result["queued_stuck"],
        cancelled=cancelled,
        orphaned=orphaned,
        failed=cancel_failures,
        reaper_enabled=bool(args.cancel_stale_queued),
        dry_run=bool(args.dry_run),
        incomplete=not status_loader_ok,
    )
<<<<<<< HEAD
=======
    queue_minutes = float(os.getenv("GHA_AUDIT_QUEUE_MINUTES", "30"))
    long_minutes = float(os.getenv("GHA_AUDIT_LONG_MINUTES", "90"))
    p90_minutes = float(os.getenv("GHA_AUDIT_P90_MINUTES", "60"))

    runs = load_runs(repo, token, pages=pages, per_page=100)
    if not runs:
        print("::warning::queue audit: no runs returned (rate limit?) — skipping")
        return 0

    now = datetime.now(timezone.utc)
    result = audit(runs, now, queue_minutes, long_minutes, p90_minutes)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

    report = {
        "generated_at": now.isoformat(),
        "repo": repo,
        "branch": branch,
        "runs_scanned": len(runs),
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        "queue_scan": {
            "source": "status-scoped listing (queued|waiting|pending) unioned with the recency scan",
            "statuses": list(QUEUE_STATUSES),
            "status_loader_ok": status_loader_ok,
            "status_loader_error": queue_meta.get("status_loader_error"),
            "api_reported_total": queue_meta.get("api_reported_total"),
            "runs_listed_by_status": len(queue_runs),
            "listing_truncated": queue_meta.get("listing_truncated"),
            "recency_runs_scanned": len(runs),
            "merged_runs_scanned": len(scope_runs),
        },
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
        "thresholds": {
            "queue_minutes": queue_minutes,
            "long_minutes": long_minutes,
            "p90_minutes": p90_minutes,
        },
        **result,
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        "queued_stuck_summary": stuck_summary,
        "reaper": reaper,
        # Every cancellation, with the data needed to audit the reaper itself:
        # run id, workflow, queued age, and the API answer.
        "cancelled": cancelled,
        "would_cancel": would_cancel,
        "orphaned": orphaned,
        "cancel_failures": cancel_failures,
        "reap_skipped": reap_skipped,
    }
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"Scanned {len(scope_runs)} runs ({len(runs)} by recency + {len(queue_runs)} by status)")
<<<<<<< HEAD
=======
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"Scanned {len(runs)} runs")
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    print(f"Queued stuck >{queue_minutes:.0f}m: {len(result['queued_stuck'])}")
    for e in result["queued_stuck"][:10]:
        print(f"  - {e['workflow_name']} #{e['run_number']} {e['age_minutes']}m ({e['branch']})")
    print(f"Long-running >{long_minutes:.0f}m: {len(result['long_running'])}")
    for e in result["long_running"][:10]:
        print(f"  - {e['workflow_name']} #{e['run_number']} {e['duration_minutes']}m ({e['branch']})")
    print(f"Workflows with p90 >{p90_minutes:.0f}m: {len(result['duration_stats'])}")
    for e in result["duration_stats"][:10]:
        print(f"  - {e['workflow_name']}: p50={e['p50_minutes']}m p90={e['p90_minutes']}m n={e['n']}")
    print(f"Latest-failed-no-subsequent-success: {len(result['failed_no_success'])}")
    for e in result["failed_no_success"][:15]:
        print(f"  - {e['workflow_name']} #{e['run_number']} {e['conclusion']} {e['created_at']}")

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    if args.cancel_stale_queued:
        mode = "DRY-RUN" if args.dry_run else "REAP"
        print(
            f"[{mode}] queued={reaper['queued_scanned']} stale>{args.max_queued_min:.0f}m="
            f"{reaper['stale_found']} cancelled={reaper['cancelled_count']} "
            f"orphaned={reaper['orphaned_count']} failed={reaper['failed_count']} "
            f"started_since_scan={reaper['skipped_started_since_scan']}"
        )
        for e in (would_cancel or cancelled)[:20]:
            print(
                f"  - run {e['run_id']} {e['workflow']} queued {e['queued_age_minutes']}m "
                f"({e['status_before']}, created {e['created_at']})"
            )
        if stuck_summary["split_known"]:
            print(
                "Queued stuck split: "
                f"{stuck_summary['total']} total = {stuck_summary['orphaned']} orphaned "
                f"(zero-job phantoms, non-cancellable) + {stuck_summary['cancellable']} cancellable "
                f"[cancelled={stuck_summary['cancelled']} failed={stuck_summary['failed']} "
                f"unresolved={stuck_summary['unresolved']}]"
            )
        else:
            print(
                "Queued stuck split: unknown until a live reap — the orphan split is only "
                "proven by the force-cancel 409"
            )

    # A failed status listing means `queued_stuck` came from the recency scan
    # only. Exit non-zero so the workflow shows it, while still writing the
    # report (with queue_scan.status_loader_ok=false) for the commit step.
    return 0 if status_loader_ok else 1
<<<<<<< HEAD
=======
    return 0
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main


if __name__ == "__main__":
    sys.exit(main())
