#!/usr/bin/env python3
"""Latest-run census for every GitHub Actions workflow in the repo.

Samples of run lists are misleading: `gh run list --limit N` returns the N most
recent runs across all workflows, so a workflow that last ran three weeks ago
never appears and its broken state stays invisible. This asks for one
most-recent run *per workflow id*, so every registered workflow is covered
exactly once and the totals add up to the workflow count.

Read-only. Requires an authenticated `gh` CLI.

    python3 tools/gha_census_latest_run.py --out /tmp/wf_census.tsv
    python3 reports/render_gha_census.py --tsv /tmp/wf_census.tsv \
        --out reports/GHA_CENSUS.md
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEFAULT_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
COLUMNS = ["id", "state", "path", "conclusion", "status", "created",
           "event", "branch", "num", "url", "detail"]


def gh_json(args: list[str]):
    """Run `gh api ...` and parse JSON. Returns (data, error_string)."""
    proc = subprocess.run(["gh", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        return None, (proc.stderr.strip() or "gh exited {}".format(
            proc.returncode))[:200]
    try:
        return json.loads(proc.stdout), None
    except json.JSONDecodeError as exc:
        return None, str(exc)


def list_workflows(repo: str, per_page: int = 100) -> list[dict]:
    """Enumerate every registered workflow, walking pages explicitly.

    Deliberately not `gh api --paginate`: it prints one JSON document per page
    back to back, which json.loads() rejects on page 2 with
    "Extra data: line 1 column 61052", and `--slurp` is not present in every gh
    build. Requesting page numbers by hand is one JSON document per response,
    so it parses everywhere and the loop condition is visible.
    """
    workflows: list[dict] = []
    page = 1
    while True:
        data, err = gh_json([
            "api",
            "repos/{}/actions/workflows?per_page={}&page={}".format(
                repo, per_page, page),
        ])
        if data is None:
            raise SystemExit("could not list workflows: {}".format(err))

        batch = data.get("workflows") or []
        for wf in batch:
            workflows.append({
                "id": str(wf["id"]),
                "state": wf.get("state") or "",
                "path": wf.get("path") or "",
            })
        total = int(data.get("total_count") or 0)
        if len(batch) < per_page or (total and len(workflows) >= total):
            break
        page += 1

    return workflows


def latest_run(repo: str, wf: dict) -> dict:
    data, err = gh_json([
        "api", "repos/{}/actions/workflows/{}/runs?per_page=1".format(
            repo, wf["id"]),
    ])
    if data is None:
        return {**wf, "conclusion": "API_ERROR", "detail": err or "",
                "status": "", "created": "", "event": "", "branch": "",
                "num": "", "url": ""}

    runs = data.get("workflow_runs") or []
    if not runs:
        return {**wf, "conclusion": "NEVER_RUN", "detail": "", "status": "",
                "created": "", "event": "", "branch": "", "num": "", "url": ""}

    run = runs[0]
    # A queued or running job has conclusion=null; fall back to status so the
    # census never reports an in-flight workflow as a blank conclusion.
    return {
        **wf,
        "conclusion": run.get("conclusion") or run.get("status") or "unknown",
        "detail": "",
        "status": run.get("status") or "",
        "created": (run.get("created_at") or "")[:19],
        "event": run.get("event") or "",
        "branch": run.get("head_branch") or "",
        "num": run.get("run_number") or "",
        "url": run.get("html_url") or "",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--out", default="/tmp/wf_census.tsv")
    ap.add_argument("--workers", type=int, default=8,
                    help="concurrent API calls (default 8; higher risks "
                         "secondary rate limits)")
    args = ap.parse_args()

    workflows = list_workflows(args.repo)
    print("workflows: {}".format(len(workflows)), file=sys.stderr)

    rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(latest_run, args.repo, wf) for wf in workflows]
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

    print("\n=== LATEST-RUN CONCLUSION COUNTS ===")
    for conclusion, count in Counter(r["conclusion"] for r in rows).most_common():
        print("{:5d}  {}".format(count, conclusion))
    print("{:5d}  TOTAL".format(len(rows)))
    print("\nwrote {}".format(out), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
