#!/usr/bin/env python3
"""Cadence registry: compare each workflow's DECLARED schedule to its OBSERVED run history.

Staleness in this fleet has historically been judged by eye, which produced
false alarms (a 15-minute cron in a commented-out line while the live cron was
every 6 hours; fixed July-2026 dates that can never fire again; monthly and
weekday-only crons collapsing to a 24h default). This tool replaces guessing
with measurement:

  * walks ``.github/workflows/*.yml`` on the checked-out ref and parses the
    ``on:`` block (schedule / workflow_dispatch / push / pull_request /
    workflow_call / workflow_run) — comments are stripped, so a commented-out
    cron is never treated as a live schedule;
  * fetches the last N runs per workflow from the GitHub API and computes the
    OBSERVED interval (median + max gap between run creations) plus the age of
    the most recent successful run;
  * emits ``reports/gha_cadence.json`` (machine readable) and
    ``reports/gha_cadence.md`` (a table sorted by drift_ratio desc).

``drift_ratio`` = observed_median_hours / declared_hours. A value >= 3 means
the workflow fires at least 3x less often than it claims (flag DRIFT_GT_3X).

The cron parser is imported from ``scripts/gha_cron.py`` — the single source of
truth in the repo — consolidated from ``scripts/gha_workflow_audit.py`` rather
than forked.

Stdlib only (urllib), so it runs on stock runners with no third-party deps.

Usage
-----
    GITHUB_TOKEN=... python scripts/gha_cadence_registry.py --repo owner/repo
    python scripts/gha_cadence_registry.py --repo owner/repo --limit 20 --runs 10
    python scripts/gha_cadence_registry.py --repo owner/repo --sleep 0.5

Flags emitted
-------------
    DECLARED_NEVER_OBSERVED   declared a schedule but has zero recorded runs
    DRIFT_GT_3X               observed median interval >= 3x declared interval
    ONEOFF_DORMANT            every cron is a fixed calendar date (fires once)
    PATH_FILTERED             push/PR trigger with a paths: filter (older SHA ok)
    MANUAL_ONLY               workflow_dispatch only, no automated trigger
    DISABLED                  workflow state is not "active"
    LAST_SUCCESS_STALE        cadence met but the last successful run is old
                              (or there has never been a success) — the case a
                              pure "last run time" dashboard cannot see.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gha_cron import parse_schedule  # noqa: E402

API = "https://api.github.com"

# Triggers that fire without a human clicking "Run workflow".
AUTOMATED_TRIGGERS = {"schedule", "push", "pull_request", "workflow_run", "workflow_call"}


class GitHub:
    """Minimal GitHub REST client (urllib, no third-party deps)."""

    def __init__(self, token: str, repo: str, sleep: float = 0.0) -> None:
        self.token = token
        self.repo = repo
        self.sleep = sleep
        self.calls = 0
        self.rate_remaining: Optional[str] = None

    def get_json(self, path: str, params: Optional[Dict[str, Any]] = None) -> Optional[Any]:
        url = API + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "gha-cadence-registry/1.0",
            },
        )
        for attempt in range(4):
            if self.sleep:
                time.sleep(self.sleep)
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    self.calls += 1
                    self.rate_remaining = resp.headers.get("x-ratelimit-remaining")
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                self.calls += 1
                self.rate_remaining = exc.headers.get("x-ratelimit-remaining")
                if exc.code in (404, 410):
                    return None
                if exc.code in (403, 429):
                    wait = 60
                    reset = exc.headers.get("x-ratelimit-reset")
                    if reset and reset.isdigit():
                        wait = max(5, min(int(reset) - int(time.time()) + 2, 300))
                    if attempt == 3:
                        raise RuntimeError(f"{path}: {exc.code} {exc.reason}")
                    print(f"  [rate-limit] {exc.code} on {path}; sleeping {wait}s", file=sys.stderr)
                    time.sleep(wait)
                    continue
                raise RuntimeError(f"{path}: {exc.code} {exc.reason}")
        raise RuntimeError(f"{path}: exhausted retries")

    def list_workflows(self) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
        """Return (path -> workflow, all workflows) after pagination."""
        by_path: Dict[str, Dict[str, Any]] = {}
        all_wf: List[Dict[str, Any]] = []
        for page in range(1, 50):
            body = self.get_json(f"/repos/{self.repo}/actions/workflows", {"per_page": 100, "page": page})
            if not body:
                break
            batch = body.get("workflows") or []
            all_wf.extend(batch)
            for wf in batch:
                by_path[wf.get("path") or ""] = wf
            if len(batch) < 100:
                break
        return by_path, all_wf

    def fetch_runs(self, workflow_id: int, runs: int) -> List[Dict[str, Any]]:
        body = self.get_json(
            f"/repos/{self.repo}/actions/workflows/{workflow_id}/runs",
            {"per_page": runs},
        )
        if not body:
            return []
        return body.get("workflow_runs") or []


# --------------------------------------------------------------------------- #
# Time helpers
# --------------------------------------------------------------------------- #
def parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def hours_ago(value: Optional[str]) -> Optional[float]:
    dt = parse_iso(value)
    if dt is None:
        return None
    return (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0


def observed_gaps(runs: List[Dict[str, Any]]) -> Tuple[Optional[float], Optional[float]]:
    """(median, max) gap in hours between consecutive run creations, newest first."""
    times = sorted((t for t in (parse_iso(r.get("created_at")) for r in runs) if t), reverse=True)
    gaps = [
        (times[i] - times[i + 1]).total_seconds() / 3600.0
        for i in range(len(times) - 1)
    ]
    if not gaps:
        return None, None
    return statistics.median(gaps), max(gaps)


# --------------------------------------------------------------------------- #
# Registry
# --------------------------------------------------------------------------- #
def build_flags(row: Dict[str, Any]) -> List[str]:
    flags: List[str] = []
    triggers = set(row["triggers"])
    crons = row["crons"]
    run_count = row["run_count"]
    declared = row["declared_hours"]
    median = row["observed_median_hours"]
    last_success_age = row["last_success_age_hours"]

    if row["state"] not in ("active", "unregistered"):
        flags.append("DISABLED")

    if crons and run_count == 0:
        flags.append("DECLARED_NEVER_OBSERVED")

    if row["oneoff"]:
        flags.append("ONEOFF_DORMANT")

    if triggers & AUTOMATED_TRIGGERS == set() and "workflow_dispatch" in triggers:
        flags.append("MANUAL_ONLY")

    if row["paths_filtered"]:
        flags.append("PATH_FILTERED")

    if declared and median is not None and median >= 3.0 * declared:
        flags.append("DRIFT_GT_3X")

    # Cadence met but no recent success: the failure-shaped staleness a "last
    # run time" dashboard cannot see. Only meaningful for ACTIVE scheduled
    # workflows — DISABLED already explains an off workflow, and PATH_FILTERED
    # already explains a dormant push workflow.
    drift_ok = row["drift_ratio"] is None or row["drift_ratio"] < 3.0
    if (
        row["state"] == "active"
        and declared
        and "DECLARED_NEVER_OBSERVED" not in flags
        and drift_ok
    ):
        threshold = max(2.5 * declared, 24.0)
        if last_success_age is None or last_success_age >= threshold:
            flags.append("LAST_SUCCESS_STALE")

    return flags


def register(
    repo: str,
    token: str,
    runs: int,
    limit: Optional[int],
    sleep: float,
    workflows_dir: Path,
) -> Dict[str, Any]:
    gh = GitHub(token, repo, sleep=sleep)

    # 1. Declared side: walk the workflow files on the checked-out ref.
    files = sorted(
        [p for p in workflows_dir.glob("*.yml")] + [p for p in workflows_dir.glob("*.yaml")]
    )
    if limit:
        files = files[:limit]

    print(f"[cadence] parsing {len(files)} workflow files", file=sys.stderr)

    # 2. Observed side: map path -> registered workflow (id / name / state).
    by_path, all_wf = gh.list_workflows()
    print(f"[cadence] API workflows registered: {len(all_wf)} (list calls done)", file=sys.stderr)

    rows: List[Dict[str, Any]] = []
    for p in files:
        rel = ".github/workflows/" + p.name
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        sched = parse_schedule(text)

        wf = by_path.get(rel)
        row: Dict[str, Any] = {
            "workflow": (wf.get("name") if wf else None) or p.stem,
            "path": rel,
            "triggers": sched["triggers"],
            "crons": sched["crons"],
            "declared_hours": sched["declared_hours"],
            "paths_filtered": sched["paths_filtered"],
            "oneoff": sched["oneoff"],
            "state": (wf.get("state") if wf else "unregistered"),
            "run_count": 0,
            "observed_median_hours": None,
            "observed_max_gap_hours": None,
            "last_success_age_hours": None,
            "drift_ratio": None,
            "flags": [],
        }

        if wf is None:
            # Declared on disk but not registered in the API: nothing to observe.
            row["flags"] = build_flags(row)
            rows.append(row)
            continue

        run_list = gh.fetch_runs(int(wf["id"]), runs)
        row["run_count"] = len(run_list)
        row["observed_median_hours"], row["observed_max_gap_hours"] = observed_gaps(run_list)

        success = next((r for r in run_list if r.get("conclusion") == "success"), None)
        if success:
            row["last_success_age_hours"] = hours_ago(success.get("created_at"))

        if row["declared_hours"] and row["observed_median_hours"]:
            row["drift_ratio"] = round(row["observed_median_hours"] / row["declared_hours"], 2)

        row["flags"] = build_flags(row)
        rows.append(row)

        if len(rows) % 50 == 0:
            print(f"[cadence] {len(rows)}/{len(files)} workflows", file=sys.stderr)

    # Round the float fields for stable, readable JSON.
    for r in rows:
        for key in ("declared_hours", "observed_median_hours", "observed_max_gap_hours", "last_success_age_hours"):
            if isinstance(r[key], float):
                r[key] = round(r[key], 3)

    flag_counts: Dict[str, int] = {}
    for r in rows:
        for f in r["flags"]:
            flag_counts[f] = flag_counts.get(f, 0) + 1

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo": repo,
        "ref": "main",
        "runs_fetched_per_workflow": runs,
        "api_calls": gh.calls,
        "rate_remaining": gh.rate_remaining,
        "workflow_count": len(rows),
        "api_registered_workflows": len(all_wf),
        "flag_counts": flag_counts,
        "workflows": rows,
    }
    return result


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def sort_key(row: Dict[str, Any]) -> Tuple[int, float, str]:
    """Sort by drift desc; never-observed schedules go to the very top."""
    if "DECLARED_NEVER_OBSERVED" in row["flags"]:
        return (0, float("inf"), row["workflow"])
    dr = row["drift_ratio"]
    if dr is None:
        return (2, 0.0, row["workflow"])
    return (1, -dr, row["workflow"])


def fmt_hours(v: Optional[float]) -> str:
    if v is None:
        return "—"
    if v >= 168:
        return f"{v / 24:.1f}d"
    if v >= 1:
        return f"{v:.1f}h"
    return f"{v * 60:.0f}m"


def render_markdown(result: Dict[str, Any]) -> str:
    rows = sorted(result["workflows"], key=sort_key)
    lines = [
        "# GitHub Actions cadence registry",
        "",
        f"- generated: `{result['generated_at']}`",
        f"- repo: `{result['repo']}` @ `{result['ref']}`",
        f"- workflows inspected: **{result['workflow_count']}** "
        f"(API-registered: {result['api_registered_workflows']})",
        f"- runs fetched per workflow: {result['runs_fetched_per_workflow']}",
        f"- API calls: **{result['api_calls']}** (rate remaining: {result['rate_remaining']})",
        "",
        "## Drift table (sorted by drift_ratio desc)",
        "",
        "`drift_ratio` = observed median gap / declared interval. **>= 3x is drift.** "
        "`last success` age is the failure-shaped staleness a last-run dashboard misses.",
        "",
        "| workflow | declared | observed median | max gap | last success | drift | flags |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append(
            "| {wf} | {dec} | {med} | {mx} | {succ} | {drift} | {flags} |".format(
                wf=r["workflow"][:48].replace("|", "/"),
                dec=fmt_hours(r["declared_hours"]),
                med=fmt_hours(r["observed_median_hours"]),
                mx=fmt_hours(r["observed_max_gap_hours"]),
                succ=("never" if r["last_success_age_hours"] is None else fmt_hours(r["last_success_age_hours"])),
                drift=(f"{r['drift_ratio']:.2f}x" if r["drift_ratio"] is not None else "—"),
                flags=", ".join(r["flags"]) or "—",
            )
        )
    lines.append("")
    lines.append("## Flag summary")
    lines.append("")
    for f, n in sorted(result["flag_counts"].items()):
        lines.append(f"- **{f}**: {n}")
    lines.append("")

    # Surface the non-drift flags that a drift-only sort would bury: one-off
    # schedules, last-success staleness (failure-shaped), disabled, manual-only.
    flag_priority = ["ONEOFF_DORMANT", "LAST_SUCCESS_STALE", "DECLARED_NEVER_OBSERVED",
                     "DRIFT_GT_3X", "DISABLED", "MANUAL_ONLY", "PATH_FILTERED"]
    def flag_rank(r: Dict[str, Any]) -> Tuple[int, str]:
        for i, f in enumerate(flag_priority):
            if f in r["flags"]:
                return (i, r["workflow"])
        return (len(flag_priority), r["workflow"])
    flagged = sorted([r for r in rows if r["flags"]], key=flag_rank)
    if flagged:
        lines.append("## Flagged workflows (non-drift signals)")
        lines.append("")
        lines.append("| workflow | state | declared | observed median | last success | drift | flags |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for r in flagged:
            lines.append(
                "| {wf} | {st} | {dec} | {med} | {succ} | {drift} | {flags} |".format(
                    wf=r["workflow"][:48].replace("|", "/"),
                    st=r["state"],
                    dec=fmt_hours(r["declared_hours"]),
                    med=fmt_hours(r["observed_median_hours"]),
                    succ=("never" if r["last_success_age_hours"] is None else fmt_hours(r["last_success_age_hours"])),
                    drift=(f"{r['drift_ratio']:.2f}x" if r["drift_ratio"] is not None else "—"),
                    flags=", ".join(r["flags"]),
                )
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="owner/repo")
    ap.add_argument("--runs", type=int, default=10, help="runs to fetch per workflow (default 10)")
    ap.add_argument("--limit", type=int, default=None, help="inspect only the first N workflow files")
    ap.add_argument("--sleep", type=float, default=0.0, help="sleep seconds between API calls")
    ap.add_argument("--dir", default=None, help="workflow directory (default: .github/workflows)")
    ap.add_argument("--out", default="reports", help="output directory")
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("GITHUB_TOKEN or GH_TOKEN is required", file=sys.stderr)
        return 2

    workflows_dir = Path(args.dir) if args.dir else Path(".github/workflows")
    result = register(
        repo=args.repo,
        token=token,
        runs=args.runs,
        limit=args.limit,
        sleep=args.sleep,
        workflows_dir=workflows_dir,
    )

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "gha_cadence.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (out_dir / "gha_cadence.md").write_text(render_markdown(result), encoding="utf-8")

    rows = sorted(result["workflows"], key=sort_key)
    print("\nTOP DRIFT ROWS:")
    for r in rows[:15]:
        print(
            f"  {r['drift_ratio'] if r['drift_ratio'] is not None else '∞':>6}  "
            f"{r['workflow'][:44]:44s}  "
            f"decl={fmt_hours(r['declared_hours']):>6}  "
            f"med={fmt_hours(r['observed_median_hours']):>6}  "
            f"succ={fmt_hours(r['last_success_age_hours']) if r['last_success_age_hours'] is not None else 'never':>6}  "
            f"{','.join(r['flags'])}"
        )
    print(
        f"\nCADENCE workflows={result['workflow_count']} api_calls={result['api_calls']} "
        f"rate_remaining={result['rate_remaining']}"
    )
    print(f"reports written: {out_dir / 'gha_cadence.json'}, {out_dir / 'gha_cadence.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
