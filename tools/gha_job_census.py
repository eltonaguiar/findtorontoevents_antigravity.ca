#!/usr/bin/env python3
"""Job-level failure-rate census: flag workflows that stay red more than half the time.

Why this is not `gha_workflow_census.py`
---------------------------------------
That tool asks a different question — "does every workflow have a current
conclusion?" — with one `runs?per_page=1` call per workflow. It reports the
latest run's verdict, so a workflow is either "red now" or not, and it says
nothing about how often a workflow fails, which jobs fail, or which step inside
them. This tool answers the rate question, which needs a run WINDOW and a jobs
call per run, and is therefore the more expensive of the two. They compose: run
this one to find chronic flappers, then `gha_workflow_census.py` to see whether
each is red at this instant.

Two findings from the 2026-12-08 census are baked into the arithmetic:

  * `cancelled` is not a failure. A push burst cancels in-flight runs; an
    11-second run with 3-6 skipped steps is the concurrency cascade, not a
    verdict. Cancelled runs are removed from the DENOMINATOR, never counted as
    successes. A workflow whose runs are all cancelled has no rate at all
    (null), and is not flagged.
  * a rate needs a floor. One failing run out of one is 100% and means nothing,
    so `--min-runs` (default 5, terminal runs after the exclusion) gates the flag.

"Stays above" is checked across reports: pass the previous report as
`--previous` and a workflow flagged in both is marked `persistent`. A single
bad afternoon is not a chronic failure.

Input modes
-----------
Offline (what the tests use, and what you want for a re-analysis):

    python3 tools/gha_job_census.py --runs-json reports/gha_runs.json \\
        --jobs-json reports/gha_jobs_ledger.json --print-summary

Live (what the scheduled workflow uses):

    python3 tools/gha_job_census.py --repo owner/name --limit 60 --out reports/gha_job_census.json

Auth: GH_TOKEN (or GITHUB_TOKEN) with `actions: read`. Cross-repo needs a token
that can read that repo's Actions — `github.token` cannot reach another repo, so the
scheduled workflow passes a GH_PAT. Pass `--repo` once per repository:

    python3 tools/gha_job_census.py --repo owner/self \
        --repo owner/antigravity_review_Nov192026 --limit 60

`--tolerate-repo-errors` keeps one unreadable repo from killing the whole census: its
HTTP error is printed as a warning and recorded in `repos_skipped`, and the remaining
repos are still measured. A skipped repo is named in the report and in the summary; it
is never silently dropped, because "no row for that workflow" reads as "healthy".
Without the flag the first unreadable repo is fatal (the pre-2026-12-08 behaviour).

Exit codes: 0 report written (flagged or not), 1 `--fail-on-flagged` and
something was flagged, 2 usage/auth/quota error (including "no repository could be
read").
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

API_ROOT = "https://api.github.com"

# A run without one of these is still going, and has no verdict to average.
TERMINAL = {
    "success",
    "failure",
    "cancelled",
    "timed_out",
    "skipped",
    "neutral",
    "action_required",
    "stale",
}

# Removed from the denominator. See the module docstring.
NOT_A_VERDICT = {"cancelled"}

# Below this many calls left the census would starve every other job on the
# account token, so it refuses to start rather than half-finishing.
MIN_QUOTA = 200

DEFAULT_THRESHOLD = 0.5
DEFAULT_MIN_RUNS = 5


# --------------------------------------------------------------------------- #
# input normalisation
# --------------------------------------------------------------------------- #
def _one_run(raw: dict[str, Any], repo: str | None) -> dict[str, Any]:
    """Normalise one run record from any of the three payload shapes we accept.

    `gha_qa.py runs --json` uses {run_id, workflow, branch}; the REST runs
    endpoint uses {id, name, head_branch}. Both must land in the same record or
    a mixed input silently splits one workflow into two rows.
    """
    conclusion = raw.get("conclusion") or raw.get("status")
    return {
        "run_id": str(raw.get("run_id") or raw.get("id") or ""),
        "repo": repo or (raw.get("repository") or {}).get("full_name"),
        "workflow": raw.get("workflow") or raw.get("name") or "(unnamed workflow)",
        "branch": raw.get("branch") or raw.get("head_branch"),
        "conclusion": str(conclusion).lower() if conclusion else None,
        "created_at": raw.get("created_at") or raw.get("run_started_at"),
    }


def normalise_runs(payload: Any) -> list[dict[str, Any]]:
    """Accept gha_qa's {repos:[{repo,runs:[...]}]}, a raw REST page, or a flat list."""
    out: list[dict[str, Any]] = []
    if isinstance(payload, list):
        return [_one_run(r, None) for r in payload if isinstance(r, dict)]
    if not isinstance(payload, dict):
        return out
    if isinstance(payload.get("repos"), list):
        for entry in payload["repos"]:
            repo = entry.get("repo")
            for r in entry.get("runs") or []:
                if isinstance(r, dict):
                    out.append(_one_run(r, repo))
        return out
    if isinstance(payload.get("workflow_runs"), list):
        return [_one_run(r, None) for r in payload["workflow_runs"] if isinstance(r, dict)]
    if isinstance(payload.get("runs"), list):
        repo = payload.get("repo")
        return [_one_run(r, repo) for r in payload["runs"] if isinstance(r, dict)]
    return out


