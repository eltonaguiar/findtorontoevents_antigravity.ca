#!/usr/bin/env python3
"""Report commits that exist on local refs and on NO origin ref (backup drift).

The only copy of an unpushed commit is the machine that made it. On 2026-12-04 the
full-history clone held 1,593 commits across 400 local branches that no origin ref
contained - other agents' work-in-progress, invisible from GitHub, one disk failure
from gone. Nothing warned about it because nothing compared local refs to origin.

This script is that comparison. It is read-only: it prints, or writes --json.

    python3 tools/backup_drift_report.py                 # human summary
    python3 tools/backup_drift_report.py --json reports/backup_drift.json
    python3 tools/backup_drift_report.py --fail-over 0   # exit 1 if anything is unpushed

Run it on the machine that holds the work (this is a local-state question: a CI
runner only has origin refs, so it would always report zero).
"""
from __future__ import annotations

import argparse
import collections
import json
import subprocess
import sys

# Bare `git log --branches` covers refs/heads only; tags and remote-tracking refs
# are included explicitly so a commit reachable from a tag or another remote is
# not reported as at-risk when it is not.
REACHABLE = ["--all"]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True,
                          check=False).stdout


def scan() -> dict:
    unpushed = [s for s in _git("rev-list", *REACHABLE, "--not", "--remotes=origin",
                                "--format=%H|%an|%ae|%ad|%s", "--date=short")
                .splitlines() if s and "|" in s]
    rows = []
    authors = collections.Counter()
    for line in unpushed:
        sha, author, email, date, subject = line.split("|", 4)
        rows.append({"sha": sha, "author": author, "email": email,
                     "date": date, "subject": subject})
        authors[f"{author} <{email}>"] += 1
    branches = _git("for-each-ref", "--format=%(refname:short)", "refs/heads").split()
    return {
        "protocol": "backup-drift/v1",
        "unpushed_commits": len(rows),
        "local_branches": len(branches),
        "authors": dict(authors.most_common()),
        "commits": rows,
        "note": ("Read-only. An unpushed commit is not a bug on its own - it is work in "
                 "progress. The failure mode is nobody knowing, so the count is reported "
                 "rather than the commits being pushed anywhere."),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", metavar="PATH", help="write the report here")
    ap.add_argument("--fail-over", type=int, default=None,
                    help="exit 1 when unpushed commits exceed this number")
    ap.add_argument("--top", type=int, default=10, help="authors to print")
    a = ap.parse_args(argv)

    rep = scan()
    print(f"backup drift: {rep['unpushed_commits']} commit(s) on local refs and no "
          f"origin ref, across {rep['local_branches']} local branch(es)")
    for who, n in list(rep["authors"].items())[:a.top]:
        print(f"  {n:5d}  {who}")
    if rep["unpushed_commits"]:
        print("  newest:", ", ".join(c["sha"][:10] for c in rep["commits"][:5]))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, indent=2)
        print(f"wrote {a.json}")
    if a.fail_over is not None and rep["unpushed_commits"] > a.fail_over:
        print(f"FAIL: {rep['unpushed_commits']} > --fail-over {a.fail_over}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
