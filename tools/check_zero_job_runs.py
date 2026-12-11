#!/usr/bin/env python3
"""Find live runs that GitHub created but never executed (zero jobs).

A run with no jobs has no logs, so every log-based review method is blind to it.
Three instances have already been confirmed on main (money-ready-registry-gate,
sign-coherence-gate x2) - each caused by a workflow file that could not be parsed
(nested conflict markers, a duplicated YAML key). The stored-snapshot check in
check_workflow_runnability.py only sees runs the corpus already collected, which
is why these were live before they were caught. This one asks the API.

Usage:
  python tools/check_zero_job_runs.py --repo OWNER/REPO [--pages 2] [--max-job-lookups 40] [--json OUT]
  python tools/check_zero_job_runs.py --self-test

Exit: 0 clean, 1 zero-job runs found, 2 could not evaluate.
Stdlib only; uses the `gh` CLI for auth so no token handling here.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

# On Windows a bare "gh" on PATH can resolve to a blocked stub ([WinError 5]); honour an
# explicit binary when one is configured.
GH = os.environ.get("GH_BIN") or shutil.which("gh") or "gh"


def gh_api(path):
    r = subprocess.run([GH, "api", path], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api {path} failed: {(r.stderr or '').strip()[:200]}")
    return json.loads(r.stdout)


def evaluate(runs, jobs_fn, max_lookups=40):
    """Return the list of failing runs that executed zero jobs.

    `jobs_fn(run_id) -> int job count` is injected so the detector can be tested
    without the network.
    """
    findings, looked = [], 0
    for run in runs:
        if run.get("conclusion") != "failure":
            continue
        if looked >= max_lookups:
            break
        looked += 1
        n = jobs_fn(run["id"])
        if n == 0:
            findings.append({
                "run_id": run["id"],
                "workflow": run.get("name") or run.get("path"),
                "path": run.get("path"),
                "created_at": run.get("created_at"),
                "event": run.get("event"),
                "head_sha": (run.get("head_sha") or "")[:10],
                "html_url": run.get("html_url"),
            })
    return findings, looked


def self_test():
    """A zero-job failure must be flagged; an ordinary failure must not."""
    runs = [
        {"id": 1, "conclusion": "failure", "name": "real-red", "path": "a.yml"},
        {"id": 2, "conclusion": "failure", "name": "zero-job", "path": "b.yml"},
        {"id": 3, "conclusion": "success", "name": "green", "path": "c.yml"},
    ]
    jobs = {1: 3, 2: 0, 3: 0}
    found, looked = evaluate(runs, lambda rid: jobs[rid])
    ids = [f["run_id"] for f in found]
    problems = []
    if ids != [2]:
        problems.append(f"expected only run 2 flagged, got {ids}")
    if looked != 2:
        problems.append(f"expected to look up only the 2 failures, got {looked}")
    # a cap must stop lookups, not silently pass
    found2, looked2 = evaluate(runs, lambda rid: jobs[rid], max_lookups=1)
    if looked2 != 1:
        problems.append(f"cap ignored: looked up {looked2}")
    if problems:
        for p in problems:
            print(f"::error::self-test: {p}")
        return 1
    print(f"self-test OK: zero-job failure flagged, ordinary failure not, cap honoured")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo")
    ap.add_argument("--pages", type=int, default=2)
    ap.add_argument("--max-job-lookups", type=int, default=40)
    ap.add_argument("--json")
    ap.add_argument("--all-branches", action="store_true",
                    help="judge every branch's runs. Default: only the repo's default branch - a push to a "
                         "feature branch already reports its own zero-job failure on that branch, and letting "
                         "those redden this gate made it fire on other agents' stale branches instead of on main.")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.repo:
        print("::error::--repo is required (or --self-test)")
        return 2
    try:
        runs = []
        for page in range(1, a.pages + 1):
            data = gh_api(f"repos/{a.repo}/actions/runs?per_page=100&page={page}")
            runs.extend(data.get("workflow_runs", []))
        if not a.all_branches:
            default_branch = gh_api(f"repos/{a.repo}").get("default_branch", "main")
            before = len(runs)
            runs = [r for r in runs if r.get("head_branch") == default_branch]
            print(f"scope: {default_branch} only ({len(runs)} of {before} runs)")

        def jobs_fn(run_id):
            return gh_api(f"repos/{a.repo}/actions/runs/{run_id}/jobs").get("total_count", 0)
        findings, looked = evaluate(runs, jobs_fn, a.max_job_lookups)
    except Exception as e:
        print(f"::error::could not evaluate: {e}")
        return 2
    print(f"scanned {len(runs)} runs; looked up jobs for {looked} failures; zero-job runs: {len(findings)}")
    for f in findings:
        print(f"  ZERO-JOB {f['workflow']} ({f['path']}) run {f['run_id']} {f['created_at']} event={f['event']} sha={f['head_sha']}")
        print(f"::error title=zero-job run::{f['path']} run {f['run_id']} executed no jobs - the file could not be parsed. "
              f"Parse it with PyYAML and look for nested conflict markers or a duplicated key.")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"scanned": len(runs), "looked_up": looked, "findings": findings}, fh, indent=1)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
