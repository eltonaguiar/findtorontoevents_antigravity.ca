#!/usr/bin/env python3
"""Per-workflow census: does EVERY workflow have a current conclusion?

The failure digest sweeps the last N runs (`gh run list --limit 1000` ≈ 10h at this
repo's ~2,400 runs/day). That answers "which of the recent runs are red", not
"which workflows are currently red": a weekly cron that broke three weeks ago is
invisible at any window short enough to fit an API budget.

This asks the question directly — one `runs?per_page=1` per workflow:

    GET /repos/{owner}/{repo}/actions/workflows?per_page=100        (5 calls)
    GET /repos/{owner}/{repo}/actions/workflows/{id}/runs?per_page=1 (1 per workflow)

~420 calls for 415 workflows, i.e. ~42% of the 1,000/hr `github.token` budget.
That is why this belongs on a 6-hourly cadence and not inside the digest.

GraphQL cannot do this: `Repository.workflows` does not exist in the schema
(verified — `undefinedField workflows`), so there is no nested `runs(first:1)`
shortcut. The call count is the price of asking per workflow.

    python3 tools/gha_workflow_census.py --out reports/gha_workflow_census.json
    python3 tools/gha_workflow_census.py --print-summary --stale-days 7 --workers 8

Auth: GH_TOKEN (or GITHUB_TOKEN) with `actions: read` / `contents: read`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

API_ROOT = "https://api.github.com"
NEVER_RUN = "never_run"
# Below this many calls left, the census would starve every other job on the
# account token, so it refuses to start rather than half-finishing.
MIN_QUOTA = 500
# Scheduled and push workflows are judged on the branch that deploys them. A
# run on a feature branch says nothing about whether the workflow is red.
DEFAULT_BRANCH = os.environ.get("AUDIT_BRANCH") or "main"


def parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class Gh:
    """Minimal REST client that records call count and remaining quota."""

    def __init__(self, token: str, timeout: int = 30):
        self.token = token
        self.timeout = timeout
        self.calls = 0
        self.remaining: int | None = None

    def get(self, path: str) -> tuple[dict[str, Any], dict[str, str]]:
        url = path if path.startswith("http") else f"{API_ROOT}{path}"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "gha-workflow-census",
            },
        )
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    self.calls += 1
                    rem = resp.headers.get("X-RateLimit-Remaining")
                    if rem is not None:
                        self.remaining = int(rem)
                    return json.load(resp), dict(resp.headers)
            except urllib.error.HTTPError as exc:
                self.calls += 1
                if exc.code in (403, 429) and attempt < 3:
                    reset = exc.headers.get("X-RateLimit-Reset")
                    wait = 5 * (attempt + 1)
                    if reset and exc.headers.get("X-RateLimit-Remaining") == "0":
                        wait = max(1, min(60, int(reset) - int(time.time()) + 1))
                    print(f"  rate limited ({exc.code}); sleeping {wait}s", file=sys.stderr)
                    time.sleep(wait)
                    continue
                detail = exc.read().decode("utf-8", "replace")[:400]
                raise SystemExit(f"GET {path} -> HTTP {exc.code}: {detail}") from exc
            except urllib.error.URLError as exc:
                if attempt < 3:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise SystemExit(f"GET {path} -> {exc.reason}") from exc
        raise SystemExit(f"GET {path} -> exhausted retries")


def list_workflows(gh: Gh, repo: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    page = 1
    while True:
        data, _ = gh.get(f"/repos/{repo}/actions/workflows?per_page=100&page={page}")
        batch = data.get("workflows") or []
        out.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return out


def latest_run(
    gh: Gh, repo: str, workflow_id: int, branch: str | None = None
) -> dict[str, Any] | None:
    """Latest run of one workflow, scoped to `branch` when given.

    The branch scope is not cosmetic. Without it this endpoint returns the
    newest run on ANY branch, so a push run on an open pull-request branch -
    including one whose workflow file is invalid there - becomes the
    "latest run" of a scheduled workflow and is reported as an ACTIVE red.
    On 2026-12-08 that turned four green scheduled workflows
    (automated-reporting, smart-money-tracker, worldclass-intelligence,
    worldclass-pipeline) into failures in the census, because the newest runs
    were failed push runs on fix/gha-scheduled-failures-20261208 while every
    scheduled run on main succeeded.
    """
    qs = "per_page=1&exclude_pull_requests=false"
    if branch:
        qs += f"&branch={urllib.parse.quote(branch, safe='')}"
    data, _ = gh.get(f"/repos/{repo}/actions/workflows/{workflow_id}/runs?{qs}")
    runs = data.get("workflow_runs") or []
    return runs[0] if runs else None


def classify(workflow: dict[str, Any], run: dict[str, Any] | None, now: datetime, stale_days: float) -> dict[str, Any]:
    state = (workflow.get("state") or "").upper()
    disabled = state.startswith("DISABLED")

    if run is None:
        return {
            "name": workflow.get("name"),
            "path": workflow.get("path"),
            "workflow_id": workflow.get("id"),
            "state": state or "UNKNOWN",
            "disabled": disabled,
            "conclusion": NEVER_RUN,
            "age_days": None,
            "stale": True,  # never having run cannot be "current"
            "run_id": None,
            "event": None,
            "head_branch": None,
            "created_at": None,
        }

    created = parse_ts(run.get("created_at")) or parse_ts(run.get("run_started_at"))
    age_days = round((now - created).total_seconds() / 86400, 2) if created else None
    conclusion = (run.get("conclusion") or run.get("status") or "unknown").lower()
    return {
        "name": workflow.get("name"),
        "path": workflow.get("path"),
        "workflow_id": workflow.get("id"),
        "state": state or "UNKNOWN",
        "disabled": disabled,
        "conclusion": conclusion,
        "age_days": age_days,
        "stale": age_days is not None and age_days > stale_days,
        "run_id": run.get("id"),
        "event": run.get("event"),
        "head_branch": run.get("head_branch"),
        "created_at": run.get("created_at"),
    }


def summarize(records: Iterable[dict[str, Any]], stale_days: float) -> dict[str, Any]:
    recs = list(records)
    by_conclusion: dict[str, int] = {}
    for r in recs:
        by_conclusion[r["conclusion"]] = by_conclusion.get(r["conclusion"], 0) + 1
    live = [r for r in recs if not r["disabled"]]
    return {
        "total": len(recs),
        "disabled": sum(1 for r in recs if r["disabled"]),
        "active": len(live),
        "by_conclusion": dict(sorted(by_conclusion.items())),
        "never_run": sum(1 for r in recs if r["conclusion"] == NEVER_RUN),
        "stale_days": stale_days,
        "stale_active": sorted(
            (r for r in live if r["stale"]), key=lambda r: (r["age_days"] is None, -(r["age_days"] or 0))
        ),
        "red_active": sorted(
            (r for r in live if r["conclusion"] == "failure"), key=lambda r: r["age_days"] or 0
        ),
    }


def fetch_census(
    repo: str,
    token: str,
    workers: int = 8,
    min_quota: int = MIN_QUOTA,
    branch: str | None = DEFAULT_BRANCH,
) -> dict[str, Any]:
    gh = Gh(token)
    me, _ = gh.get("/rate_limit")
    remaining = ((me.get("resources") or {}).get("core") or {}).get("remaining")
    if remaining is not None and remaining < min_quota:
        raise SystemExit(
            f"refusing to run: only {remaining} core calls left (needs ~{min_quota} to be polite). "
            "Wait for the hourly reset or raise --min-quota deliberately."
        )

    workflows = list_workflows(gh, repo)
    runs: dict[int, dict[str, Any] | None] = {}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {
            pool.submit(latest_run, gh, repo, w["id"], branch): w["id"] for w in workflows
        }
        for fut in as_completed(futures):
            runs[futures[fut]] = fut.result()

    return {
        "repo": repo,
        "workflows": workflows,
        "runs": runs,
        "calls": gh.calls,
        "scope_branch": branch,
        "quota_start": remaining,
        "quota_end": gh.remaining,
    }


def build_report(raw: dict[str, Any], now: datetime, stale_days: float) -> dict[str, Any]:
    records = [
        classify(w, raw["runs"].get(w["id"]), now, stale_days) for w in raw["workflows"]
    ]
    summary = summarize(records, stale_days)
    return {
        "generated_at": now.isoformat().replace("+00:00", "Z"),
        "repo": raw["repo"],
        # Which branch the "latest run" of every workflow was read from. A
        # report scoped to `any branch` is not a statement about main.
        "scope_branch": raw.get("scope_branch"),
        "api_calls": raw.get("calls"),
        "core_quota_start": raw.get("quota_start"),
        "core_quota_end": raw.get("quota_end"),
        "record_count": len(records),
        "summary": {k: v for k, v in summary.items() if k not in ("stale_active", "red_active")},
        "red_active": summary["red_active"],
        "stale_active": summary["stale_active"],
        "workflows": sorted(records, key=lambda r: (r["name"] or "").lower()),
    }


def print_summary(report: dict[str, Any]) -> None:
    s = report["summary"]
    print(f"repo: {report['repo']}")
    print(f"scope: latest run on branch {report.get('scope_branch') or 'ANY'}")
    print(
        f"workflows: {s['total']} (active {s['active']}, disabled {s['disabled']})"
        f" | api calls: {report['api_calls']} | quota {report['core_quota_start']} -> {report['core_quota_end']}"
    )
    print("conclusions: " + ", ".join(f"{k}={v}" for k, v in s["by_conclusion"].items()))
    print(f"never run: {s['never_run']} | stale (>{s['stale_days']}d, active): {len(report['stale_active'])}")
    if report["red_active"]:
        print("\nACTIVE workflows whose latest run FAILED:")
        for r in report["red_active"]:
            print(f"  {r['name']}  ({r['age_days']}d, {r['event']} on {r['head_branch']}, run {r['run_id']})")
    if report["stale_active"]:
        print(f"\nACTIVE workflows with no run in >{s['stale_days']}d:")
        for r in report["stale_active"][:20]:
            age = "never" if r["age_days"] is None else f"{r['age_days']}d"
            print(f"  {r['name']}  ({age}, state={r['state']})")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Per-workflow latest-run census (REST).")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--out", type=Path, default=None, help="write JSON report here")
    ap.add_argument("--stale-days", type=float, default=14.0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument(
        "--branch",
        default=DEFAULT_BRANCH,
        help="branch whose latest run defines the workflow's state (default: main; '' = any branch)",
    )
    ap.add_argument("--min-quota", type=int, default=MIN_QUOTA)
    ap.add_argument("--print-summary", action="store_true")
    ap.add_argument("--token-env", default="GH_TOKEN")
    args = ap.parse_args(argv)

    token = os.environ.get(args.token_env) or os.environ.get("GITHUB_TOKEN")
    if not token:
        print(f"error: set {args.token_env} (or GITHUB_TOKEN) to a token with actions read", file=sys.stderr)
        return 2
    if not args.repo:
        print("error: --repo owner/name (or GITHUB_REPOSITORY)", file=sys.stderr)
        return 2

    now = datetime.now(timezone.utc)
    raw = fetch_census(
        args.repo,
        token,
        workers=args.workers,
        min_quota=args.min_quota,
        branch=args.branch or None,
    )
    report = build_report(raw, now, args.stale_days)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n")
        print(f"wrote {args.out} ({report['record_count']} workflows, {report['api_calls']} calls)")
    if args.print_summary or not args.out:
        print_summary(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
