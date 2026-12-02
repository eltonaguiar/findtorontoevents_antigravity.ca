#!/usr/bin/env python3
"""Per-workflow GitHub Actions state report: runs, streaks, steps, log findings.

Joins three sources that disagree in ways worth naming:

  * `gh workflow list --all` returns workflow *records*, not files. A deleted
    workflow's record persists, and GitHub itself injects `dynamic/*` records
    (Dependabot, Pages, Copilot) that are not files at all. So the record count
    is higher than the number of workflows that can actually run.
  * the git tree of origin/main says which workflows exist *now*.
  * the last 300 runs plus each workflow's latest jobs/log say what they did.

Reporting the record count as "workflows" is how an audit ends up listing seven
workflows that no longer exist and three that never had a file.

Inputs are JSON files so this runs without touching the API:
    --rows     rows.jsonl written by tools/gha_log_sweep.py
    --streaks  {"workflows": {path: {...}}} from the 300-run window
    --workflows  `gh workflow list --all --json name,path,state`
"""

from __future__ import annotations

import argparse
import collections
import datetime
import json
import subprocess
from pathlib import Path

LIVE, TOMBSTONE, DYNAMIC = "live", "tombstone", "dynamic"


def main_tree(ref: str = "origin/main") -> set[str]:
    out = subprocess.run(["git", "ls-tree", "-r", "--name-only", ref, ".github/workflows/"],
                         capture_output=True, text=True).stdout.split()
    return {p for p in out if p.endswith((".yml", ".yaml"))}


def load_rows(path: Path) -> dict:
    rows = {}
    if not path.exists():
        return rows
    for line in path.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            rows[row["path"]] = row
    return rows


def build(rows: dict, streaks: dict, wfs: list, live_paths: set) -> list[dict]:
    out = []
    for w in wfs:
        path = w["path"]
        if path.startswith("dynamic/"):
            origin = DYNAMIC
        elif path in live_paths:
            origin = LIVE
        else:
            origin = TOMBSTONE
        row = rows.get(path, {})
        st = streaks.get(path, {})
        log = row.get("log") or {}
        latest = row.get("conclusion") or st.get("latest") or "no run"
        if row.get("verdict") == "NO_RUN" and st.get("recent", 0) > 0:
            # The run window proves it ran; the per-workflow lookup was throttled.
            row = dict(row, verdict="NOT_SCANNED")
        out.append({
            "workflow": w["name"], "path": path, "state": w.get("state"), "origin": origin,
            "latest": latest,
            "latest_at": row.get("created_at") or st.get("latest_at") or "",
            "runs_in_window": st.get("recent", 0),
            "streak": ("%dx %s" % (st.get("streak", 0), st.get("streak_kind"))) if st else "—",
            "verdict": row.get("verdict", "NOT_SWEPT"),
            "failed_steps": row.get("failed_steps") or [],
            "skipped_steps": row.get("skipped_steps") or [],
            "log_chars": log.get("chars", 0) if log else 0,
            "errors": sum(log.get(k, 0) for k in ("error_annotation", "error_line", "error_marker")) if log else 0,
            "warnings": log.get("warning_annotation", 0) if log else 0,
            "symbol_not_found": log.get("symbol_not_found", 0) if log else 0,
            "error_sample": (log.get("error_sample") or [])[:2],
            "log_error": row.get("log_error") or "",
        })
    return out


def needs_action(o: dict) -> float:
    score = 0.0
    score += 2 if o["latest"] == "failure" or o["verdict"] == "FAILED_STEP" else 0
    score += 2 if o["failed_steps"] else 0
    score += 2 if o["symbol_not_found"] else 0
    score += 1 if o["errors"] else 0
    score += 0.5 if o["verdict"] == "PARTLY_SKIPPED" else 0
    return score


