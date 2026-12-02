#!/usr/bin/env python3
"""Append-only ledger of GitHub Actions data an agent has already pulled.

WHY THIS EXISTS
---------------
The API budget is 5,000 core calls per hour and this repo has 412 workflows. One
full pass (workflow list + latest run per workflow + jobs + logs) costs ~1,200
calls. Today that budget ran to 36/5,000 and a later agent started the same audit
from zero, because nothing recorded that the data had already been fetched and
where the result was written.

`tools/gha_api_cache.py` makes a *conditional* re-request cheap (ETag / 304). This
ledger answers the question that comes first: "has anyone already pulled this, and
which artifact holds the answer?" If yes, read the artifact; do not spend a call.

USAGE
    # before fetching
    python3 tools/gha_analysis_ledger.py have --kind runs --repo owner/name --max-age-min 120
    # exit 0 = a fresh entry exists (prints where), exit 3 = nothing recent, fetch it

    # after fetching
    python3 tools/gha_analysis_ledger.py record \
        --kind runs --repo owner/name --scope "pages=3,300 runs" --calls 4 \
        --artifact /tmp/gha_stale_skipped.json --note "1 unrecovered failure"

    python3 tools/gha_analysis_ledger.py status          # human summary
    python3 tools/gha_analysis_ledger.py status --md      # markdown for COMS

KINDS: rate_limit, workflows, runs, jobs, logs, annotations, artifacts, analysis
Exit codes: 0 ok/found, 2 ledger unreadable, 3 nothing fresh (have).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone

DEFAULT_LEDGER = os.path.join("reports", "gha_analysis_ledger.jsonl")
# `latest` and `log` are already used by another writer in this repo; accepting them keeps one
# ledger instead of two competing ones.
KINDS = ("rate_limit", "workflows", "runs", "jobs", "logs", "annotations", "artifacts",
         "analysis", "latest", "log")


def _ts(entry: dict) -> str:
    """Timestamp under either vocabulary: this tool's `ts` or the other writer's `recorded_at`."""
    return str(entry.get("ts") or entry.get("recorded_at") or "")


def _entry_repo(entry: dict) -> str:
    return str(entry.get("repo") or entry.get("workflow") or "")


def _entry_scope(entry: dict) -> str:
    return " ".join(str(entry.get(k, "")) for k in ("scope", "workflow", "run_id", "note"))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _sha256(path: str):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except OSError:
        return None


def record(entry: dict, ledger: str = DEFAULT_LEDGER) -> dict:
    """Append one entry. Never rewrites existing lines (append-only audit trail)."""
    entry = dict(entry)
    entry.setdefault("ts", _now().isoformat(timespec="seconds"))
    entry.setdefault("agent", os.environ.get("AGENT_ID") or os.environ.get("AGENT_GUARD_AGENT") or "unknown")
    entry.setdefault("host", os.uname().nodename if hasattr(os, "uname") else "unknown")
    artifact = entry.get("artifact")
    if artifact:
        entry.setdefault("artifact_exists", os.path.exists(artifact))
        entry.setdefault("artifact_sha256_16", _sha256(artifact))
    os.makedirs(os.path.dirname(ledger) or ".", exist_ok=True)
    with open(ledger, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def load(ledger: str = DEFAULT_LEDGER):
    entries = []
    try:
        with open(ledger, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except ValueError:
                    continue          # a corrupt line must not destroy the ledger
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise SystemExit("ledger unreadable: %s" % exc)
    return entries


def _age_min(entry: dict, now: datetime | None = None):
    now = now or _now()
    try:
        then = datetime.fromisoformat(_ts(entry))
    except ValueError:
        return None
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return (now - then).total_seconds() / 60.0


def find(entries, kind=None, repo=None, scope=None, max_age_min=None, now=None):
    hits = []
    for entry in entries:
        if kind and entry.get("kind") != kind:
            continue
        if repo and repo not in _entry_repo(entry) and _entry_repo(entry) not in repo:
            continue
        if scope and scope not in _entry_scope(entry):
            continue
        if max_age_min is not None:
            age = _age_min(entry, now)
            if age is None or age > max_age_min:
                continue
        hits.append(entry)
    return hits


def summary(entries) -> dict:
    by_kind, calls, per_repo = {}, 0, {}
    latest = {}
    for entry in entries:
        kind = entry.get("kind", "?")
        by_kind[kind] = by_kind.get(kind, 0) + 1
        calls += int(entry.get("calls") or 0)
        repo = entry.get("repo", "?")
        per_repo[repo] = per_repo.get(repo, 0) + 1
        ts = _ts(entry)
        if kind not in latest or ts > _ts(latest[kind]):
            latest[kind] = entry
    return {"entries": len(entries), "calls_spent": calls, "by_kind": by_kind,
            "by_repo": per_repo, "latest": latest}


def _md(entries) -> str:
    s = summary(entries)
    lines = [
        "## GHA analysis ledger",
        "",
        "%d entries, **%d API calls recorded** (append-only: `%s`)" % (
            s["entries"], s["calls_spent"], DEFAULT_LEDGER),
        "",
        "| kind | entries | latest | artifact |",
        "|---|---|---|---|",
    ]
    for kind, count in sorted(s["by_kind"].items()):
        e = s["latest"].get(kind, {})
        lines.append("| `%s` | %d | %s | %s |" % (
            kind, count, _ts(e)[:19], str(e.get("artifact") or "—")[:60]))
    lines += ["", "**Before pulling again:** `python3 tools/gha_analysis_ledger.py have "
                  "--kind <kind> --repo <owner/name> --max-age-min 120` — exit 0 means the data "
                  "already exists, read the artifact instead of spending a call."]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ledger", default=DEFAULT_LEDGER)
    sub = ap.add_subparsers(dest="cmd", required=True)

    rec = sub.add_parser("record", help="append an entry")
    rec.add_argument("--kind", required=True, choices=KINDS)
    rec.add_argument("--repo", default="")
    rec.add_argument("--scope", default="")
    rec.add_argument("--calls", type=int, default=0)
    rec.add_argument("--artifact", default="")
    rec.add_argument("--note", default="")
    rec.add_argument("--workflow", default="", help="workflow name (interop with the other writer)")
    rec.add_argument("--run-id", default="", help="run id (interop with the other writer)")

    hv = sub.add_parser("have", help="is there a fresh entry? (exit 3 = no)")
    hv.add_argument("--kind", default="")
    hv.add_argument("--repo", default="")
    hv.add_argument("--scope", default="")
    hv.add_argument("--max-age-min", type=float, default=120.0)

    st = sub.add_parser("status", help="summarise the ledger")
    st.add_argument("--json", action="store_true")
    st.add_argument("--md", action="store_true")

    args = ap.parse_args(argv)
    entries = load(args.ledger)

    if args.cmd == "record":
        payload = {"kind": args.kind, "repo": args.repo, "scope": args.scope,
                   "calls": args.calls, "artifact": args.artifact or None, "note": args.note}
        if args.workflow:
            payload["workflow"] = args.workflow
        if args.run_id:
            payload["run_id"] = args.run_id
        entry = record(payload, args.ledger)
        print(json.dumps(entry, sort_keys=True))
        return 0

    if args.cmd == "have":
        hits = find(entries, kind=args.kind or None, repo=args.repo or None,
                    scope=args.scope or None, max_age_min=args.max_age_min)
        if not hits:
            print("no fresh entry (kind=%s repo=%s scope=%s within %g min) — fetch it"
                  % (args.kind or "*", args.repo or "*", args.scope or "*", args.max_age_min))
            return 3
        for hit in sorted(hits, key=_ts, reverse=True)[:3]:
            print("%s  %-11s %-42s calls=%s  artifact=%s  note=%s" % (
                _ts(hit)[:19], hit.get("kind", "?"), _entry_repo(hit)[:42],
                hit.get("calls", 0), hit.get("artifact") or "—", str(hit.get("note", ""))[:60]))
        return 0

    if args.md:
        print(_md(entries))
    elif args.json:
        print(json.dumps(summary(entries), indent=2, sort_keys=True))
    else:
        s = summary(entries)
        print("%d entries, %d API calls recorded" % (s["entries"], s["calls_spent"]))
        for kind, count in sorted(s["by_kind"].items()):
            print("  %-12s %d" % (kind, count))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
