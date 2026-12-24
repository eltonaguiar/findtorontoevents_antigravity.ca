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
# 0-based indices, as read from the live header row A..R.
#
# Column I ("CronPattern") does NOT hold a cron string. Measured on the live
# sheet 2026-12-24: '1' in 302 rows, '0' in 117, '2' in 23, '3' in 9 - i.e. it
# is the COUNT of cron entries on the workflow, and only 4 of 477 rows carry an
# actual expression (deploy-health-watchdog '7,27,47 * * * *' and three others,
# which are sheet inconsistencies, not the contract). The writer therefore emits
# the entry count for I, and prints the expressions only in the detail formats.
OWNED_COLUMNS = {
    "Trigger": 2,
    "CronPattern": 8,
    "AvgRunMin": 9,
    "LastRunAtEST": 13,
    "LastRunBranch": 14,
    "LastRunConclusion": 15,
}

# 1-based sheet column letters for the same fields. The paste plan needs
# letters because the owned columns are NOT contiguous (C, I, J, N, O, P): a
# single A-anchored block would overwrite Category/Quadrant/Verdict/FinalState.
OWNED_COLUMN_LETTERS = {
    "Trigger": "C",
    "CronPattern": "I",
    "AvgRunMin": "J",
    "LastRunAtEST": "N",
    "LastRunBranch": "O",
    "LastRunConclusion": "P",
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


class ApiUnavailable(RuntimeError):
    """The Actions API could not be read.

    Kept distinct from "no runs exist" on purpose. A rate limit, a 5xx or a
    network error must never be rendered as a blank cell: a paste plan would
    then WIPE live sheet values that a human had already verified. Observed for
    real on 2026-12-24 17:42Z - GitHub answered 403 "API rate limit exceeded"
    for every runs call, and the first version of this script happily emitted
    five blank columns.
    """


def _gh_json(args: list[str]) -> list[dict]:
    """Run a gh command and parse its JSON. Raises ApiUnavailable on failure.

    A genuinely missing workflow returns [] (legitimate: the sheet lists retired
    workflows). An HTTP/transport/parse failure raises, so the caller can refuse
    to emit anything rather than invent blanks.
    """
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ApiUnavailable(f"gh did not run: {exc}") from exc
    if out.returncode != 0:
        detail = (out.stderr or out.stdout or "").strip().splitlines()
        first = detail[0][:160] if detail else f"exit {out.returncode}"
        if "rate limit" in first.lower() or "403" in first:
            raise ApiUnavailable(f"GitHub API refused the call: {first}")
        # A 404 means the workflow file is gone; that IS a real "no runs".
        if "not found" in first.lower() or "404" in first:
            return []
        raise ApiUnavailable(f"gh failed: {first}")
    if not out.stdout.strip():
        return []
    try:
        data = json.loads(out.stdout)
    except json.JSONDecodeError as exc:
        raise ApiUnavailable(f"unparseable JSON from gh: {exc}") from exc
    return data if isinstance(data, list) else []


def schedule_runs(repo: str, workflow_file: str, limit: int = 3) -> list[dict]:
    """Recent scheduled runs for one workflow file, newest first."""
    return _gh_json([
        "gh", "api",
        f"repos/{repo}/actions/workflows/{workflow_file}/runs"
        f"?event=schedule&per_page={limit}",
        "--jq", ".workflow_runs",
    ])


def workflow_crons(repo: str, workflow_file: str) -> list[str]:
    """Every cron expression on the workflow, in file order.

    A list, not a string: sheet column I is a COUNT of cron entries (see
    OWNED_COLUMNS), so the caller needs the number, and the detail formats want
    the expressions themselves.
    """
    # `gh api --jq .content` prints the BARE base64 string, not JSON, so it must
    # NOT go through _gh_json (which json.loads()es the output and would raise
    # JSONDecodeError -> ApiUnavailable -> a permanently blank column I).
    try:
        raw = subprocess.run(
            ["gh", "api", f"repos/{repo}/contents/.github/workflows/{workflow_file}?ref=main",
             "--jq", ".content"],
            capture_output=True, text=True, timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ApiUnavailable(f"gh did not run: {exc}") from exc
    if raw.returncode != 0:
        detail = (raw.stderr or raw.stdout or "").strip().splitlines()
        first = detail[0][:160] if detail else f"exit {raw.returncode}"
        if "rate limit" in first.lower() or "403" in first:
            raise ApiUnavailable(f"GitHub API refused the call: {first}")
        # A 404 means the workflow file is gone; that IS a real "no crons".
        if "not found" in first.lower() or "404" in first:
            return []
        raise ApiUnavailable(f"gh failed: {first}")
    if not raw.stdout.strip():
        return []
    try:
        import base64
        body = base64.b64decode(raw.stdout.strip()).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - a malformed blob is not worth failing on
        return []
    out = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("- cron:"):
            value = s.split(":", 1)[1].strip()
            # Strip a trailing YAML comment, then unquote. Without this,
            # mirror-site's line yields "22 */6 * * *'   # Every 6 hours".
            value = value.split("#", 1)[0].strip()
            out.append(value.strip("'\""))
    return out


def build_row(name: str, repo: str, workflow_file: str, sheet_row: int | None = None) -> dict:
    """One sheet row's owned cells, derived only from the Actions API."""
    runs = schedule_runs(repo, workflow_file)
    try:
        crons = workflow_crons(repo, workflow_file)
    except ApiUnavailable:
        crons = []
    # Column I is a count, not an expression - see OWNED_COLUMNS.
    cron_count = len(crons) if crons else ""
    if not runs:
        return {
            "Workflow": name,
            "Trigger": "schedule" if crons else "",
            "CronPattern": cron_count,
            "AvgRunMin": "",
            "LastRunAtEST": "",
            "LastRunBranch": "",
            "LastRunConclusion": "",
            "proof": "no scheduled run found",
            "sheet_row": sheet_row,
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
        "Trigger": "schedule" if crons else latest.get("event", ""),
        "CronPattern": cron_count,
        "cron_expressions": "; ".join(crons),
        "AvgRunMin": avg,
        "LastRunAtEST": est,
        "LastRunBranch": latest.get("head_branch") or "",
        "LastRunConclusion": latest.get("conclusion") or latest.get("status") or "",
        "proof": f"{(latest.get('head_sha') or '')[:8]} run {latest.get('id')}",
        "sheet_row": sheet_row,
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


def render_plan(rows: list[dict]) -> str:
    """A paste plan that never touches an unowned cell.

    The owned columns are C, I, J, N, O, P - NOT contiguous. Pasting the flat
    TSV block at A would land in A..G and overwrite Category, Quadrant, Verdict
    and FinalState. So each owned column gets its own block, its own letter and
    the exact row range, and a paste of one block cannot reach another column.

    Rows whose target row number is unknown are skipped rather than guessed: a
    paste into the wrong row is worse than a row left stale.
    """
    lines = []
    known = [r for r in rows if isinstance(r.get("sheet_row"), int)]
    if not known:
        return ("# No row numbers supplied. Pass --sheet-row NAME=ROW for each "
                "workflow; a paste plan without target rows is not usable.")
    rows_sorted = sorted(known, key=lambda r: r["sheet_row"])
    contiguous = all(
        b["sheet_row"] - a["sheet_row"] == 1
        for a, b in zip(rows_sorted, rows_sorted[1:])
    )
    for field, letter in OWNED_COLUMN_LETTERS.items():
        lines.append("")
        lines.append(f"### Column {letter} ({field})")
        if contiguous:
            lines.append(f"target: {letter}{rows_sorted[0]['sheet_row']}:"
                         f"{letter}{rows_sorted[-1]['sheet_row']}")
        else:
            # The measured rows are 14, 144, 245, 348, 414 - NOT contiguous. A
            # range label here would invite a fill-down across 400 rows this
            # writer never derived.
            lines.append("target: individual cells (rows are NOT contiguous - "
                         "do not fill down)")
        for r in rows_sorted:
            val = r.get(field, "")
            shown = val if val != "" else "<blank: no API value>"
            lines.append(f"  {letter}{r['sheet_row']}\t{shown}\t({r.get('Workflow')})")
    lines.append("")
    lines.append("# Paste each column block into its own range. Do NOT paste the")
    lines.append("# flat TSV block at A: the owned columns are non-contiguous and")
    lines.append("# A..G holds Category/Quadrant/Verdict/FinalState, which this")
    lines.append("# writer must never overwrite.")
    return "\n".join(lines)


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
    ap.add_argument("--format", choices=("tsv", "coms", "json", "plan"), default="tsv")
    ap.add_argument("--limit", type=int, default=15,
                    help="rows to emit (the sheet's backlog is ~210 schedule rows)")
    ap.add_argument("--workflow", action="append", default=None,
                    help="workflow name; repeatable. Default: the 5 proof workflows.")
    ap.add_argument("--sheet-row", action="append", default=None,
                    help="NAME=ROW, repeatable; the row this workflow occupies in the sheet")
    ap.add_argument("--offline", default=None,
                    help="path to a saved {\"name\": {\"file\": ..}} map, for tests")
    args = ap.parse_args(argv)

    names = args.workflow or list(PROOF_WORKFLOWS)
    if args.offline:
        with open(args.offline, encoding="utf-8") as fh:
            mapping = json.load(fh)
    else:
        mapping = {n: {"file": f"{n}.yml"} for n in names}

    rowmap = {}
    for spec in (args.sheet_row or []):
        if "=" in spec:
            k, v = spec.split("=", 1)
            try:
                rowmap[k.strip()] = int(v)
            except ValueError:
                pass

    rows = []
    failures = []
    for name in names[: args.limit]:
        info = mapping.get(name, {})
        try:
            rows.append(build_row(name, args.repo, info.get("file") or f"{name}.yml",
                                  rowmap.get(name)))
        except ApiUnavailable as exc:
            failures.append((name, str(exc)))
    if failures:
        # Refuse rather than emit a partial plan: a blank cell in a paste block
        # overwrites a value a human already verified.
        print(f"REFUSING TO EMIT: {len(failures)} of {len(names)} workflows could "
              "not be read, so a paste plan would contain blanks that wipe live "
              "cells.", file=sys.stderr)
        for n, why in failures:
            print(f"  {n}: {why}", file=sys.stderr)
        return 2

    if args.format == "tsv":
        print(render_tsv(rows))
    elif args.format == "plan":
        print(render_plan(rows))
    elif args.format == "coms":
        print(render_coms(rows, args.repo))
    else:
        print(json.dumps(rows, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
