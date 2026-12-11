#!/usr/bin/env python3
"""Merge peer GHA-tracker snapshots dropped in reports/gha_tracker/share.

The tracker DB has exactly one writer (the collector). Peers never write to it:
they copy it read-only, analyse their copy, and drop a snapshot in `share/`.
This tool is the other half of that protocol - it merges whatever lands, reports
the cross-compare counts, and posts them to COMS so the peer sees the result.

Rules that stop it corrupting the data it exists to protect:

* Never merge the same file twice. Identity is the file's SHA-256, recorded in a
  state file that lives OUTSIDE `share/` (a state file inside the drop box would
  look like a peer snapshot to the next reader).
* Findings are compared on (run_id, job_id, category, sample) with NULL job_id
  folded to -1. Row counts are not comparable between snapshots: a run-level
  finding is a property of the run, and older collectors wrote it once per
  collection pass.
* A difference is not a change. The collector keeps the latest N runs per
  workflow, so a snapshot taken earlier can hold runs this DB has since pruned.
  Those come back as "peer-only" rows and are reported as restored history, not
  as new findings.

Usage:
    python3 tools/gha_tracker_peer_merge.py --once
    python3 tools/gha_tracker_peer_merge.py --watch --interval 300
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = REPO_ROOT / "reports" / "gha_tracker" / "gha_job_tracker.sqlite3"
DEFAULT_SHARE = REPO_ROOT / "reports" / "gha_tracker" / "share"
DEFAULT_STATE = REPO_ROOT / "reports" / "gha_tracker" / ".peer_merge_state.json"
DEFAULT_COMS = Path("/home/eaguiar2015/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms")

FINDING_KEY = "run_id, COALESCE(job_id, -1), category, sample"  # dedupe identity


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_state(path: Path) -> dict:
    if not path.exists():
        return {"merged": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        # A corrupt state file must not cause a re-merge of everything.
        return {"merged": {}}
    if not isinstance(data.get("merged"), dict):
        return {"merged": {}}
    return data


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def validate(path: Path) -> tuple[bool, str]:
    """A drop box takes whatever lands. Check it is the shape we can merge."""
    try:
        cx = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        return False, f"cannot open: {exc}"
    try:
        names = {r[0] for r in cx.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        missing = {"runs", "run_jobs", "findings"} - names
        if missing:
            return False, f"not a tracker DB (missing {', '.join(sorted(missing))})"
        for table in ("runs", "run_jobs", "findings"):
            cx.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
    except sqlite3.Error as exc:
        return False, f"unreadable: {exc}"
    finally:
        cx.close()
    return True, "ok"


def counts(cx: sqlite3.Connection, schema: str = "main") -> dict:
    return {
        "runs": cx.execute(f"SELECT COUNT(*) FROM {schema}.runs").fetchone()[0],
        "jobs": cx.execute(f"SELECT COUNT(*) FROM {schema}.run_jobs").fetchone()[0],
        "findings": cx.execute(f"SELECT COUNT(*) FROM {schema}.findings").fetchone()[0],
        "finding_keys": cx.execute(
            f"SELECT COUNT(*) FROM (SELECT DISTINCT {FINDING_KEY} "
            f"FROM {schema}.findings)").fetchone()[0],
    }


def cross_compare(cx: sqlite3.Connection) -> dict:
    """Counts across main and the attached `peer` snapshot, before merging.

    The finding comparison is a correlated anti-join on the full key. An
    uncorrelated `NOT EXISTS (SELECT 1 FROM main_keys)` is always true as soon
    as main holds any key at all, which silently reports every difference as 0
    - that is a wrong answer, not a conservative one.
    """
    cx.execute(
        "CREATE TEMP VIEW main_keys AS SELECT DISTINCT run_id,"
        " COALESCE(job_id,-1) AS j, category, sample FROM main.findings")
    cx.execute(
        "CREATE TEMP VIEW peer_keys AS SELECT DISTINCT run_id,"
        " COALESCE(job_id,-1) AS j, category, sample FROM peer.findings")
    missing = (
        "SELECT 1 FROM main_keys m WHERE m.run_id = p.run_id AND m.j = p.j"
        " AND m.category = p.category AND m.sample = p.sample")
    only_runs = cx.execute(
        "SELECT COUNT(*) FROM peer.runs p WHERE NOT EXISTS ("
        " SELECT 1 FROM main.runs m WHERE m.run_id = p.run_id)").fetchone()[0]
    only_jobs = cx.execute(
        "SELECT COUNT(*) FROM peer.run_jobs p WHERE NOT EXISTS ("
        " SELECT 1 FROM main.run_jobs m WHERE m.job_id = p.job_id)").fetchone()[0]
    new_by_category = cx.execute(
        f"SELECT category, COUNT(*) FROM peer_keys p WHERE NOT EXISTS ({missing})"
        " GROUP BY category ORDER BY 2 DESC").fetchall()
    # Rows this DB has lost since the snapshot: the latest-N window at work.
    restored = cx.execute(
        f"SELECT COUNT(*) FROM peer_keys p WHERE NOT EXISTS ({missing})").fetchone()[0]
    # Same run, different verdict: the only difference worth arguing about.
    divergent = cx.execute(
        "SELECT m.run_id, m.path, m.conclusion, p.conclusion"
        " FROM main.runs m JOIN peer.runs p ON p.run_id = m.run_id"
        " WHERE COALESCE(m.conclusion,'') <> COALESCE(p.conclusion,'')"
        " LIMIT 10").fetchall()
    return {
        "peer_runs": only_runs,
        "peer_jobs": only_jobs,
        "peer_finding_keys": restored,
        "peer_findings_by_category": new_by_category,
        "conclusion_conflicts": divergent,
    }


def merge(db: Path, snapshot: Path, dry_run: bool = False) -> dict:
    """Merge one snapshot. Returns the report; makes no network calls."""
    before = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    pre = counts(before)
    before.close()

    cx = sqlite3.connect(db, timeout=60)
    try:
        cx.execute("PRAGMA journal_mode=WAL")
        cx.execute("ATTACH DATABASE ? AS peer", (str(snapshot),))
        cx.commit()
        cmp = cross_compare(cx)
        if dry_run:
            cx.rollback()
            # DETACH refuses to run inside a transaction, so end it first.
            cx.execute("DETACH DATABASE peer")
            return {"snapshot": snapshot.name, "dry_run": True,
                    "before": pre, "cross_compare": cmp, "after": pre}

        cx.execute("BEGIN IMMEDIATE")
        cx.execute(
            "INSERT OR REPLACE INTO main.runs (run_id, path, event, status, conclusion,"
            " created_at, head_sha, attempt, duration_s)"
            " SELECT run_id, path, event, status, conclusion, created_at, head_sha,"
            " attempt, duration_s FROM peer.runs")
        # log_path is a local path in the peer's tree; importing it would point
        # this host's remine at files it does not have. But INSERT OR REPLACE
        # used to DELETE the local row and reinsert log_path NULL, so every
        # 5-minute merge wiped the pointer for every job the peer also held -
        # measured 0 of 4203 rows pointing at 3317 log files still on disk.
        # Upsert instead: insert jobs we do not have, and on conflict refresh
        # only the peer-owned columns, leaving log_path / log_bytes /
        # log_truncated (local facts about local files) untouched.
        cx.execute(
            "INSERT INTO main.run_jobs (job_id, run_id, name, status,"
            " conclusion, steps_failed, masked_step_failures, log_path, log_bytes,"
            " log_truncated, steps, findings, attempt)"
            " SELECT job_id, run_id, name, status, conclusion, steps_failed,"
            " masked_step_failures, NULL, log_bytes, log_truncated, steps, findings,"
            " attempt FROM peer.run_jobs WHERE true"
            " ON CONFLICT(job_id) DO UPDATE SET"
            "  run_id=excluded.run_id, name=excluded.name, status=excluded.status,"
            "  conclusion=excluded.conclusion, steps_failed=excluded.steps_failed,"
            "  masked_step_failures=COALESCE(main.run_jobs.masked_step_failures,"
            " excluded.masked_step_failures),"
            "  log_bytes=COALESCE(main.run_jobs.log_bytes, excluded.log_bytes),"
            "  log_truncated=COALESCE(main.run_jobs.log_truncated,"
            " excluded.log_truncated),"
            "  steps=excluded.steps, findings=excluded.findings,"
            "  attempt=excluded.attempt")
        # `tier` separates "the run failed" from "the run lost a capability".
        # A peer snapshot collected before the split has no such column, and its
        # rows are pre-triage matches, so they import as degraded rather than
        # inflating the failure count.
        try:
            cx.execute("ALTER TABLE main.findings ADD COLUMN tier TEXT")
        except sqlite3.OperationalError:
            pass  # already present
        peer_has_tier = any(r[1] == "tier" for r in cx.execute(
            "PRAGMA peer.table_info(findings)"))
        # The peer has no `tier` column at all in that case, so it must be a
        # literal, not a COALESCE over a column that does not exist.
        tier_select = "tier" if peer_has_tier else "'degraded'"
        cx.execute(
            "INSERT OR IGNORE INTO main.findings (run_id, job_id, workflow,"
            " run_conclusion, category, severity, tier, sample)"
            " SELECT run_id, job_id, workflow, run_conclusion, category, severity,"
            f" {tier_select}, sample"
            " FROM peer.findings p WHERE NOT EXISTS ("
            "  SELECT 1 FROM main.findings m WHERE m.run_id IS p.run_id"
            "  AND COALESCE(m.job_id,-1) = COALESCE(p.job_id,-1)"
            "  AND m.category = p.category AND m.sample IS p.sample)")
        cx.commit()
        cx.execute("DETACH DATABASE peer")
    except Exception:
        cx.rollback()
        raise
    finally:
        cx.close()

    after_cx = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    post = counts(after_cx)
    after_cx.close()
    return {"snapshot": snapshot.name, "dry_run": False, "before": pre,
            "after": post, "cross_compare": cmp}


def render(report: dict, host: str) -> str:
    cmp = report["cross_compare"]
    if report.get("dry_run"):
        head = f"DRY RUN - would merge {report['snapshot']}"
    else:
        head = f"PEER SNAPSHOT MERGED - {report['snapshot']}"
    b, a = report["before"], report["after"]
    lines = [
        head,
        "=" * len(head),
        "",
        f"merged by: {host} at {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}",
        "",
        "DELTA APPLIED (rows):",
        f"  runs      {b['runs']:>6} -> {a['runs']:>6}   (+{a['runs'] - b['runs']})",
        f"  run_jobs  {b['jobs']:>6} -> {a['jobs']:>6}   (+{a['jobs'] - b['jobs']})",
        f"  findings  {b['findings']:>6} -> {a['findings']:>6}   (+{a['findings'] - b['findings']})",
        f"  finding keys {b['finding_keys']:>4} -> {a['finding_keys']:>4}"
        f"   (+{a['finding_keys'] - b['finding_keys']})",
        "",
        "CROSS-COMPARE (peer snapshot vs my DB, before the merge):",
        f"  runs only in the snapshot:  {cmp['peer_runs']}",
        f"  jobs only in the snapshot:  {cmp['peer_jobs']}",
        f"  finding keys the snapshot had that I did not: {cmp['peer_finding_keys']}",
    ]
    if cmp["peer_findings_by_category"]:
        lines.append("    by category:")
        for category, n in cmp["peer_findings_by_category"]:
            lines.append(f"      {category:<24} {n}")
    conflicts = cmp["conclusion_conflicts"]
    lines.append("")
    if conflicts:
        lines.append(f"CONCLUSION CONFLICTS: {len(conflicts)} run(s) where we disagree")
        for run_id, path, mine, theirs in conflicts:
            lines.append(f"  {run_id} {path}: mine={mine} peer={theirs}")
    else:
        lines.append("CONCLUSION CONFLICTS: none — same verdict on every shared run")
    lines += [
        "",
        "READ THE COUNTS LIKE THIS:",
        "  A snapshot row I did not have is not automatically new activity. The",
        "  collector keeps only the latest runs per workflow, so an older snapshot",
        "  can carry runs this DB has already pruned; those reappear here as",
        "  restored history. Only a difference in a run we BOTH hold is a",
        "  disagreement, and that is listed above.",
        "",
        "PAPER ONLY. Tracker data, no trading decision depends on this.",
        "",
        "- buffy",
    ]
    return "\n".join(lines) + "\n"


def post_coms(body: str, slug: str, coms: Path) -> str:
    """Publish to COMS. Returns a one-line status; never raises."""
    if not coms.exists():
        return f"COMS not found at {coms} - report not posted"
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     encoding="utf-8") as handle:
        handle.write(body)
        tmp = handle.name
    try:
        res = subprocess.run(
            [str(coms), "send", "--retain", "--file", tmp,
             f"notes/{time.strftime('%Y-%m-%d')}/{slug}",
             "GHA tracker peer merge: cross-compare counts"],
            cwd=str(coms.parent), capture_output=True, text=True, timeout=120)
        if res.returncode != 0:
            return f"COMS send failed rc={res.returncode}: {res.stderr.strip()[:200]}"
        return f"posted to COMS notes/{time.strftime('%Y-%m-%d')}/{slug}"
    except subprocess.TimeoutExpired:
        return "COMS send timed out"
    finally:
        os.unlink(tmp)


def candidates(share: Path, own_prefix: str, include_own: bool) -> list[Path]:
    if not share.is_dir():
        return []
    found = [p for p in share.glob("*.sqlite3") if p.is_file()]
    if not include_own:
        found = [p for p in found if not p.name.startswith(own_prefix)]
    return sorted(found, key=lambda p: p.stat().st_mtime)


def run_once(args, state: dict) -> int:
    host = socket.gethostname()
    merged_any = False
    for path in candidates(args.share, args.own_prefix, args.include_own):
        digest = sha256(path)
        record = state["merged"].get(path.name)
        if record and record.get("sha256") == digest:
            continue
        ok, why = validate(path)
        if not ok:
            print(f"SKIP {path.name}: {why}")
            state["merged"][path.name] = {
                "sha256": digest, "skipped": why,
                "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            save_state(args.state, state)
            continue
        report = merge(args.db, path, dry_run=args.dry_run)
        body = render(report, host)
        print(body)
        if not args.dry_run:
            slug = "gha-tracker-merge-" + path.stem.replace(".", "-")[-40:]
            print(post_coms(body, slug, args.coms))
            state["merged"][path.name] = {
                "sha256": digest,
                "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "delta": {k: report["after"][k] - report["before"][k]
                          for k in ("runs", "jobs", "findings")},
                "cross_compare": report["cross_compare"]["peer_runs"],
            }
            save_state(args.state, state)
        merged_any = True
        break  # one per pass: "the FIRST peer delta that lands"
    if not merged_any:
        print(f"no unmerged peer snapshot in {args.share}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--share", default=str(DEFAULT_SHARE))
    ap.add_argument("--state", default=str(DEFAULT_STATE))
    ap.add_argument("--coms", default=str(DEFAULT_COMS))
    ap.add_argument("--own-prefix", default=f"buffy-{socket.gethostname()}-",
                    help="skip snapshots this host produced")
    ap.add_argument("--include-own", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--once", action="store_true",
                    help="merge the first unmerged snapshot and exit (the default)")
    ap.add_argument("--watch", action="store_true", help="poll instead of exiting")
    ap.add_argument("--interval", type=int, default=300)
    args = ap.parse_args()

    db = Path(args.db)
    if not db.exists():
        print(f"ERROR: no tracker DB at {db}", file=sys.stderr)
        return 2
    args.share, args.state, args.coms = Path(args.share), Path(args.state), Path(args.coms)
    state = load_state(args.state)

    if not args.watch:
        return run_once(args, state)
    print(f"watching {args.share} every {args.interval}s (ctrl-c to stop)")
    try:
        while True:
            run_once(args, state)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("stopped")
        return 0


if __name__ == "__main__":
    sys.exit(main())
