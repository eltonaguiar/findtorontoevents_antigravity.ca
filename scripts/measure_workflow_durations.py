#!/usr/bin/env python3
"""Measure real run durations per workflow, for scripts/concurrency_queue_lint.py.

Why this exists
---------------
The "a 2-minute workflow on an hourly cron needs no queue" judgement cannot be
made from a `timeout-minutes` value or a comment - both are guesses, and this
repo already paid for one: audit-dashboard.yml carried "30-35min" for months
while the measured end-to-end run was 74-84 min, which is what sent an
investigation hunting a phantom canceller.

This writes the numbers the lint compares against. For every workflow file it
fetches the most recent completed runs and records:

    median_minutes              median wall time (started -> updated), queued wait excluded
    p90_minutes                 90th percentile, so "one long run" is visible
    runs_considered             how many completed runs went into the median
    shortest_interval_minutes   from the workflow's own crons (scripts/gha_cron.py)
    interval_source             "cron" or null (no cron / unparseable)
    sampled_at                  UTC timestamp of the API read

No network call happens in CI: the lint reads the committed JSON. Re-run this
script to refresh it.

Usage:
    GITHUB_TOKEN=... python3 scripts/measure_workflow_durations.py \
        --repo eltonaguiar/findtorontoevents_antigravity.ca \
        --out docs/review_2026-12-08/concurrency_durations.json

    # parallel shards (each writes its own file, merged with --merge)
    ... --shard 0/4 --out /tmp/d0.json
    ... --merge /tmp/d0.json /tmp/d1.json --out <final>

Rate limits: the Actions runs API is metered per token. On 403/429 the script
reads X-RateLimit-Reset and sleeps until it, then retries once; if it still
fails it prints the reset time and exits 2 without writing a partial file.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

API = "https://api.github.com"
UA = "hermes-concurrency-duration-measure/1.0"


def parse_iso(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def api_get(url: str, token: str, retry: bool = True) -> tuple[int, dict, dict]:
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": UA,
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8")), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        headers = dict(exc.headers or {})
        if exc.code == 404:
            # A template (`_foo.yml`) or a workflow GitHub has never registered.
            # Not an error for the purpose of measuring the estate.
            return 404, {"message": body[:200]}, headers
        if exc.code in (403, 429) and retry:
            reset = headers.get("X-RateLimit-Reset") or headers.get("x-ratelimit-reset")
            wait = max(1.0, float(reset) - time.time() + 2) if reset else 60.0
            if wait <= 900:  # never sleep longer than 15 min per attempt
                print(f"  rate limited; sleeping {wait:.0f}s until reset", file=sys.stderr)
                time.sleep(wait)
                return api_get(url, token, retry=False)
            print(f"  rate limited; reset in {wait / 60:.0f} min (too long) - aborting", file=sys.stderr)
        raise SystemExit(f"::error::GET {url} -> HTTP {exc.code}: {body[:300]}")
    except urllib.error.URLError as exc:
        raise SystemExit(f"::error::GET {url} -> {exc.reason}")


def workflow_files(root: str) -> list[str]:
    wfdir = os.path.join(root, ".github", "workflows")
    return sorted(glob.glob(os.path.join(wfdir, "*.yml")) + glob.glob(os.path.join(wfdir, "*.yaml")))


def intervals(root: str, path: str) -> tuple[float | None, list[str]]:
    sys.path.insert(0, os.path.join(root, "scripts"))
    from gha_cron import cron_interval_hours, extract_crons  # noqa: E402

    crons = extract_crons(open(path, encoding="utf-8", errors="replace").read())
    hours = [h for h in (cron_interval_hours(c) for c in crons) if h]
    return (round(min(hours) * 60.0, 2) if hours else None), crons


def measure_file(repo: str, rel: str, token: str, per_page: int, max_hours: float = 24.0) -> dict:
    # The runs endpoint takes the workflow FILE NAME, not the repo-relative path:
    # `/actions/workflows/.github/workflows/foo.yml/runs` answers 404, and a 404
    # read as "0 completed runs" would silently produce an empty duration table.
    slug = os.path.basename(rel)
    url = (f"{API}/repos/{repo}/actions/workflows/{slug}/runs"
           f"?status=completed&per_page={per_page}&exclude_pull_requests=true")
    status, payload, _ = api_get(url, token)
    if status != 200:
        return {"runs_considered": 0, "error": f"HTTP {status}"}
    durations: list[float] = []
    conclusions: dict[str, int] = {}
    excluded_over_cap = 0
    for run in payload.get("workflow_runs", []):
        start = parse_iso(run.get("run_started_at") or run.get("created_at") or "")
        end = parse_iso(run.get("updated_at") or "")
        if not start or not end:
            continue
        minutes = (end - start).total_seconds() / 60.0
        if minutes <= 0:
            continue
        if minutes > max_hours * 60.0:
            # A run that waited days for a runner and was then cancelled reports
            # an "updated_at" far from its start; that is a queue artifact, not a
            # pipeline duration. Counting it would make the median meaningless
            # (ai-tournament-pipeline read 277,342 minutes over 20 runs).
            excluded_over_cap += 1
            continue
        durations.append(minutes)
        key = run.get("conclusion") or "unknown"
        conclusions[key] = conclusions.get(key, 0) + 1
    out = {
        "runs_considered": len(durations),
        "runs_excluded_over_cap": excluded_over_cap,
        "duration_cap_hours": max_hours,
        "conclusions": conclusions,
        "sampled_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if durations:
        ordered = sorted(durations)
        out["median_minutes"] = round(statistics.median(ordered), 2)
        out["p90_minutes"] = round(ordered[max(0, min(len(ordered) - 1, int(round(0.9 * (len(ordered) - 1)))))], 2)
        out["max_minutes"] = round(ordered[-1], 2)
        out["min_minutes"] = round(ordered[0], 2)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repository root (default: .)")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""),
                    help="owner/repo (default: $GITHUB_REPOSITORY)")
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "",
                    help="GitHub token (default: $GITHUB_TOKEN / $GH_TOKEN)")
    ap.add_argument("--out", required=True, help="JSON file to write")
    ap.add_argument("--per-page", type=int, default=20, help="completed runs sampled per workflow (default 20)")
    ap.add_argument("--shard", default="", help="i/n - measure only slice i of n")
    ap.add_argument("--merge", nargs="*", default=[], help="merge previously written shard files into --out")
    ap.add_argument("--only", default="", help="measure just these workflow file names (substring match, comma separated)")
    ap.add_argument("--max-hours", type=float, default=24.0,
                    help="drop runs longer than this from the median (queue artifacts; default 24h)")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    workflows: dict[str, dict] = {}

    if args.merge:
        for path in args.merge:
            data = json.load(open(path, encoding="utf-8"))
            workflows.update(data.get("workflows", {}))
    elif True:
        if not args.repo or not args.token:
            raise SystemExit("::error::--repo and --token (or $GITHUB_TOKEN) are required")
        files = workflow_files(root)
        if args.only:
            needles = [n.strip() for n in args.only.split(",") if n.strip()]
            files = [f for f in files if any(n in os.path.basename(f) for n in needles)]
        if args.shard:
            i, n = (int(x) for x in args.shard.split("/"))
            files = [f for k, f in enumerate(files) if k % n == i]
        total = len(files)
        for k, path in enumerate(files, 1):
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            interval, crons = intervals(root, path)
            if not crons:
                # No cron: a push/dispatch-only workflow has no "next fire" that
                # can replace a pending run, so measuring its duration is noise.
                workflows[rel] = {"shortest_interval_minutes": None, "crons": [],
                                  "runs_considered": 0, "skipped": "no cron"}
                continue
            rec = measure_file(args.repo, rel, args.token, args.per_page, args.max_hours)
            rec["shortest_interval_minutes"] = interval
            rec["crons"] = crons
            if rec.get("median_minutes") and interval:
                rec["duration_over_interval"] = round(rec["median_minutes"] / interval, 3)
            workflows[rel] = rec
            print(f"[{k}/{total}] {rel}: median={rec.get('median_minutes')} min "
                  f"n={rec.get('runs_considered')} interval={interval} min", flush=True)

    out = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repo": args.repo or "(merged)",
        "source": "GET /repos/{repo}/actions/workflows/{file}/runs?status=completed&per_page=N"
                  " (wall time run_started_at -> updated_at; queued wait excluded)",
        "per_page": args.per_page,
        "workflows": dict(sorted(workflows.items())),
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=1, sort_keys=False)
        fh.write("\n")
    print(f"wrote {args.out}: {len(workflows)} workflows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
