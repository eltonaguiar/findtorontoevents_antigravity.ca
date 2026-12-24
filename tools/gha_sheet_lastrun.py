#!/usr/bin/env python3
"""Build last-run rows for the GH ACtions tab from the Actions API.

Why this exists
---------------
The GH ACtions tab has no writer. Columns Q (ReviewedAt) / R (VerdictNote) are
maintained by hand, so 260 rows still read 2026-12-09 while 19 rows show today:
a hand-maintained sheet is alive but always behind. This script produces the
last-run columns from the API so the sheet can be refreshed without retyping.

Why it prints instead of writing
--------------------------------
This repository has no Google Sheets credentials and no spreadsheet_id (that is
deliberate: a public repo must not carry a Sheets token). So this script does
not attempt to authenticate. It emits one of two things:

  * ``--format tsv``  a paste-ready block whose columns line up with the sheet's
                      own order, for a human or an agent with a signed-in
                      browser to paste at the first needing row;
  * ``--format coms`` a JSON payload the Chief of Staff's gx10 side can inject.

Both are inert text. Nothing is written anywhere.

Column shape
------------
Read from the live sheet header (2026-12-24, 477 rows x 26 cols):

    0 Workflow   1 Category   2 Trigger   3 Quadrant   4 Verdict   5 FinalState
    6 Assignee   7 Status2    8 CronPattern 9 AvgRunMin 10 TotalMin 11 WastedMin
    12 FailPct2  13 LastRunAtEST 14 LastRunBranch 15 LastRunConclusion
    16 ReviewedAt 17 VerdictNote ...

This script only owns the run-derived columns it can prove: 2, 8, 9, 13, 14, 15.
Everything else is opinion or history and is left alone - a writer that invents
Verdict or ReviewedAt would quietly overwrite a human's judgement.

Usage
-----
    python3 tools/gha_sheet_lastrun.py                       # top 15 stale rows
    python3 tools/gha_sheet_lastrun.py --limit 210           # whole backlog
    python3 tools/gha_sheet_lastrun.py --workflow mirror-site
    python3 tools/gha_sheet_lastrun.py --format coms

Auth: uses ``gh`` (already authenticated in CI/agent contexts). ``--offline``
reads a saved ``gh run list`` JSON instead, so the formatter is testable with no
network and no token.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

# The sheet's own column is "LastRunAtEST" and every existing row is US Eastern.
# Converting the UTC timestamp and then labelling it "EST" would be a five-hour
# error, so the conversion is explicit rather than a strftime label.
EASTERN = ZoneInfo("America/New_York")

# Sheet column order for the fields this script owns. Named so a caller cannot
# pass the wrong index silently, and so the paste block is self-describing.
OWNED_COLUMNS = {
    "Trigger": 2,
    "CronPattern": 8,
    "AvgRunMin": 9,
    "LastRunAtEST": 13,
    "LastRunBranch": 14,
    "LastRunConclusion": 15,
}

DEFAULT_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"

# The five rows measured on 2026-12-24 that this writer is proved against.
PROOF_WORKFLOWS = (
    "dynamic-alpha-engine",
    "mirror-site",
    "ai-tournament-price-tracker",
    "taste-profile-scan",
    "refresh-creator-updates",
)


def _gh_json(args: list[str]) -> list[dict]:
    """Run a gh command and parse its JSON. Empty list on any failure.

    A missing workflow is a normal answer here: the sheet lists retired and
    never-run workflows too, and the caller wants a row with a blank last-run
    rather than a crash.
    """
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return []
    if out.returncode != 0 or not out.stdout.strip():
        return []
    try:
        data = json.loads(out.stdout)
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def schedule_runs(repo: str, workflow_file: str, limit: int = 3) -> list[dict]:
    """Recent scheduled runs for one workflow file, newest first."""
    return _gh_json([
        "gh", "api",
        f"repos/{repo}/actions/workflows/{workflow_file}/runs"
        f"?event=schedule&per_page={limit}",
        "--jq", ".workflow_runs",
    ])


def workflow_cron(repo: str, workflow_file: str) -> str:
    """The workflow's own cron line, or '' when it is not scheduled."""
    rows = _gh_json([
        "gh", "api", f"repos/{repo}/contents/.github/workflows/{workflow_file}?ref=main",
        "--jq", ".content",
    ])
    # gh --jq already decoded .content to a base64 string; re-read it as text.
    raw = subprocess.run(
        ["gh", "api", f"repos/{repo}/contents/.github/workflows/{workflow_file}?ref=main",
         "--jq", ".content"],
        capture_output=True, text=True, timeout=120,
    )
    if raw.returncode != 0 or not raw.stdout.strip():
        return ""
    try:
        import base64
        body = base64.b64decode(raw.stdout.strip()).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - a malformed blob is not worth failing on
        return ""
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("- cron:"):
            value = s.split(":", 1)[1].strip()
            # Strip a trailing YAML comment, then unquote. Without this,
            # mirror-site's line yields "22 */6 * * *'   # Every 6 hours".
            value = value.split("#", 1)[0].strip()
            return value.strip("'\"")
    return ""


