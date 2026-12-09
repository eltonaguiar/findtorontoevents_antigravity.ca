#!/usr/bin/env python3
"""Rebuild the GHACTIONS tracker index (INDEX.json + INDEX.md) from its sources.

The tracker at <tracker>/GHACTIONS/<owner>/<repo>/ keeps one
`WORKFLOWS/<slug>/meta.json` per workflow and derives `INDEX.json` / `INDEX.md`
from them (`derived_from: WORKFLOWS/*/meta.json`). Nobody had regenerated the
derived pair, so it drifted: `meta-strategy`'s meta already said GREEN_VERIFIED
while INDEX.json still said RED, and INDEX.md still listed workflows as RED whose
last three runs were green.

This tool does two things, in this order:

  1. `--refresh` re-verifies the workflows whose verdict is not GREEN_VERIFIED
     (plus scheduled ones with no run inside the staleness window) against the
     live Actions API, and writes the corrected verdict back into meta.json.
  2. It then regenerates INDEX.json and INDEX.md from *all* meta files.

The verdict logic follows DESIGN.md §4, including the rule that is easiest to get
wrong:

    Never claim GREEN_VERIFIED from a run conclusion alone.

so a green run is only promoted when the run shows a *side effect* -- a step that
commits/pushes, uploads an artifact, deploys (FTP/S3), or writes to a DB. A green
run whose steps only echo stays SILENT_FAILURE.

Usage:
    python tools/gha_index_rebuild.py --tracker <dir> [--refresh] [--limit N]
                                      [--dry-run] [--stale-hours 24]

Exit codes: 0 ok, 1 usage/IO error, 2 --dry-run with pending changes.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

VERDICT_ORDER = [
    "RED",
    "SILENT_FAILURE",
    "SKIPPED",
    "UNVERIFIABLE",
    "STALE",
    "NEVER_RAN",
    "COST_DEFECT",
    "BY_DESIGN",
    "GREEN_VERIFIED",
]
CATEGORY_ORDER = ["scheduled", "main", "dispatch", "residue", "external"]

# A step name matching this proves the job mutated something observable.
SIDE_EFFECT_RE = re.compile(
    r"(^|\b)(commit and push|commit results|commit updated|push to|upload|deploy|ftp|sftp|"
    r"rsync|publish|sync |write |insert|mysql|sql|snapshot|export|record|store)",
    re.IGNORECASE,
)
# Read plumbing. These match the mutation words by accident -- "Fetch base + head
# commits" and "Checkout (shallow -- this repo has 371k commits)" both contain
# "commit" while doing nothing. Never count them as evidence.
READ_PLUMBING_RE = re.compile(
    r"checkout|fetch|clone|set \?up|setup|install|pip install|cache|download|restore|"
    r"upload-artifact@|configure|list |print",
    re.IGNORECASE,
)
# A guard/scan whose output *is* the verdict has no artifact to show; its own
# verification step is the side effect.
VERIFY_RE = re.compile(
    r"guard|check|lint|scan|audit|verify|gate|policy|validate|test|diff|grep",
    re.IGNORECASE,
)


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def gh_json(args: list[str]) -> object:
    """Run gh and parse JSON; return {} on any failure (never raise)."""
    try:
        p = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=120)
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return {}
    if p.returncode != 0:
        return {}
    try:
        return json.loads(p.stdout or "{}")
    except json.JSONDecodeError:
        return {}


def parse_ts(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def workflow_crons(repo_root: Path | None, path: str | None) -> list[str]:
    """Read the cron expressions from the workflow file itself.

    `meta.json` stores `crons` as an integer COUNT (e.g. 2), not the expressions,
    so the interval cannot be inferred from the tracker alone.
    """
    if not repo_root or not path:
        return []
    fp = repo_root / path
    try:
        text = fp.read_text(errors="replace")
    except OSError:
        return []
    return re.findall(r"cron:\s*[\"']([^\"']+)[\"']", text)


def infer_interval_hours(crons: list[str]) -> float | None:
    """Rough interval from the first cron: handles */N and fixed-hour forms."""
    if not crons:
        return None
    fields = crons[0].split()
    if len(fields) != 5:
        return None
    minute, hour, dom, _mon, dow = fields

    # Month/day fields come FIRST: `34 6 15 * *` is monthly and `35 12 * * 6` is
    # weekly. Treating every fixed-hour cron as daily marked backup-verify STALE at
    # 313h when its interval is ~720h -- the exact false positive this rebuild is
    # supposed to avoid.
    if dow != "*" or dom != "*":
        if dow != "*" and dom == "*":
            return 168.0  # weekly
        if dom != "*":
            return 720.0  # monthly (approx)
        return 168.0
    # every N hours
    if hour.startswith("*/"):
        try:
            return float(hour[2:])
        except ValueError:
            return None
    # fixed hour(s): daily or rarer
    if hour.isdigit():
        return 24.0
    # every N minutes
    if minute.startswith("*/"):
        try:
            return float(minute[2:]) / 60.0
        except ValueError:
            return None
    if minute.isdigit() and hour == "*":
        return 1.0
    return None


def run_steps(run_id: int) -> tuple[list[dict], str]:
    """Return all steps of a run plus the failing step name ('' if none)."""
    data = gh_json(["api", f"repos/{{repo}}/actions/runs/{run_id}/jobs".replace("{repo}", REPO)])
    steps: list[dict] = []
    failing = ""
    if not isinstance(data, dict):
        return steps, failing
    for job in data.get("jobs", []) or []:
        for s in job.get("steps", []) or []:
            steps.append(s)
            if s.get("conclusion") == "failure" and not failing:
                failing = s.get("name") or ""
    return steps, failing


def has_side_effect(steps: list[dict]) -> tuple[bool, str]:
    """Design §4: artifact upload, commit/push, deploy, DB write, or a real log body."""
    for s in steps:
        name = (s.get("name") or "")
        if s.get("conclusion") not in ("success", None):
            continue
        if READ_PLUMBING_RE.search(name):
            continue
        if SIDE_EFFECT_RE.search(name):
            return True, name
    # Second pass: no mutation step, but the workflow is a guard/scan whose own
    # verification step is the deliverable.
    for s in steps:
        name = (s.get("name") or "")
        if s.get("conclusion") not in ("success", None):
            continue
        if READ_PLUMBING_RE.search(name):
            continue
        if VERIFY_RE.search(name):
            return True, name
    return False, ""


# Verdicts that encode something other than liveness. They are orthogonal to
# "did the last run pass", so a refresh must never overwrite them with GREEN.
STICKY_VERDICTS = {"COST_DEFECT", "BY_DESIGN"}


def evaluate(meta: dict, stale_hours: float,
             repo_root: Path | None = None) -> tuple[str, str, dict]:
    """Return (verdict, note, last_completed_run) for one workflow per DESIGN §4."""
    path = meta.get("path") or f".github/workflows/{meta.get('file')}"

    # Never downgrade things that cannot run on their own.
    triggers = meta.get("triggers") or []
    if triggers == ["workflow_call"]:
        return "BY_DESIGN", "workflow_call only -- never runs standalone", meta.get("last_completed_run") or {}
    if str(path).endswith(".disabled"):
        prior = meta.get("verdict") or "BY_DESIGN"
        return prior, "file is .disabled on main; verdict unchanged", meta.get("last_completed_run") or {}

    # Branch scope: a scheduled workflow "lives" on main, so its verdict must come
    # from main runs (that is the #1664 census fix -- a red PR-branch run must not
    # condemn a green scheduled workflow). A push/PR guard has no deploying branch:
    # db-password-leak-guard runs ONLY on feature branches, so filtering it to main
    # returned [] and made a workflow with 590 runs look like it had none.
    cmd = [
        "run",
        "list",
        "--workflow",
        path,
        "--limit",
        "5",
        "--json",
        "databaseId,conclusion,createdAt,event,headBranch",
    ]
    if "schedule" in triggers:
        cmd += ["--branch", "main"]
    runs = gh_json(cmd)
    # A query that did not answer must not produce a write of any kind. Returning
    # the prior verdict here used to overwrite the existing verdict_note with
    # "run-list query failed" for 31 workflows when gh hit its rate limit.
    if not isinstance(runs, list):
        return None, "run-list query failed (rate limit or bad path)", {}
    if not runs:
        # A workflow with hundreds of real runs returned an empty list here
        # (db-password-leak-guard, before the branch-scope fix), so an empty answer
        # is not proof of "never ran".
        return None, "no runs returned by the API query", {}

    # DESIGN §4 says "latest COMPLETED run". runs[0] can be in-flight (conclusion
    # null), and reporting that as "no terminal conclusion" left two workflows RED
    # for hours after three straight successes on main (clear-channel-command,
    # torontoevent-deploy-live-monitor).
    TERMINAL = {"success", "failure", "skipped", "cancelled"}
    completed_runs = [r for r in runs if (r.get("conclusion") or "") in TERMINAL]
    if not completed_runs:
        return None, f"no completed run among the last {len(runs)} (all in flight)", {}
    latest = completed_runs[0]
    conclusion = latest.get("conclusion") or ""
    last = {
        "id": latest.get("databaseId"),
        "conclusion": conclusion or "in_progress",
        "at": latest.get("createdAt"),
        "branch": latest.get("headBranch") or "main",
    }

    if conclusion == "failure":
        steps, failing = run_steps(int(latest["databaseId"]))
        return "RED", f"run {latest['databaseId']} failed at step: {failing or 'unknown'}", last

    if conclusion == "skipped":
        return "SKIPPED", f"run {latest['databaseId']} skipped (gated trigger)", last

    if conclusion == "cancelled":
        # DESIGN §4 has no CANCELLED verdict. Do not invent one and do not
        # promote: keep the prior verdict, but record why.
        prior = meta.get("verdict") or "GREEN_VERIFIED"
        return prior, f"latest completed run {latest['databaseId']} was cancelled; verdict unchanged", last

    if conclusion == "success":
        # Guard against promoting on one lucky success: require the completed runs
        # in this window to be clean. DESIGN.md §4 only says "latest completed run
        # success", but ci-tests is 60% failures with occasional 4-hourly greens --
        # promoting it would repeat the exact "green-ish" error §4 warns about.
        completed = [r.get("conclusion") for r in completed_runs
                     if r.get("conclusion") in ("success", "failure")]
        if "failure" in completed:
            prior = meta.get("verdict") or "RED"
            nfail = completed.count("failure")
            return (
                prior,
                f"latest run {latest['databaseId']} succeeded but {nfail} of the last "
                f"{len(completed)} completed runs failed; not promoted",
                last,
            )
        steps, _ = run_steps(int(latest["databaseId"]))
        ok, proof = has_side_effect(steps)
        if ok:
            return (
                "GREEN_VERIFIED",
                f"run {latest['databaseId']} success; side effect: step '{proof}'",
                last,
            )
        # green but nothing observable happened
        hours = None
        interval = infer_interval_hours(workflow_crons(repo_root, meta.get("path")))
        at = parse_ts(latest.get("createdAt"))
        if at:
            hours = (now_utc() - at).total_seconds() / 3600
        if hours is not None and hours > stale_hours and interval is not None:
            return (
                "STALE",
                f"no run in {hours:.1f}h (interval ~{interval:g}h) for run {latest['databaseId']}",
                last,
            )
        # DESIGN §4 requires a log line + line number to assert SILENT_FAILURE, and
        # this tool does not read logs. Do not downgrade on absence of evidence:
        # keep the prior verdict and record what was observed.
        prior = meta.get("verdict") or "GREEN_VERIFIED"
        return (
            prior,
            f"run {latest['databaseId']} is green but no side-effect step was identified; "
            "verdict unchanged (SILENT_FAILURE needs log evidence)",
            last,
        )

    prior = meta.get("verdict") or "GREEN_VERIFIED"
    return prior, f"run {latest.get('databaseId')} has no terminal conclusion yet", last


def is_stale(meta: dict, stale_hours: float, repo_root: Path | None = None) -> bool:
    if "schedule" not in (meta.get("triggers") or []):
        return False
    last = (meta.get("last_completed_run") or {}).get("at")
    at = parse_ts(last)
    if not at:
        return True
    hours = (now_utc() - at).total_seconds() / 3600
    interval = infer_interval_hours(workflow_crons(repo_root, meta.get("path")))
    threshold = stale_hours
    if interval:
        threshold = max(2 * interval, stale_hours)
    return hours > threshold


def rebuild(tracker: Path, refresh: bool, limit: int | None, stale_hours: float,
            dry_run: bool, repo_root: Path | None = None) -> int:
    wf_root = tracker / "WORKFLOWS"
    if not wf_root.is_dir():
        print(f"error: {wf_root} is not a directory", file=sys.stderr)
        return 1

    metas: list[tuple[Path, dict]] = []
    for d in sorted(wf_root.iterdir()):
        mp = d / "meta.json"
        if not mp.is_file():
            continue
        try:
            metas.append((mp, json.loads(mp.read_text())))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"warning: skipping {mp}: {exc}", file=sys.stderr)

    changes: list[tuple[str, str, str, str]] = []

    if refresh:
        # Non-green first: those are the labels the board ranks as work, and the
        # whole point of a refresh is to clear or confirm them.
        non_green = [(mp, m) for mp, m in metas if m.get("verdict") != "GREEN_VERIFIED"]
        stale = [
            (mp, m)
            for mp, m in metas
            if m.get("verdict") == "GREEN_VERIFIED" and is_stale(m, stale_hours, repo_root)
        ]
        targets = non_green + stale
        if limit is not None:
            targets = targets[:limit]
        print(f"refresh: {len(targets)} workflow(s) need live re-verification")
        for mp, meta in targets:
            slug = meta.get("slug") or mp.parent.name
            old = meta.get("verdict") or "?"
            try:
                verdict, note, last = evaluate(meta, stale_hours, repo_root)
            except Exception as exc:  # never let one workflow kill the rebuild
                print(f"  {slug}: evaluate failed ({exc}); unchanged", file=sys.stderr)
                continue
            if verdict is None:
                # Do not touch meta on an unanswered query: writing a "failed"
                # note destroys the previous evidence note.
                print(f"  {slug}: skipped -- {note}", file=sys.stderr)
                continue
            if last:
                meta["last_completed_run"] = last
            if old in STICKY_VERDICTS and verdict != old:
                # keep the cost/design flag, record what the live check saw
                note = f"{old} retained; live check: {note}"
                verdict = old
            if verdict != old or note != (meta.get("verdict_note") or ""):
                changes.append((slug, old, verdict, note))
                print(f"  {slug}: {old} -> {verdict}  ({note})")
            meta["verdict"] = verdict
            meta["verdict_note"] = note
            meta["reviewed_at"] = now_utc().strftime("%Y-%m-%d")
            if not dry_run:
                mp.write_text(json.dumps(meta, indent=1) + "\n")

    # ---- derive INDEX.json ----
    workflows = []
    for _mp, m in metas:
        workflows.append(
            {
                "slug": m.get("slug"),
                "file": m.get("file"),
                "path": m.get("path"),
                "category": m.get("category"),
                "shard": m.get("shard"),
                "triggers": m.get("triggers") or [],
                "crons": m.get("crons"),
                "verdict": m.get("verdict"),
                "claimed_by": m.get("claimed_by"),
                "reviewed_at": m.get("reviewed_at"),
                "last_completed_run": m.get("last_completed_run"),
                "cost": m.get("cost"),
                "verdict_note": m.get("verdict_note") or "",
            }
        )

    index = json.loads((tracker / "INDEX.json").read_text()) if (tracker / "INDEX.json").is_file() else {}
    verdict_counts: dict[str, int] = {}
    cat_counts: dict[str, int] = {}
    minutes = wasted = 0.0
    with_cost = 0
    for w in workflows:
        verdict_counts[w["verdict"]] = verdict_counts.get(w["verdict"], 0) + 1
        cat_counts[w["category"]] = cat_counts.get(w["category"], 0) + 1
        cost = w.get("cost") or {}
        if cost.get("minutes") is not None:
            with_cost += 1
            minutes += float(cost.get("minutes") or 0)
            wasted += float(cost.get("wasted_minutes") or 0)

    index.update(
        {
            "schema": "gha-index/v1",
            "repo": index.get("repo") or "",
            "repo_url": index.get("repo_url") or "",
            "derived_from": "WORKFLOWS/*/meta.json",
            "counts": cat_counts,
            "verdicts": dict(sorted(verdict_counts.items())),
            "cost_totals": {
                "minutes": minutes,
                "wasted_minutes": wasted,
                "workflows_with_cost": with_cost,
            },
            "rebuilt_at": now_utc().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "workflows": workflows,
        }
    )

    # ---- derive INDEX.md ----
    lines = [
        f"# {index.get('repo') or 'workflow index'} - workflow index",
        "",
        f"Source: {index.get('repo_url') or ''}".rstrip(),
        f"Derived from `WORKFLOWS/*/meta.json` | {len(workflows)} workflows | rebuilt "
        f"{index['rebuilt_at']}",
        "",
        "Verdicts: " + ", ".join(f"{k}={v}" for k, v in sorted(verdict_counts.items())),
        "",
        f"Cost (usage export): **{minutes:,.0f} minutes**, **{wasted:,.0f} wasted on failures**, "
        f"{with_cost} workflows with cost data.",
        "",
        "Ordering inside a category is a work queue: RED -> SILENT_FAILURE -> COST_DEFECT -> "
        "STALE -> NEVER_RAN -> the rest. Claim the slug in `CLAIMS/` before spending API quota.",
        "",
    ]
    for cat in CATEGORY_ORDER:
        rows = [w for w in workflows if w["category"] == cat]
        if not rows:
            continue
        rows.sort(key=lambda w: (VERDICT_ORDER.index(w["verdict"]) if w["verdict"] in VERDICT_ORDER else 99,
                                 w["slug"] or ""))
        lines += [
            f"## {cat} ({len(rows)})",
            "",
            "| verdict | workflow | shard | minutes | wasted | last run | claim |",
            "|---|---|---|---|---|---|---|",
        ]
        for w in rows:
            cost = w.get("cost") or {}
            mins = f"{cost['minutes']:,.0f}" if cost.get("minutes") is not None else "-"
            wast = f"{cost['wasted_minutes']:,.0f}" if cost.get("wasted_minutes") else "-"
            run = (w.get("last_completed_run") or {}).get("id") or "-"
            lines.append(
                f"| {w['verdict']} | `{w['slug']}` | {w.get('shard')} | {mins} | {wast} | {run} | "
                f"{w.get('claimed_by') or '-'} |"
            )
        lines.append("")

    if dry_run:
        print(f"\n[dry-run] {len(changes)} verdict change(s); index not written")
        for slug, old, new, note in changes:
            print(f"  {slug}: {old} -> {new}")
        return 2 if changes else 0

    (tracker / "INDEX.json").write_text(json.dumps(index, indent=1) + "\n")
    (tracker / "INDEX.md").write_text("\n".join(lines) + "\n")
    print(
        f"\nwrote INDEX.json + INDEX.md: {len(workflows)} workflows, "
        f"{len(changes)} verdict change(s)"
    )
    return 0


REPO = "eltonaguiar/findtorontoevents_antigravity.ca"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tracker", required=True, help="GHACTIONS/<owner>/<repo> directory")
    ap.add_argument("--refresh", action="store_true",
                    help="re-verify non-green / stale workflows against the live API")
    ap.add_argument("--limit", type=int, default=None, help="cap the number of live checks")
    ap.add_argument("--stale-hours", type=float, default=24.0,
                    help="staleness floor in hours (2x cron interval wins when larger)")
    ap.add_argument("--dry-run", action="store_true", help="print changes, write nothing")
    ap.add_argument("--repo-root", default=None,
                    help="local checkout, used to read cron expressions (meta.json only stores a count)")
    args = ap.parse_args(argv)
    return rebuild(Path(args.tracker), args.refresh, args.limit, args.stale_hours,
                   args.dry_run, Path(args.repo_root) if args.repo_root else None)


if __name__ == "__main__":
    sys.exit(main())
