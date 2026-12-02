#!/usr/bin/env python3
"""Per-workflow GitHub Actions triage report.

Answers, for every workflow that ran in a window: how often it fails, how long it
takes, how many minutes it burns, and which step failed last. Built so a triage
claim can be checked against live data in one command instead of a spreadsheet.

Uses the `gh` CLI (authenticated already) rather than reading GITHUB_TOKEN from the
environment: tools/gha_health_audit.py reads the env token and dies 401 on hosts
where `gh` is authenticated but the exported token is stale.

Usage:
    python3 tools/gha_triage.py                       # this repo, last 200 runs
    python3 tools/gha_triage.py --limit 1000 --drill 25
    python3 tools/gha_triage.py --repo owner/name --since-days 7
    python3 tools/gha_triage.py --out reports/gha_triage.json --min-runs 3

Exit codes:
    0 — report produced
    1 — gh CLI failed (not authenticated, repo not found)
    2 — --fail-if-broken given and a workflow is currently broken
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any


def _gh(args: list[str], timeout: int = 120) -> Any:
    """Run gh with --json-safe arguments and return parsed JSON."""
    out = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=timeout)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or out.stdout or "gh failed").strip()[:400])
    return json.loads(out.stdout or "null")


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def collect(repo: str | None, limit: int, since_days: float | None) -> list[dict[str, Any]]:
    args = ["run", "list", "--limit", str(limit),
            "--json", "databaseId,workflowName,conclusion,status,createdAt,updatedAt,headBranch"]
    if repo:
        args += ["--repo", repo]
    runs = _gh(args) or []

    cutoff = None
    if since_days:
        cutoff = datetime.now(timezone.utc) - timedelta(days=since_days)

    by_wf: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in runs:
        created = _parse(r.get("createdAt"))
        if cutoff and created and created < cutoff:
            continue
        by_wf[r.get("workflowName") or "(unnamed)"].append(r)
    return [{"workflow": k, "runs": v} for k, v in by_wf.items()]


def summarise(entry: dict[str, Any]) -> dict[str, Any]:
    runs = entry["runs"]
    done = [r for r in runs if r.get("conclusion")]
    failed = [r for r in done if r["conclusion"] == "failure"]
    durations = []
    for r in done:
        a, b = _parse(r.get("createdAt")), _parse(r.get("updatedAt"))
        if a and b:
            durations.append((b - a).total_seconds() / 60.0)
    avg_min = round(sum(durations) / len(durations), 1) if durations else None
    last = runs[0] if runs else {}
    return {
        "workflow": entry["workflow"],
        "runs": len(runs),
        "completed": len(done),
        "failures": len(failed),
        "failure_rate": round(len(failed) / len(done), 3) if done else None,
        "avg_min": avg_min,
        "minutes_burned_on_failures": round(avg_min * len(failed), 1) if avg_min else None,
        "last_conclusion": last.get("conclusion") or last.get("status"),
        "last_run_id": last.get("databaseId"),
        "last_at": last.get("createdAt"),
    }


def failing_steps(repo: str | None, run_id: int | None) -> list[str]:
    """Step names that failed in a run, without downloading logs."""
    if not run_id:
        return []
    args = ["run", "view", str(run_id), "--json", "jobs"]
    if repo:
        args += ["--repo", repo]
    try:
        data = _gh(args)
    except (RuntimeError, subprocess.TimeoutExpired):
        return []
    steps = []
    for job in (data or {}).get("jobs") or []:
        for step in job.get("steps") or []:
            if step.get("conclusion") == "failure":
                steps.append(f"{job.get('name')} :: {step.get('name')}")
    return steps


def render(rows: list[dict[str, Any]], sort: str) -> str:
    key = (lambda r: (r["minutes_burned_on_failures"] or 0)) if sort == "minutes" \
        else (lambda r: (r["failures"], r["minutes_burned_on_failures"] or 0))
    rows = sorted(rows, key=key, reverse=True)
    head = ("| Workflow | Runs | Fails | Rate | Avg min | Fail min | Last | Last failing step |\n"
            "|---|---:|---:|---:|---:|---:|---|---|\n")
    body = ""
    for r in rows:
        rate = "-" if r["failure_rate"] is None else f"{r['failure_rate'] * 100:.0f}%"
        step = (r.get("last_failing_steps") or ["-"])[0]
        body += (f"| {r['workflow']} | {r['runs']} | {r['failures']} | {rate} | "
                 f"{r['avg_min'] if r['avg_min'] is not None else '-'} | "
                 f"{r['minutes_burned_on_failures'] if r['minutes_burned_on_failures'] is not None else '-'} | "
                 f"{r['last_conclusion'] or '-'} | {step} |\n")
    return head + body


def main() -> int:
    ap = argparse.ArgumentParser(description="Per-workflow GHA triage report")
    ap.add_argument("--repo", default=None, help="owner/name (default: current repo)")
    ap.add_argument("--limit", type=int, default=200, help="runs to scan (max 1000)")
    ap.add_argument("--since-days", type=float, default=None, help="ignore runs older than this")
    ap.add_argument("--min-runs", type=int, default=1, help="hide workflows below this run count")
    ap.add_argument("--drill", type=int, default=10, help="how many failing workflows to drill into for step names")
    ap.add_argument("--sort", choices=["fails", "minutes"], default="minutes")
    ap.add_argument("--out", default=None, help="write JSON here")
    ap.add_argument("--fail-if-broken", action="store_true",
                    help="exit 2 if any workflow's latest completed run failed")
    args = ap.parse_args()

    try:
        entries = collect(args.repo, min(args.limit, 1000), args.since_days)
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"[ERR] gh run list failed: {exc}", file=sys.stderr)
        return 1

    rows = [summarise(e) for e in entries]
    rows = [r for r in rows if r["runs"] >= args.min_runs]

    drillable = sorted([r for r in rows if r["failures"] and r["last_conclusion"] == "failure"],
                       key=lambda r: r["failures"], reverse=True)[:max(args.drill, 0)]
    for r in drillable:
        r["last_failing_steps"] = failing_steps(args.repo, r["last_run_id"])

    for r in rows:
        if "last_failing_steps" not in r:
            r["last_failing_steps"] = []

    print(f"# GHA triage — {len(rows)} workflows from {sum(r['runs'] for r in rows)} runs"
          f"{' (repo ' + args.repo + ')' if args.repo else ''}\n")
    print(render(rows, args.sort))
    broken = [r for r in rows if r["last_conclusion"] == "failure"]
    print(f"\nBroken now: {len(broken)}"
          + (": " + ", ".join(r["workflow"] for r in broken[:10]) if broken else ""))

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump({"generated_at": datetime.now(timezone.utc).isoformat(),
                       "repo": args.repo, "limit": args.limit,
                       "workflows": rows}, fh, indent=2)
        print(f"JSON written to {args.out}")

    if args.fail_if_broken and broken:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