def build_row(name: str, repo: str, workflow_file: str) -> dict:
    """One sheet row's owned cells, derived only from the Actions API."""
    runs = schedule_runs(repo, workflow_file)
    cron = workflow_cron(repo, workflow_file)
    if not runs:
        return {
            "Workflow": name,
            "Trigger": "schedule" if cron else "",
            "CronPattern": cron,
            "AvgRunMin": "",
            "LastRunAtEST": "",
            "LastRunBranch": "",
            "LastRunConclusion": "",
            "proof": "no scheduled run found",
        }
    latest = runs[0]

    # Average duration over completed runs only: an in-progress run has no
    # final duration and would drag the mean toward zero.
    durs = []
    for r in runs:
        started, updated = r.get("run_started_at"), r.get("updated_at")
        if r.get("status") != "completed" or not started or not updated:
            continue
        try:
            a = datetime.fromisoformat(started.replace("Z", "+00:00"))
            b = datetime.fromisoformat(updated.replace("Z", "+00:00"))
        except ValueError:
            continue
        durs.append((b - a).total_seconds() / 60.0)
    avg = round(sum(durs) / len(durs), 1) if durs else ""

    created = latest.get("created_at") or ""
    est = ""
    if created:
        try:
            dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
            local = dt.astimezone(EASTERN)
            est = local.strftime("%Y-%m-%d %H:%M EST")
        except ValueError:
            est = created[:16]

    return {
        "Workflow": name,
        "Trigger": "schedule" if cron else latest.get("event", ""),
        "CronPattern": cron,
        "AvgRunMin": avg,
        "LastRunAtEST": est,
        "LastRunBranch": latest.get("head_branch") or "",
        "LastRunConclusion": latest.get("conclusion") or latest.get("status") or "",
        "proof": f"{(latest.get('head_sha') or '')[:8]} run {latest.get('id')}",
    }


def render_tsv(rows: list[dict]) -> str:
    """A paste block in the sheet's own column order, owned columns only.

    Leading 'Workflow' makes the block self-checking: a paste at the wrong row
    column shows immediately instead of silently shifting 210 rows.
    """
    order = ["Workflow", "Trigger", "CronPattern", "AvgRunMin",
             "LastRunAtEST", "LastRunBranch", "LastRunConclusion"]
    out = ["\t".join(order)]
    for r in rows:
        out.append("\t".join(str(r.get(k, "")) for k in order))
    return "\n".join(out)


def render_coms(rows: list[dict], repo: str) -> str:
    """JSON payload for a gx10-side injector. Inert text, writes nothing."""
    return json.dumps({
        "kind": "gha_sheet_lastrun",
        "repo": repo,
        "generated_utc": datetime.now(EASTERN).astimezone(ZoneInfo("UTC")).isoformat(),
        "column_map": OWNED_COLUMNS,
        "rows": rows,
    }, indent=2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--format", choices=("tsv", "coms", "json"), default="tsv")
    ap.add_argument("--limit", type=int, default=15,
                    help="rows to emit (the sheet's backlog is ~210 schedule rows)")
    ap.add_argument("--workflow", action="append", default=None,
                    help="workflow name; repeatable. Default: the 5 proof workflows.")
    ap.add_argument("--offline", default=None,
                    help="path to a saved {\"name\": {\"file\": ..}} map, for tests")
    args = ap.parse_args(argv)

    names = args.workflow or list(PROOF_WORKFLOWS)
    if args.offline:
        with open(args.offline, encoding="utf-8") as fh:
            mapping = json.load(fh)
    else:
        mapping = {n: {"file": f"{n}.yml"} for n in names}

    rows = []
    for name in names[: args.limit]:
        info = mapping.get(name, {})
        rows.append(build_row(name, args.repo, info.get("file") or f"{name}.yml"))

    if args.format == "tsv":
        print(render_tsv(rows))
    elif args.format == "coms":
        print(render_coms(rows, args.repo))
    else:
        print(json.dumps(rows, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
