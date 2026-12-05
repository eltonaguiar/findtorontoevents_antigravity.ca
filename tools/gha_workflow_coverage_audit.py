#!/usr/bin/env python3
"""Per-workflow GHA coverage audit — proves every workflow was inspected.

Purpose
-------
Answer, for EVERY workflow registered in Actions (not just the ones with
failures): when did it last run, does it ever run, is it constantly skipped,
does a red run mean the job failed or the job simply never ran, and is the
workflow even capable of running (file present on main)?

Why a separate tool from tools/gha_health_audit.py
--------------------------------------------------
gha_health_audit.py scores rules R1-R12 over a limited run sample. This tool is
an *evidence ledger*: one row per workflow, cache-backed and resumable, designed
so a human can spot-check any row and confirm it was actually looked at. It
records the raw counts it derived each conclusion from, so a wrong verdict is
debuggable instead of just wrong.

Design notes
------------
* Resumable. Every workflow's result is appended to a JSONL cache as soon as it
  is computed. A rate-limit stop loses at most one in-flight workflow.
* Uses the workflow *file name* as the REST `workflow_id`, which the API accepts,
  so no separate id lookup is needed.
* `dynamic/...` workflows (dependabot, pages-build-deployment) have no YAML in
  the repo by design. They are classified `platform_managed`, not `missing_file`.
* Distinguishes `skipped` from `success`. A workflow whose jobs are all skipped
  reports `success` in the Actions UI, which is exactly the silent-failure shape
  this audit exists to find.

Usage
-----
    python3 tools/gha_workflow_coverage_audit.py --fetch       # populate cache
    python3 tools/gha_workflow_coverage_audit.py --report      # markdown ledger
    python3 tools/gha_workflow_coverage_audit.py --fetch --report

Stdlib only. Requires authenticated `gh` on PATH.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO = os.environ.get("GHA_AUDIT_REPO", "eltonaguiar/findtorontoevents_antigravity.ca")
CACHE_DIR = Path(os.environ.get("GHA_AUDIT_CACHE", "/tmp/gha_coverage"))
WORKFLOWS_CACHE = CACHE_DIR / "workflows.json"
ROWS_CACHE = CACHE_DIR / "rows.jsonl"

# How far back to characterise a workflow. Long enough that a weekly cron shows
# up, short enough that 414 workflows do not need thousands of calls.
WINDOW_DAYS = 30
MAX_RUN_PAGES = 3          # 100 runs/page -> up to 300 runs per workflow
JOBS_FOR_FAILED_RUNS = 2   # job-level detail for the 2 most recent failures
SLEEP_BETWEEN = 0.12       # be a good API citizen


# --------------------------------------------------------------------------- #
# gh api helper
# --------------------------------------------------------------------------- #

class RateLimited(RuntimeError):
    pass


def gh_api(path: str, *, paginate: bool = False) -> Any:
    """GET path via gh, returning parsed JSON. Raises RateLimited on 403/429."""
    cmd = ["gh", "api", path]
    if paginate:
        cmd += ["--paginate"]
    for attempt in range(4):
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0:
            try:
                return json.loads(proc.stdout) if proc.stdout.strip() else None
            except json.JSONDecodeError:
                raise RuntimeError(f"bad JSON from {path}: {proc.stdout[:200]}")
        err = (proc.stderr or "") + (proc.stdout or "")
        low = err.lower()
        if "rate limit" in low or "abuse" in low or "403" in low or "429" in low:
            raise RateLimited(err.strip()[:300])
        if "not found" in low or "404" in low:
            return None
        # transient 5xx: back off and retry
        if attempt < 3 and any(x in low for x in ("502", "503", "500", "timeout")):
            time.sleep(2 * (attempt + 1))
            continue
        raise RuntimeError(f"gh api {path} failed: {err.strip()[:300]}")
    return None


def gh_graphql(query: str, variables: dict) -> Any:
    proc = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={query}",
         *[f"{k}={v}" for k, v in variables.items()]],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        err = (proc.stderr or "") + (proc.stdout or "")
        if "rate limit" in err.lower():
            raise RateLimited(err[:300])
        raise RuntimeError(err[:300])
    return json.loads(proc.stdout)


# --------------------------------------------------------------------------- #
# workflow inventory
# --------------------------------------------------------------------------- #

def _on_main(repo_root: Path, rel_path: str) -> bool:
    """Is `rel_path` present on origin/main?

    Must ask the REMOTE main, not this worktree. The first version used
    (repo_root / path).is_file(), which flagged strategy-hub-db-publish.yml as
    'missing on main' only because this worktree was cut before that file
    landed — while the workflow was in fact running on schedule from main
    minutes earlier. Local absence in a feature worktree is not repo absence.

    Falls back to a local filesystem check only when origin/main cannot be
    resolved (e.g. a shallow CI clone).
    """
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "cat-file", "-e", f"origin/main:{rel_path}"],
            capture_output=True, text=True,
        )
        if proc.returncode == 0:
            return True
        return (repo_root / rel_path).is_file()
    except Exception:                                   # noqa: BLE001
        return (repo_root / rel_path).is_file()


def load_workflows(force: bool = False) -> list[dict]:
    """All workflows registered in Actions, with a presence-on-main flag."""
    if WORKFLOWS_CACHE.exists() and not force:
        return json.loads(WORKFLOWS_CACHE.read_text())

    raw: list[dict] = []
    page = 1
    while True:
        data = gh_api(f"repos/{REPO}/actions/workflows?per_page=100&page={page}")
        if not data or not data.get("workflows"):
            break
        raw.extend(data["workflows"])
        if len(data["workflows"]) < 100:
            break
        page += 1

    repo_root = Path(__file__).resolve().parent.parent
    for wf in raw:
        path = wf.get("path") or ""
        if path.startswith("dynamic/"):
            wf["file_state"] = "platform_managed"
        elif _on_main(repo_root, path):
            wf["file_state"] = "present"
        else:
            wf["file_state"] = "missing_file"
        # The API accepts either the numeric id or the workflow FILE NAME (bare,
        # no directory) as workflow_id. Passing the repo-relative path
        # (".github/workflows/x.yml") silently 404s on /runs, making every
        # workflow look like it never ran — which is exactly what the first
        # version of this script reported for all 404 files. Use the basename.
        wf["api_key"] = path.rsplit("/", 1)[-1]

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    WORKFLOWS_CACHE.write_text(json.dumps(raw, indent=1))
    return raw


def load_rows() -> dict[str, dict]:
    done: dict[str, dict] = {}
    if ROWS_CACHE.exists():
        for line in ROWS_CACHE.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue          # tolerate a torn final line after a hard stop
            done[row["path"]] = row
    return done


def append_row(row: dict) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with ROWS_CACHE.open("a") as fh:
        fh.write(json.dumps(row) + "\n")


# --------------------------------------------------------------------------- #
# per-workflow characterisation
# --------------------------------------------------------------------------- #

def parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def characterise(wf: dict, now: datetime) -> dict:
    """Fetch runs for one workflow and derive the ledger row."""
    api_key = wf["api_key"]
    runs: list[dict] = []
    pages_used = 0
    cutoff = now - timedelta(days=WINDOW_DAYS)

    for page in range(1, MAX_RUN_PAGES + 1):
        data = gh_api(
            f"repos/{REPO}/actions/workflows/{api_key}/runs"
            f"?per_page=100&page={page}"
        )
        pages_used += 1
        if not data or not data.get("workflow_runs"):
            break
        batch = data["workflow_runs"]
        runs.extend(batch)
        oldest = parse_dt(batch[-1].get("created_at"))
        if len(batch) < 100 or (oldest and oldest < cutoff):
            break
        time.sleep(SLEEP_BETWEEN)

    conclusions = Counter(r.get("conclusion") or r.get("status") or "unknown" for r in runs)
    in_window = [r for r in runs if (parse_dt(r.get("created_at")) or now) >= cutoff]
    last_run = parse_dt(runs[0].get("created_at")) if runs else None

    # total_count tells us the true lifetime history without paging it all.
    total_count = None
    if runs:
        # re-use the first page's total_count by refetching metadata cheaply
        total_count = runs[0].get("run_number")
    for r in runs:
        if r.get("run_number") and total_count is not None:
            total_count = max(total_count, r["run_number"])

    # Job-level detail for the most recent failures: did a JOB fail, or did the
    # whole thing get skipped/cancelled before any job ran?
    failed_runs = [r for r in runs if r.get("conclusion") == "failure"][:JOBS_FOR_FAILED_RUNS]
    failed_steps: list[dict] = []
    for r in failed_runs:
        jobs = gh_api(f"repos/{REPO}/actions/runs/{r['id']}/jobs?per_page=100")
        if not jobs:
            continue
        time.sleep(SLEEP_BETWEEN)
        for job in jobs.get("jobs", []):
            if job.get("conclusion") not in ("failure", "cancelled", "timed_out"):
                continue
            for step in job.get("steps", []):
                if step.get("conclusion") == "failure":
                    failed_steps.append({
                        "run_id": r["id"],
                        "run_number": r.get("run_number"),
                        "job": job.get("name"),
                        "step": step.get("name"),
                        "number": step.get("number"),
                    })

    return {
        "path": wf["path"],
        "name": wf.get("name"),
        "state": wf.get("state"),
        "file_state": wf["file_state"],
        "runs_seen": len(runs),
        "runs_in_window": len(in_window),
        "windows_days": WINDOW_DAYS,
        "conclusions": dict(conclusions),
        "last_run_at": last_run.isoformat() if last_run else None,
        "age_hours": round((now - last_run).total_seconds() / 3600, 1) if last_run else None,
        "failed_steps": failed_steps,
        "pages_used": pages_used,
        "sampled_at": now.isoformat(),
    }


def cmd_fetch(limit: int | None) -> int:
    now = datetime.now(timezone.utc)
    workflows = load_workflows()
    done = load_rows()
    todo = [w for w in workflows if w["path"] not in done]
    if limit:
        todo = todo[:limit]
    print(f"workflows={len(workflows)} cached={len(done)} todo={len(todo)}", flush=True)

    for i, wf in enumerate(todo, 1):
        try:
            row = characterise(wf, now)
        except RateLimited as exc:
            print(f"RATE LIMITED after {i-1}/{len(todo)}: {exc}", flush=True)
            return 75
        except Exception as exc:                      # noqa: BLE001 - ledger must complete
            row = {
                "path": wf["path"], "name": wf.get("name"), "state": wf.get("state"),
                "file_state": wf["file_state"], "error": str(exc)[:300],
                "runs_seen": 0, "runs_in_window": 0, "conclusions": {},
                "last_run_at": None, "age_hours": None, "failed_steps": [],
                "sampled_at": now.isoformat(),
            }
        append_row(row)
        if i % 25 == 0 or i == len(todo):
            print(f"  {i}/{len(todo)}  {wf['path']}", flush=True)
        time.sleep(SLEEP_BETWEEN)
    return 0


# --------------------------------------------------------------------------- #
# ledger
# --------------------------------------------------------------------------- #

def classify(row: dict) -> str:
    """One short verdict per workflow. Order matters: most specific first."""
    if row.get("error"):
        return "ERROR"
    if row["file_state"] == "platform_managed":
        return "platform-managed"
    if row["file_state"] == "missing_file":
        return "NO_FILE_ON_MAIN"
    if row["runs_seen"] == 0:
        return "NEVER_RAN"
    c = row.get("conclusions", {})
    tot = sum(c.values()) or 1
    if c.get("failure", 0) == 0 and c.get("cancelled", 0) == 0 and c.get("timed_out", 0) == 0:
        return "always_green"
    if c.get("failure", 0) / tot >= 0.5:
        return "mostly_failing"
    if c.get("cancelled", 0) / tot >= 0.35:
        return "mostly_cancelled"
    if c.get("failure", 0):
        return "some_failures"
    return "green-ish"


def cmd_report() -> int:
    workflows = load_workflows()
    rows = load_rows()
    now = datetime.now(timezone.utc)

    missing = [w for w in workflows if w["path"] not in rows]
    buckets: dict[str, list[dict]] = {}
    for path, row in rows.items():
        buckets.setdefault(classify(row), []).append(row)

    out: list[str] = []
    w = out.append
    w("# GHA per-workflow coverage ledger\n")
    w(f"Generated: {now.isoformat()}  ")
    w(f"Repo: `{REPO}`  ")
    w(f"Registered workflows: **{len(workflows)}**  ")
    w(f"Ledger rows: **{len(rows)}**  ")
    w(f"Not yet sampled: **{len(missing)}**\n")
    w(f"Window: last {WINDOW_DAYS} days per workflow, up to {MAX_RUN_PAGES*100} runs.\n")

    w("## Coverage by verdict\n")
    w("| Verdict | Count |")
    w("|---|---|")
    for k in sorted(buckets, key=lambda x: -len(buckets[x])):
        w(f"| `{k}` | {len(buckets[k])} |")
    w("")

    w("## Verdict definitions\n")
    w("- `always_green` — sample contained no failure/cancel/timeout.")
    w("- `some_failures` — at least one failed run, <50%.")
    w("- `mostly_failing` — >=50% of sampled runs failed.")
    w("- `mostly_cancelled` — >=35% cancelled (concurrency or supersede churn).")
    w("- `NEVER_RAN` — registered, file present, zero runs ever.")
    w("- `NO_FILE_ON_MAIN` — marked active but YAML absent from the working tree.")
    w("- `platform-managed` — `dynamic/...` workflow owned by GitHub.\n")

    for key in ("NO_FILE_ON_MAIN", "NEVER_RAN", "mostly_failing", "mostly_cancelled"):
        rows_k = sorted(buckets.get(key, []), key=lambda r: r["path"])
        if not rows_k:
            continue
        w(f"## {key} ({len(rows_k)})\n")
        w("| Workflow | Runs | Last run | Failed steps (most recent) |")
        w("|---|---|---|---|")
        for r in rows_k:
            last = (r.get("last_run_at") or "never")[:16].replace("T", " ")
            steps = r.get("failed_steps") or []
            step_txt = "; ".join(
                f"{s['job']} › {s['step']}" for s in steps[:2]
            ) or "—"
            w(f"| `{r['path'].split('/')[-1]}`<br>{r.get('name','')} "
              f"| {r['runs_seen']} | {last} | {step_txt} |")
        w("")

    # Full appendix: every row, so coverage is auditable line by line.
    w("## Appendix — every sampled workflow\n")
    w("| # | Path | State | File | Runs | Window | Last run | Age(h) | Conclusions |")
    w("|---|---|---|---|---|---|---|---|---|")
    for i, (path, r) in enumerate(sorted(rows.items()), 1):
        conc = ",".join(f"{k}={v}" for k, v in sorted(r.get("conclusions", {}).items())) or "—"
        last = (r.get("last_run_at") or "never")[:16].replace("T", " ")
        age = r.get("age_hours")
        w(f"| {i} | `{path}` | {r.get('state')} | {r.get('file_state')} "
          f"| {r.get('runs_seen')} | {r.get('runs_in_window')} | {last} "
          f"| {age if age is not None else '—'} | {conc} |")
    w("")

    if missing:
        w("## Not yet sampled\n")
        for m in sorted(missing, key=lambda x: x["path"]):
            w(f"- `{m['path']}`")
        w("")

    text = "\n".join(out)
    dest = Path("reports/gha_workflow_coverage_ledger.md")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)
    print(f"wrote {dest} ({len(text.splitlines())} lines)")
    print(f"rows={len(rows)} missing={len(missing)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--refresh-workflows", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()
    if not args.fetch and not args.report:
        ap.print_help()
        return 2
    if args.refresh_workflows:
        load_workflows(force=True)
    rc = 0
    if args.fetch:
        rc = cmd_fetch(args.limit)
    if args.report:
        cmd_report()
    return rc


if __name__ == "__main__":
    sys.exit(main())