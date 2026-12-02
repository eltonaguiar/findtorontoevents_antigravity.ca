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
         "analysis", "latest", "log", "workflow", "audit", "skip", "stale")

# `tools/gha_log_sweep.py` writes a second ledger with its own vocabulary
# (key/summary/cost/status). Two ledgers that each know half the answer is the
# rework bug this tool exists to prevent, so a query reads both.
EXTRA_LEDGERS = (os.path.join("reports", "gha_pull_ledger.jsonl"),)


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


def _normalise_foreign(entry: dict) -> dict:
    """Map the pull-ledger vocabulary (key/summary/cost) onto ours."""
    out = dict(entry)
    out.setdefault("kind", "log")
    out.setdefault("scope", str(entry.get("key") or ""))
    out.setdefault("note", str(entry.get("summary") or ""))
    out.setdefault("calls", int(entry.get("cost") or 0))
    out.setdefault("repo", "")
    return out


def load_all(ledger: str = DEFAULT_LEDGER, extras=None):
    """Every entry any writer has recorded, whichever ledger it landed in."""
    # Resolved at call time, not at import time: the pull-ledger list is
    # configurable and a default bound at def-time silently ignores that.
    extras = EXTRA_LEDGERS if extras is None else extras
    entries = [_normalise_foreign(e) for e in load(ledger)]
    seen = {os.path.abspath(ledger)}
    for extra in extras:
        path = os.path.abspath(extra)
        if path in seen or not os.path.exists(path):
            continue
        seen.add(path)
        entries += [_normalise_foreign(e) for e in load(extra)]
    return entries


def guard(kind: str, repo: str = "", scope: str = "", max_age_min: float = 60.0,
          ledger: str = DEFAULT_LEDGER):
    """Sweep gate: entries matching this pull, if still fresh enough to reuse."""
    return find(load_all(ledger), kind=kind or None, repo=repo or None,
                scope=scope or None, max_age_min=max_age_min)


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
        entry_repo = _entry_repo(entry)
        # An entry with no repo (the pull ledger's rate_limit/quota notes) applies to
        # every repo; it must not be treated as a match for a *different* named repo.
        if repo and entry_repo and repo not in entry_repo and entry_repo not in repo:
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
    rec.add_argument("--status", default="", help="run/step status, e.g. completed or blocked")
    rec.add_argument("--conclusion", default="", help="success / failure / cancelled")

    hv = sub.add_parser("have", aliases=["has"], help="is there a fresh entry? (exit 3 = no)")
    hv.add_argument("--kind", default="")
    hv.add_argument("--repo", default="")
    hv.add_argument("--scope", default="")
    hv.add_argument("--run-id", default="", help="shorthand for --scope <run id>")
    hv.add_argument("--max-age-min", type=float, default=120.0)

    gd = sub.add_parser("guard", help="sweep gate: exit 4 when a fresh equivalent pull exists")
    gd.add_argument("--kind", default="")
    gd.add_argument("--repo", default="")
    gd.add_argument("--scope", default="")
    gd.add_argument("--max-age-min", type=float, default=60.0)

    st = sub.add_parser("status", aliases=["query"], help="summarise the ledger")
    st.add_argument("--json", action="store_true")
    st.add_argument("--md", action="store_true")

    args = ap.parse_args(argv)
    entries = load_all(args.ledger)

    if args.cmd == "record":
        payload = {"kind": args.kind, "repo": args.repo, "scope": args.scope,
                   "calls": args.calls, "artifact": args.artifact or None, "note": args.note}
        if args.workflow:
            payload["workflow"] = args.workflow
        if args.run_id:
            payload["run_id"] = args.run_id
        if args.status:
            payload["status"] = args.status
        if args.conclusion:
            payload["conclusion"] = args.conclusion
        entry = record(payload, args.ledger)
        print(json.dumps(entry, sort_keys=True))
        return 0

    if args.cmd in ("have", "has", "guard"):
        scope = args.scope or args.run_id if args.cmd != "guard" else args.scope
        hits = find(entries, kind=args.kind or None, repo=args.repo or None,
                    scope=scope or None, max_age_min=args.max_age_min)
        blocked = 4 if args.cmd == "guard" else 3
        if args.cmd == "guard" and hits:
            for hit in sorted(hits, key=_ts, reverse=True)[:3]:
                print("fresh pull already recorded: %s  %-11s %-34s artifact=%s" % (
                    _ts(hit)[:19], hit.get("kind", "?"), _entry_repo(hit)[:34],
                    hit.get("artifact") or "—"))
            print("refusing to sweep: reuse the recorded artifact, or pass --force")
            return blocked
        if not hits:
            print("no fresh entry (kind=%s repo=%s scope=%s within %g min) — %s"
                  % (args.kind or "*", args.repo or "*", scope or "*", args.max_age_min,
                     "clear to sweep" if args.cmd == "guard" else "fetch it"))
            # guard: nothing recorded => the sweep may proceed. have: nothing => caller fetches.
            return 0 if args.cmd == "guard" else 3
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