def runs_from_ledger(ledger: dict[str, Any]) -> list[dict[str, Any]]:
    """Run records carried by the ledger itself.

    The ledger is a superset of any `runs` payload: it is what the previous runs
    of this census actually fetched, and it keeps each row's workflow and
    conclusion. Re-analysing from a narrower payload alone silently shrinks the
    window -- the 2026-12-08 ledger holds 291 runs while the matching runs payload
    holds 180, which moved `hardening gates` from 31/38 to 24/32.
    """
    out: list[dict[str, Any]] = []
    for run_id, rec in (ledger or {}).items():
        if not isinstance(rec, dict):
            continue
        conclusion = (rec.get("conclusion") or "").lower() or None
        out.append(
            {
                "run_id": str(rec.get("run_id") or run_id),
                "repo": rec.get("repo"),
                "workflow": rec.get("workflow") or "(unnamed workflow)",
                "branch": rec.get("branch"),
                "conclusion": conclusion,
                "created_at": rec.get("created_at"),
            }
        )
    return out


def load_ledger(path: str | os.PathLike[str] | None) -> dict[str, Any]:
    """The per-run job detail, keyed by run id (the shape this tool writes)."""
    if not path:
        return {}
    try:
        doc = json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        return {}
    runs = doc.get("runs") if isinstance(doc, dict) else None
    if isinstance(runs, dict):
        return runs
    if isinstance(runs, list):
        return {str(r.get("run_id")): r for r in runs if isinstance(r, dict)}
    return {}


