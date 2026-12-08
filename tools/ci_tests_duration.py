#!/usr/bin/env python3
"""Report the runtime distribution of a workflow, so a 2x swing is visible.

GitHub already records `run_started_at` and `updated_at` per run, so duration is
not missing - it is just never summarised, and a run that takes twice as long as
its predecessor is indistinguishable from one that took the same time. This tool
prints the distribution and can append it to a committed history file.

Measured on ci-tests.yml, 2026-12-08: 445s, 553s, 565s, 586s, 615s, 618s, 672s,
677s, 704s, 708s, 718s, 982s - min 445, median 645, max 982, a 2.2x spread.

Usage:
    python tools/ci_tests_duration.py                     # ci-tests.yml, last 30
    python tools/ci_tests_duration.py --workflow ci.yml --limit 50
    python tools/ci_tests_duration.py --history docs/ci_duration_history.json
    python tools/ci_tests_duration.py --since 2026-12-08T00:00:00Z

Reads with the `gh` CLI (no token handling here) and never writes unless asked.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import statistics
import subprocess
import sys

REPO = "eltonaguiar/findtorontoevents_antigravity.ca"


def _ts(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def parse_runs(out: str) -> list[dict]:
    runs = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 6:
            continue
        rid, conclusion, started, updated, sha, event = parts
        if conclusion not in ("success", "failure") or started == "null":
            continue
        seconds = (_ts(updated) - _ts(started)).total_seconds()
        runs.append({"id": rid, "conclusion": conclusion, "started": started,
                     "seconds": round(seconds, 1), "sha": sha, "event": event})
    return runs


def fetch(workflow: str, limit: int) -> list[dict]:
    """Completed runs with a duration in seconds, newest first.

    Shells out to `gh`. On a host where that is unavailable (an execution-alias
    sandbox rejects CreateProcess with WinError 5), pass --runs-json instead: the
    same TSV can be produced by any caller and this parser is the only consumer.
    """
    try:
        out = subprocess.run(
            ["gh", "api", f"repos/{REPO}/actions/workflows/{workflow}/runs?per_page={limit}",
             "--jq",
             '.workflow_runs[]|[.id,(.conclusion//.status),(.run_started_at//.created_at),'
             '.updated_at,.head_sha[0:8],.event]|@tsv'],
            capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"cannot call gh ({exc}); re-run with --runs-json <tsv file>") from None
    return parse_runs(out)
    runs = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 6:
            continue
        rid, conclusion, started, updated, sha, event = parts
        if conclusion not in ("success", "failure") or started == "null":
            continue
        seconds = (_ts(updated) - _ts(started)).total_seconds()
        runs.append({"id": rid, "conclusion": conclusion, "started": started,
                     "seconds": round(seconds, 1), "sha": sha, "event": event})
    return runs


def summarise(runs: list[dict]) -> dict:
    if not runs:
        return {"n": 0}
    secs = [r["seconds"] for r in runs]
    return {"n": len(secs), "min_s": min(secs), "median_s": statistics.median(secs),
            "max_s": max(secs), "mean_s": round(statistics.fmean(secs), 1),
            "spread": round(max(secs) / min(secs), 2) if min(secs) else None,
            "p90_s": sorted(secs)[max(0, int(len(secs) * 0.9) - 1)]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workflow", default="ci-tests.yml")
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--since", default=None, help="ISO timestamp; ignore older runs")
    ap.add_argument("--history", default=None,
                    help="append one summary record to this JSON file")
    ap.add_argument("--json", default=None, help="write the run list here")
    ap.add_argument("--runs-json", default=None, metavar="TSV",
                    help="read the gh --jq TSV from a file instead of calling gh")
    a = ap.parse_args(argv)

    if a.runs_json:
        runs = parse_runs(open(a.runs_json, encoding="utf-8").read())
    else:
        runs = fetch(a.workflow, a.limit)
    if a.since:
        cutoff = _ts(a.since)
        runs = [r for r in runs if _ts(r["started"]) >= cutoff]
    stats = summarise(runs)

    print(f"{a.workflow}: {stats.get('n', 0)} completed runs")
    if stats.get("n"):
        print("  min %(min_s).0fs | median %(median_s).0fs | p90 %(p90_s).0fs | "
              "max %(max_s).0fs | spread %(spread)sx" % stats)
        for r in sorted(runs, key=lambda x: x["started"], reverse=True)[:5]:
            print("  %s %-10s %7.0fs  %s" % (r["started"][:19], r["conclusion"],
                                             r["seconds"], r["sha"]))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"workflow": a.workflow, "stats": stats, "runs": runs}, fh, indent=2)
            fh.write("\n")
    if a.history:
        record = {"recorded_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "workflow": a.workflow, **stats}
        data = {"schema": "ci-duration-history/v1", "records": []}
        if os.path.exists(a.history):
            data = json.load(open(a.history, encoding="utf-8"))
        data.setdefault("records", []).append(record)
        with open(a.history, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        print(f"appended a record to {a.history} ({len(data['records'])} total)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