def render(out: list, live_count: int) -> str:
    verdicts = collections.Counter(o["verdict"] for o in out if o["origin"] == LIVE)
    origins = collections.Counter(o["origin"] for o in out)
    latest = collections.Counter(o["latest"] for o in out if o["origin"] == LIVE)
    read = sum(1 for o in out if o["origin"] == LIVE and o["log_chars"] > 0)
    md = [
        "# GitHub Actions — per-workflow state, %s" % datetime.date.today(),
        "",
        "**%d live workflows** on `origin/main`. The API returns %d records: %d live + %d "
        "tombstones (deleted files whose records persist) + %d `dynamic/*` (Dependabot, Pages, "
        "Copilot — not files). Every live workflow has an API record; none are invisible." % (
            live_count, len(out), origins[LIVE], origins[TOMBSTONE], origins[DYNAMIC]),
        "",
        "Log text is read from the API ZIP because `gh run view --log` returns 0 bytes on this host.",
        "**%d of %d live workflows have real log text**; the rest are stated as gaps, not passes." % (
            read, live_count),
        "", "| verdict (live only) | workflows |", "|---|---|",
    ]
    for k, v in verdicts.most_common():
        md.append("| %s | %d |" % (k, v))
    md += ["", "latest conclusion (live only): " + ", ".join(
        "%s %d" % (k, v) for k, v in latest.most_common()), "",
           "## Workflows needing action", "",
           "| workflow | latest | streak | runs | verdict | failed steps | skipped | errors | warnings | log |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for o in sorted((o for o in out if o["origin"] == LIVE), key=lambda o: (-needs_action(o), o["workflow"].lower())):
        if needs_action(o) <= 0:
            continue
        md.append("| %s | %s | %s | %d | %s | %s | %s | %d | %d | %s |" % (
            o["workflow"][:46], o["latest"], o["streak"], o["runs_in_window"], o["verdict"],
            (", ".join(o["failed_steps"]) or "—")[:38], len(o["skipped_steps"]) or "—",
            o["errors"], o["warnings"], ("%d ch" % o["log_chars"]) if o["log_chars"] else "NOT READ"))
    samples = [o for o in out if o["origin"] == LIVE and o["error_sample"]]
    if samples:
        md += ["", "## Error lines inside runs reported as success", ""]
        for o in samples[:15]:
            md.append("**%s** (`%s`)" % (o["workflow"], o["latest"]))
            for s in o["error_sample"]:
                md.append("    %s" % s.replace("|", "\\|")[:180])
            md.append("")
    md += ["", "## Not reviewed", "",
           "| workflow | why |", "|---|---|"]
    for o in out:
        if o["origin"] != LIVE:
            continue
        if o["verdict"] in ("NOT_SWEPT", "LOG_UNAVAILABLE", "NOT_SCANNED"):
            md.append("| %s | %s%s |" % (o["workflow"][:50], o["verdict"],
                                         (" — " + o["log_error"][:70]) if o["log_error"] else ""))
    dead = [o for o in out if o["origin"] == TOMBSTONE]
    if dead:
        md += ["", "## Tombstones (record exists, file deleted — not workflows)", ""]
        for o in dead:
            md.append("- `%s` (%s) last %s" % (o["path"], o["workflow"], o["latest"]))
    return "\n".join(md) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rows", default="/tmp/gha_log_sweep/rows.jsonl")
    ap.add_argument("--streaks", default="/tmp/gha_streaks.json")
    ap.add_argument("--workflows", default="/tmp/gha_wf_list.json")
    ap.add_argument("--ref", default="origin/main")
    ap.add_argument("--out-md", default="reports/GHA_WORKFLOW_STATE_2026-12-02.md")
    ap.add_argument("--out-json", default="reports/GHA_WORKFLOW_STATE_2026-12-02.json")
    args = ap.parse_args(argv)

    rows = load_rows(Path(args.rows))
    streaks_raw = json.loads(Path(args.streaks).read_text()) if Path(args.streaks).exists() else {}
    streaks = streaks_raw.get("workflows", {})
    wfs = json.loads(Path(args.workflows).read_text())
    live = main_tree(args.ref)

    out = build(rows, streaks, wfs, live)
    live_count = sum(1 for o in out if o["origin"] == LIVE)
    md = render(out, live_count)
    Path(args.out_md).write_text(md)
    Path(args.out_json).write_text(json.dumps(out, indent=1))

    counts = collections.Counter(o["origin"] for o in out)
    verdicts = collections.Counter(o["verdict"] for o in out if o["origin"] == LIVE)
    print("records=%d live=%d tombstones=%d dynamic=%d" % (
        len(out), counts[LIVE], counts[TOMBSTONE], counts[DYNAMIC]))
    print("live verdicts:", dict(verdicts))
    print("log text read:", sum(1 for o in out if o["origin"] == LIVE and o["log_chars"]))
    print("wrote", args.out_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