# --------------------------------------------------------------------------- #
# analysis
# --------------------------------------------------------------------------- #
def _job_stats(jobs: Iterable[dict[str, Any]]) -> dict[str, Any]:
    jobs = [j for j in jobs or [] if isinstance(j, dict)]
    failed_steps: dict[str, int] = {}
    for job in jobs:
        for step in job.get("steps_failed") or []:
            failed_steps[step] = failed_steps.get(step, 0) + 1
    return {
        "jobs_total": len(jobs),
        "jobs_terminal": sum(
            1 for j in jobs if str(j.get("conclusion") or "").lower() in TERMINAL
        ),
        "jobs_failed": sum(
            1 for j in jobs if str(j.get("conclusion") or "").lower() == "failure"
        ),
        # Sorted, because a dict's order in the report should not depend on
        # which run happened to be visited first.
        "failing_steps": [
            {"step": step, "failures": n}
            for step, n in sorted(failed_steps.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
    }


def analyse(
    runs: list[dict[str, Any]],
    ledger: dict[str, Any] | None = None,
    threshold: float = DEFAULT_THRESHOLD,
    min_runs: int = DEFAULT_MIN_RUNS,
    previous: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Per-workflow failure rates, with the flag and its justification.

    A run is one row of the input. Its conclusion decides success, failure,
    excluded (cancelled) or in-flight. The denominator is terminal-minus-cancelled,
    so a flaky 40-run workflow with 20 cancels and 10 failures reports 10/20 = 50%,
    not 10/40 = 25%: the cancels were never verdicts, and counting them as passes
    would launder a broken workflow into a healthy-looking one.
    """
    ledger = ledger or {}
    seen: set[tuple[str | None, str]] = set()
    by_workflow: dict[tuple[str | None, str], list[dict[str, Any]]] = {}
    for run in runs:
        key = (run.get("repo"), str(run.get("run_id") or ""))
        if key[1] and key in seen:
            continue  # the same run arriving from two payloads is one run
        seen.add(key)
        by_workflow.setdefault((run.get("repo"), run.get("workflow")), []).append(run)

    previously: dict[tuple[str | None, str], float] = {}
    for row in (previous or {}).get("workflows") or []:
        if row.get("flagged"):
            previously[(row.get("repo"), row.get("workflow"))] = row.get("failure_rate")

    workflows: list[dict[str, Any]] = []
    for (repo, workflow), group in by_workflow.items():
        counts = {"success": 0, "failure": 0, "cancelled": 0, "in_flight": 0, "other": 0}
        jobs: list[dict[str, Any]] = []
        for run in group:
            jobs.extend((ledger.get(run["run_id"]) or {}).get("jobs") or [])
            conclusion = run.get("conclusion")
            if not conclusion:
                counts["in_flight"] += 1
            elif conclusion in NOT_A_VERDICT:
                counts["cancelled"] += 1
            elif conclusion == "success":
                counts["success"] += 1
            elif conclusion == "failure":
                counts["failure"] += 1
            elif conclusion in TERMINAL:
                counts["other"] += 1
            else:
                counts["in_flight"] += 1

        verdicts = len(group) - counts["in_flight"]
        denominator = verdicts - counts["cancelled"]
        rate = (counts["failure"] / denominator) if denominator else None
        flagged = bool(
            rate is not None and rate > threshold and denominator >= min_runs
        )
        row = {
            "repo": repo,
            "workflow": workflow,
            "runs": len(group),
            "verdicts": verdicts,
            "denominator": denominator,
            "success": counts["success"],
            "failure": counts["failure"],
            "cancelled": counts["cancelled"],
            "other": counts["other"],
            "in_flight": counts["in_flight"],
            "failure_rate": round(rate, 4) if rate is not None else None,
            "flagged": flagged,
            "flag_reason": _flag_reason(rate, denominator, threshold, min_runs)
            if not flagged
            else None,
            "persistent": flagged and (repo, workflow) in previously,
            "previously_flagged": (repo, workflow) in previously,
            "first_run": min((r.get("created_at") or "") for r in group) or None,
            "last_run": max((r.get("created_at") or "") for r in group) or None,
        }
        row.update(_job_stats(jobs))
        workflows.append(row)

    # Worst first, then by volume: a 100% workflow with 3 runs is a curiosity, a
    # 90% workflow with 200 runs is an emergency, and both sort above a 20% one.
    workflows.sort(
        key=lambda r: (-(r["failure_rate"] or -1), -r["denominator"], r["workflow"] or "")
    )
    flagged_rows = [r for r in workflows if r["flagged"]]
    starts = [r["first_run"] for r in workflows if r["first_run"]]
    ends = [r["last_run"] for r in workflows if r["last_run"]]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "threshold": threshold,
        "min_runs": min_runs,
        "window": {
            "runs": len(runs),
            "workflows": len(workflows),
            "first": min(starts) if starts else None,
            "last": max(ends) if ends else None,
            "in_flight": sum(r["in_flight"] for r in workflows),
        },
        "flagged_count": len(flagged_rows),
        "persistent_count": sum(1 for r in workflows if r["persistent"]),
        "flagged": flagged_rows,
        "workflows": workflows,
    }


def _flag_reason(
    rate: float | None, denominator: int, threshold: float, min_runs: int
) -> str | None:
    """Why a workflow was NOT flagged — silence about a near-miss is how a 49% flapper hides."""
    if rate is None:
        return "no verdicts in the window (all cancelled or in flight)"
    if rate > threshold and denominator < min_runs:
        return "rate %.0f%% but only %d verdict(s) < min-runs %d" % (
            rate * 100,
            denominator,
            min_runs,
        )
    return None


# --------------------------------------------------------------------------- #
# live fetch
# --------------------------------------------------------------------------- #
class Gh:
    """Minimal REST client that records call count and remaining quota."""

    def __init__(self, token: str, timeout: int = 30):
        self.token = token
        self.timeout = timeout
        self.calls = 0
        self.remaining: int | None = None

    def get(self, path: str) -> tuple[dict[str, Any], dict[str, str]]:
        url = path if path.startswith("http") else API_ROOT + path
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": "bearer %s" % self.token,
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "gha-job-census",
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
                    print("  rate limited (%d); sleeping %ds" % (exc.code, wait), file=sys.stderr)
                    time.sleep(wait)
                    continue
                detail = exc.read().decode("utf-8", "replace")[:400]
                raise SystemExit("GET %s -> HTTP %d: %s" % (path, exc.code, detail))
            except urllib.error.URLError as exc:
                if attempt < 3:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise SystemExit("GET %s -> %s" % (path, exc.reason))
        raise SystemExit("GET %s -> exhausted retries" % path)


def fetch_runs(gh: Gh, repo: str, limit: int, branch: str | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    page = 1
    while len(out) < limit:
        per = min(100, limit - len(out))
        suffix = "&branch=%s" % branch if branch else ""
        data, _ = gh.get(
            "/repos/%s/actions/runs?per_page=%d&page=%d%s" % (repo, per, page, suffix)
        )
        batch = data.get("workflow_runs") or []
        out.extend(batch)
        if len(batch) < per:
            break
        page += 1
    return out[:limit]


def fetch_jobs(gh: Gh, repo: str, run_id: str) -> dict[str, Any]:
    """One run's jobs, in the ledger shape this tool writes."""
    data, _ = gh.get("/repos/%s/actions/runs/%s/jobs?per_page=100" % (repo, run_id))
    jobs = []
    for j in data.get("jobs") or []:
        steps = j.get("steps") or []
        jobs.append(
            {
                "job": j.get("name"),
                "conclusion": j.get("conclusion"),
                "status": j.get("status"),
                "id": j.get("id"),
                "started_at": j.get("started_at"),
                "completed_at": j.get("completed_at"),
                "steps_total": len(steps),
                "steps_skipped": sum(1 for s in steps if s.get("conclusion") == "skipped"),
                "steps_failed": [
                    s.get("name") for s in steps if s.get("conclusion") == "failure"
                ],
            }
        )
    return {"run_id": str(run_id), "repo": repo, "jobs": jobs}


def collect_live(
    gh: Gh,
    repo: str,
    limit: int,
    workers: int = 8,
    min_quota: int = MIN_QUOTA,
    ledger: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    ledger = dict(ledger or {})
    me, _ = gh.get("/rate_limit")
    remaining = ((me.get("resources") or {}).get("core") or {}).get("remaining")
    if remaining is not None and remaining < min_quota:
        raise SystemExit(
            "refusing to run: only %d core calls left (needs ~%d). Wait for the reset "
            "or raise --min-quota deliberately." % (remaining, min_quota)
        )
    raw_runs = fetch_runs(gh, repo, limit)
    runs = [_one_run(r, repo) for r in raw_runs]
    todo = [r for r in runs if r["run_id"] and r["run_id"] not in ledger]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(fetch_jobs, gh, repo, r["run_id"]): r["run_id"] for r in todo}
        for fut in as_completed(futures):
            res = fut.result()
            res["workflow"] = next(
                (r["workflow"] for r in runs if r["run_id"] == res["run_id"]), None
            )
            ledger[res["run_id"]] = res
    return runs, ledger


# --------------------------------------------------------------------------- #
# output
# --------------------------------------------------------------------------- #
def print_summary(report: dict[str, Any]) -> None:
    w = report["window"]
    print(
        "window: %s runs / %s workflows (%s -> %s), %d still in flight"
        % (w["runs"], w["workflows"], w["first"], w["last"], w["in_flight"])
    )
    print(
        "flag: failure_rate > %.0f%% and >= %d verdicts (cancelled runs excluded from the rate)"
        % (report["threshold"] * 100, report["min_runs"])
    )
    if report.get("repos"):
        print("repos: %s" % ", ".join(report["repos"]))
    skipped = report.get("repos_skipped") or []
    if skipped:
        print("\nSKIPPED REPOS (unreadable, not measured - this is not a pass):")
        for row in skipped:
            print("  %s: %s" % (row.get("repo"), row.get("reason")))
    if not report["flagged"]:
        print("\nFLAGGED WORKFLOWS: none")
        return
    print(
        "\nFLAGGED WORKFLOWS (%d; %d also flagged in the previous report):"
        % (report["flagged_count"], report["persistent_count"])
    )
    for r in report["flagged"]:
        marks = " PERSISTENT" if r["persistent"] else ""
        print(
            "\n  %s%s\n    %d/%d verdicts failed = %.1f%% (runs %d, cancelled %d, in flight %d)%s"
            % (
                r["workflow"],
                "  [%s]" % r["repo"] if r["repo"] else "",
                r["failure"],
                r["denominator"],
                (r["failure_rate"] or 0) * 100,
                r["runs"],
                r["cancelled"],
                r["in_flight"],
                marks,
            )
        )
        if r["jobs_failed"]:
            print("    jobs failing: %d/%d" % (r["jobs_failed"], r["jobs_terminal"]))
        for step in r["failing_steps"][:3]:
            print("    step: %s (%d)" % (step["step"], step["failures"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Per-workflow job-level failure-rate census; flags chronic flappers."
    )
    ap.add_argument("--repo", action="append", default=[], help="owner/name, repeatable")
    ap.add_argument("--limit", type=int, default=60, help="runs per repo (default 60)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--min-quota", type=int, default=MIN_QUOTA)
    ap.add_argument("--runs-json", type=Path, default=None, help="analyse this instead of fetching")
    ap.add_argument("--jobs-json", type=Path, default=None, help="job ledger to reuse/append")
    ap.add_argument("--previous", type=Path, default=None, help="previous report, for `persistent`")
    ap.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    ap.add_argument("--min-runs", type=int, default=DEFAULT_MIN_RUNS)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--ledger-out", type=Path, default=None, help="write the job ledger here")
    ap.add_argument("--print-summary", action="store_true")
    ap.add_argument(
        "--tolerate-repo-errors",
        action="store_true",
        help="when one --repo cannot be read, warn and measure the rest (recorded in repos_skipped)",
    )
    ap.add_argument("--fail-on-flagged", action="store_true")
    ap.add_argument("--token-env", default="GH_TOKEN")
    args = ap.parse_args(argv)

    previous = None
    if args.previous and args.previous.exists():
        try:
            previous = json.load(open(args.previous, encoding="utf-8"))
        except (ValueError, OSError):
            previous = None

    ledger = load_ledger(args.jobs_json)
    # Offline analysis never skips a repo; the live branch fills this in.
    skipped: list[dict[str, str]] = []

    if args.runs_json or ledger:
        runs = []
        if args.runs_json:
            try:
                payload = json.load(open(args.runs_json, encoding="utf-8"))
            except FileNotFoundError:
                print("error: --runs-json %s does not exist" % args.runs_json, file=sys.stderr)
                return 2
            runs = normalise_runs(payload)
        # Union, not preference: the ledger usually reaches further back than the
        # payload it was built from, and dropping those runs understates the rate.
        known = {r["run_id"] for r in runs}
        extra = [r for r in runs_from_ledger(ledger) if r["run_id"] not in known]
        if extra:
            print("ledger contributes %d run(s) beyond the runs payload" % len(extra))
        runs.extend(extra)
    else:
        repos = args.repo or [os.environ.get("GITHUB_REPOSITORY", "")]
        repos = [r for r in repos if r and "/" in r]
        if not repos:
            print("error: --repo owner/name (or GITHUB_REPOSITORY) is required", file=sys.stderr)
            return 2
        token = os.environ.get(args.token_env) or os.environ.get("GITHUB_TOKEN")
        if not token:
            print(
                "error: set %s (or GITHUB_TOKEN) to a token with actions read"
                % args.token_env,
                file=sys.stderr,
            )
            return 2
        gh = Gh(token)
        runs = []
        for repo in repos:
            try:
                repo_runs, ledger = collect_live(
                    gh, repo, args.limit, args.workers, args.min_quota, ledger
                )
            except SystemExit as exc:
                if not args.tolerate_repo_errors:
                    raise
                why = str(exc).strip().splitlines()[0][:200] if str(exc).strip() else "unreadable"
                skipped.append({"repo": repo, "reason": why})
                print("warning: skipped %s -- %s" % (repo, why), file=sys.stderr)
                continue
            runs.extend(repo_runs)
        if not runs:
            print(
                "error: no repository could be read (%d skipped: %s)"
                % (len(skipped), ", ".join(s["repo"] for s in skipped) or "none requested"),
                file=sys.stderr,
            )
            return 2

    report = analyse(runs, ledger, args.threshold, args.min_runs, previous)
    report["repos"] = sorted({r["repo"] for r in runs if r.get("repo")})
    report["repos_skipped"] = skipped

    if args.ledger_out:
        args.ledger_out.parent.mkdir(parents=True, exist_ok=True)
        args.ledger_out.write_text(
            json.dumps({"runs": ledger}, indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )
        print("wrote %s (%d run(s))" % (args.ledger_out, len(ledger)))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print("wrote %s (%d workflow(s))" % (args.out, len(report["workflows"])))

    print_summary(report)

    if args.fail_on_flagged and report["flagged"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
