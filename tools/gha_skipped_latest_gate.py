#!/usr/bin/env python3
"""Fail CI when any scheduled workflow's LATEST run ended `skipped`.

Why this exists
---------------
A run whose every job is skipped exits 0 and renders GREEN. Nothing in the
Actions UI, the badge, or a pass/fail census distinguishes it from work that
actually happened. On 2026-12-07 `asterdex-paper-trading` produced a skipped
run and stayed invisible for ~10h; `gha-failure-digest` only reports it two
hours later and, by design, never fails (a red reporter would bury its own
signal). This gate is the failing half of that pair.

What "skipped" means here
-------------------------
The run-level conclusion is `skipped`. That happens when the whole workflow is
gated out — a job-level `if:` that is false, a `needs` dependency that skipped,
a matrix exclusion that removed every combination, or a concurrency/condition
interaction. A single skipped *step* inside a successful run is NOT this
condition; that is step-level and is audited elsewhere.

Usage
-----
    python3 tools/gha_skipped_latest_gate.py                # gate, exit 1 on findings
    python3 tools/gha_skipped_latest_gate.py --json out.json
    python3 tools/gha_skipped_latest_gate.py --from-json fixture.json   # offline
    python3 tools/gha_skipped_latest_gate.py --allow "asterdex-paper-trading.yml"

Exit codes: 0 clean, 1 skipped latest run(s) found, 2 could not evaluate.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"
DEFAULT_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
def _token() -> str:
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if tok:
        return tok
    try:
        import subprocess

        return subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    except Exception:
        return ""


def api(path: str, token: str) -> dict:
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.load(r)


# --------------------------------------------------------------------------- #
# Pure logic (unit-testable, no network)
# --------------------------------------------------------------------------- #
def scheduled_paths(workflow_dir: Path = WORKFLOW_DIR) -> set[str]:
    """Workflow files that declare a `schedule:` trigger, as `.github/workflows/<name>`."""
    out: set[str] = set()
    if not workflow_dir.is_dir():
        return out
    for f in sorted(workflow_dir.glob("*.y*ml")):
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        # A top-level `on:` mapping with a `schedule:` key, indented under it.
        for line in text.splitlines():
            if line.strip() == "schedule:" or line.strip().startswith("schedule: ["):
                out.add(f".github/workflows/{f.name}")
                break
    return out


def latest_by_workflow(runs: list[dict]) -> dict[str, dict]:
    """Newest run per workflow path. `runs` must be newest-first."""
    best: dict[str, dict] = {}
    for r in runs:
        path = r.get("path")
        if not path:
            continue
        if path not in best:
            best[path] = r
    return best


def findings(latest: dict[str, dict], scheduled: set[str], allow: set[str]) -> list[dict]:
    """Scheduled workflows whose latest run conclusion is `skipped`."""
    out = []
    for path in sorted(scheduled):
        name = path.rsplit("/", 1)[-1]
        if name in allow or path in allow:
            continue
        run = latest.get(path)
        if not run:
            continue
        if (run.get("conclusion") or "") == "skipped":
            out.append(
                {
                    "workflow": name,
                    "path": path,
                    "name": run.get("name") or name,
                    "run_id": run.get("id"),
                    "event": run.get("event"),
                    "created_at": run.get("created_at"),
                    "html_url": run.get("html_url"),
                }
            )
    return out


# --------------------------------------------------------------------------- #
# Collection
# --------------------------------------------------------------------------- #
def collect(repo: str, token: str, max_pages: int, cap_lookups: int) -> tuple[dict, list[dict]]:
    """Page newest-first until every workflow has a latest run, then fill gaps."""
    runs: list[dict] = []
    seen: set[str] = set()

    workflows = []
    page = 1
    while True:
        d = api(f"/repos/{repo}/actions/workflows?per_page=100&page={page}", token)
        workflows.extend(d.get("workflows") or [])
        if len(d.get("workflows") or []) < 100:
            break
        page += 1
    active = {w["path"]: w for w in workflows if w.get("state") == "active"}

    for p in range(1, max_pages + 1):
        d = api(f"/repos/{repo}/actions/runs?per_page=100&page={p}", token)
        batch = d.get("workflow_runs") or []
        if not batch:
            break
        for r in batch:
            path = r.get("path")
            if path and path in active and path not in seen:
                seen.add(path)
                runs.append(r)
        if len(seen) >= len(active):
            break

    # Gap fill: workflows quiet for longer than the paged window.
    missing = [p for p in active if p not in seen]
    for path in missing[:cap_lookups]:
        wf = active[path]
        try:
            d = api(
                f"/repos/{repo}/actions/workflows/{wf['id']}/runs?per_page=1&branch=main",
                token,
            )
            got = d.get("workflow_runs") or []
            if got:
                runs.append(got[0])
                seen.add(path)
        except Exception as e:  # noqa: BLE001 - reported, not fatal
            print(f"[skipped-gate] lookup failed for {path}: {e}", file=sys.stderr)

    return latest_by_workflow(sorted(runs, key=lambda r: r.get("created_at") or "", reverse=True)), [
        {"path": p, "name": active[p].get("name")} for p in missing[cap_lookups:]
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--json", default="")
    ap.add_argument("--from-json", default="", help="offline: file of workflow_runs")
    ap.add_argument("--max-pages", type=int, default=30)
    ap.add_argument("--cap-lookups", type=int, default=250)
    ap.add_argument("--allow", action="append", default=[],
                    help="workflow file name or path to ignore (repeatable)")
    args = ap.parse_args()

    sched = scheduled_paths()
    if not sched:
        print("[skipped-gate] could not read any scheduled workflow locally", file=sys.stderr)
        return 2

    if args.from_json:
        raw = json.loads(Path(args.from_json).read_text())
        runs = raw.get("workflow_runs", raw) if isinstance(raw, dict) else raw
        latest = latest_by_workflow(
            sorted(runs, key=lambda r: r.get("created_at") or "", reverse=True)
        )
        unevaluated: list[dict] = []
    else:
        token = _token()
        if not token:
            print("[skipped-gate] no GitHub token (GH_TOKEN/GITHUB_TOKEN/gh auth)", file=sys.stderr)
            return 2
        try:
            latest, unevaluated = collect(args.repo, token, args.max_pages, args.cap_lookups)
        except Exception as e:  # noqa: BLE001
            print(f"[skipped-gate] cannot enumerate runs: {e}", file=sys.stderr)
            return 2

    found = findings(latest, sched, set(args.allow))

    print(f"[skipped-gate] scheduled workflows on disk: {len(sched)}")
    print(f"[skipped-gate] with a latest run resolved:  {len(latest)}")
    if unevaluated:
        print(f"[skipped-gate] NOT resolved (treated as unknown): {len(unevaluated)}")

    if args.json:
        Path(args.json).write_text(
            json.dumps(
                {
                    "scheduled_on_disk": sorted(sched),
                    "evaluated": len(latest),
                    "skipped_latest": found,
                    "unevaluated": unevaluated,
                },
                indent=2,
            )
            + "\n"
        )

    if not found:
        print("[skipped-gate] PASS — no scheduled workflow's latest run is `skipped`")
        return 0

    print(f"[skipped-gate] FAIL — {len(found)} scheduled workflow(s) have a skipped latest run:")
    for f in found:
        print(f"  - {f['workflow']}: run {f['run_id']} ({f['event']}, {f['created_at']}) {f['html_url']}")
    print(
        "\nA skipped run exits 0 and renders green. Fix the job-level condition that "
        "gated it out, or add `--allow <workflow>.yml` if the skip is intended."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
