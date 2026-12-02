#!/usr/bin/env python3
"""Run-history census: for each workflow, the last N runs, not just the last one.

`gha_census_latest_run.py` answers "is it green right now". It cannot answer
whether a green is a recovery from a red or a workflow that has not been
exercised since some config change. This fetches the last N runs per workflow
and records the latest conclusion, the most recent *earlier* failure, and
whether the workflow has fired at all recently.

Read-only. Requires an authenticated `gh` CLI.

    python3 tools/gha_census_history.py --runs 5 --out /tmp/wf_history.tsv
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
COLUMNS = [
    "id", "path", "state",
    "latest", "latest_status", "latest_created", "latest_event",
    "runs_seen", "clean_runs", "runs_failed", "prev_failure_created",
    "days_clean", "first_seen_created", "detail",
]


def gh_json(args: list[str]):
    proc = subprocess.run(["gh", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        return None, (proc.stderr.strip() or "gh rc={}".format(
            proc.returncode))[:200]
    try:
        return json.loads(proc.stdout), None
    except json.JSONDecodeError as exc:
        return None, str(exc)


def list_workflows(repo: str, per_page: int = 100) -> list[dict]:
    """Walk pages by number. See gha_census_latest_run.list_workflows for why
    `gh api --paginate` is avoided here."""
    out: list[dict] = []
    page = 1
    while True:
        data, err = gh_json(["api",
                             "repos/{}/actions/workflows?per_page={}&page={}"
                             .format(repo, per_page, page)])
        if data is None:
            raise SystemExit("could not list workflows: {}".format(err))
        batch = data.get("workflows") or []
        for wf in batch:
            out.append({"id": str(wf["id"]), "state": wf.get("state") or "",
                        "path": wf.get("path") or ""})
        total = int(data.get("total_count") or 0)
        if len(batch) < per_page or (total and len(out) >= total):
            break
        page += 1
    return out


def days_since(iso: str, now: datetime) -> str:
    if not iso:
        return ""
    try:
        ts = datetime.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S").replace(
            tzinfo=timezone.utc)
    except ValueError:
        return ""
    return str((now - ts).days)


def history(repo: str, wf: dict, n: int, now: datetime) -> dict:
    data, err = gh_json([
        "api", "repos/{}/actions/workflows/{}/runs?per_page={}".format(
            repo, wf["id"], n)])
    if data is None:
        return {**wf, "latest": "API_ERROR", "detail": err or ""}

    runs = data.get("workflow_runs") or []
    if not runs:
        return {**wf, "latest": "NEVER_RUN", "detail": "",
                "latest_status": "", "latest_created": "", "latest_event": "",
                "runs_seen": 0, "clean_runs": 0, "runs_failed": 0,
                "prev_failure_created": "", "days_clean": "",
                "first_seen_created": ""}

    head = runs[0]
    latest = head.get("conclusion") or head.get("status") or "unknown"
    # "prior failure" means an earlier run in this window that failed while the
    # newest one did not. That is exactly the set where a green hides a red.
    earlier_failures = [
        r for r in runs[1:]
        if r.get("conclusion") in ("failure", "timed_out", "startup_failure")
    ]
    prev_failure = earlier_failures[0].get("created_at", "") if \
        earlier_failures else ""
    failed = sum(1 for r in runs
                 if r.get("conclusion") in ("failure", "timed_out",
                                            "startup_failure"))
    clean = sum(1 for r in runs if r.get("conclusion") == "success")
    return {
        **wf,
        "latest": latest,
        "latest_status": head.get("status") or "",
        "latest_created": (head.get("created_at") or "")[:19],
        "latest_event": head.get("event") or "",
        "runs_seen": len(runs),
        "clean_runs": clean,
        "runs_failed": failed,
        "prev_failure_created": (prev_failure or "")[:19],
        "days_clean": days_since(head.get("created_at") or "", now),
        "first_seen_created": (runs[-1].get("created_at") or "")[:19],
        "detail": "",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--out", default="/tmp/wf_history.tsv")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    now = datetime.now(timezone.utc)
    workflows = list_workflows(args.repo)
    print("workflows: {}".format(len(workflows)), file=sys.stderr)

    rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(history, args.repo, wf, args.runs, now)
                   for wf in workflows]
        for done, fut in enumerate(futures, 1):
            rows.append(fut.result())
            if done % 50 == 0:
                print("  {}/{}".format(done, len(futures)), file=sys.stderr)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as fh:
        fh.write("\t".join(COLUMNS) + "\n")
        for row in rows:
            fh.write("\t".join(str(row.get(k, "")) for k in COLUMNS) + "\n")

    hidden_red = [r for r in rows
                  if r.get("latest") == "success"
                  and r.get("prev_failure_created")]
    print("\nlatest=success but an earlier failure inside the window: {}".format(
        len(hidden_red)))
    print("wrote {}".format(out), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
