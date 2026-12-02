#!/usr/bin/env python3
"""Append-only ledger of GitHub Actions data that has already been pulled.

Why this exists
---------------
On 2026-12-02 two agents independently exhausted the GitHub REST quota in one
morning. The postmortem in ``reports/GHA_QUOTA_AND_CI_TESTS_FLAPPING_20261202.md``
names the cause exactly: *"I had already scanned all the logs once; the end-to-end
extractor made a second pass over the same 404 logs. That was avoidable - the first
pass could have stored the extracted text instead of only counts."*

That is not an API problem. It is a memory problem. Nobody wrote down what had
already been learned, so the only way to answer "do we know this yet?" was to ask
GitHub again.

A raw HTTP cache (``tools/gha_api_cache.py``) does not fix it, because the thing
worth reusing is rarely the raw body - it is the *conclusion*. "CI Tests is
flapping at 35.3% over a 300-run window" is what saves the next agent 800 calls,
not the 404 log bodies behind it.

So this ledger records conclusions, and it records them append-only, because:

* append-only means concurrent agents never corrupt each other (a single line
  under PIPE_BUF is written atomically under POSIX ``O_APPEND``);
* JSONL merges cleanly in git, unlike a rewritten JSON dict;
* a rewritable file would need locking, and a lock that a crashed agent holds is
  worse than no lock.

Design notes
------------
``source`` is tracked separately from ``kind`` on purpose. A web-UI census is
free; an API call is not. Collapsing the two would hide exactly the distinction
that decides whether the next agent should proceed.

``ttl_min`` exists because GHA data rots at different rates. A workflow *census*
is good for hours; a *run status* is good for minutes. Recording the TTL lets
``check`` answer "covered" vs "covered but stale" instead of a misleading yes.

Usage
-----
    # before spending quota, ask what is already known
    python3 tools/gha_pull_ledger.py check workflow:ci-tests.yml
    python3 tools/gha_pull_ledger.py coverage --kind workflow_census

    # after a pull, record the conclusion (this is the step people skip)
    python3 tools/gha_pull_ledger.py record \
        --kind workflow_census --key workflow:ci-tests.yml \
        --source web --cost 0 \
        --summary "CI Tests 35.3% ok over 300 runs 02:53-03:44Z; 10 fails, 2 flips" \
        --ttl-min 180 --agent copilot

Exit codes
----------
``check``: 0 = covered and fresh, 1 = stale or missing (i.e. a pull is justified),
2 = usage error. Recording always exits 0 unless the file is unwritable.

``recent`` exists because ``check`` is exact-match on a key, and agents do not
agree on key names - one files ``logs:run-123``, another files
``sweep:7d-failure`` covering 349 runs. Browsing catches what an exact lookup
misses.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

__version__ = "1.0.0"

DEFAULT_LEDGER = Path("reports/gha_pull_ledger.jsonl")

# A line longer than this risks a torn write under POSIX O_APPEND (PIPE_BUF).
MAX_LINE = 4096

SOURCES = ("api", "web", "local", "cache")
STATUSES = ("ok", "partial", "blocked")

# Documented so `record` can warn on a typo instead of silently fragmenting the
# ledger across near-duplicate kind names - which is the failure that makes a
# ledger useless. Free-form kinds are still allowed.
KNOWN_KINDS = (
    "workflow_census",
    "runs_list",
    "run_jobs",
    "run_logs",
    "annotations",
    "pr_list",
    "pr_checks",
    "pr_files",
    "issue_list",
    "rate_limit",
    "repo_meta",
    "dispatch",
)

# Default TTLs, in minutes, by kind. Chosen from how fast each thing actually
# changes, not for round numbers: a census is stable for hours, a run's status
# can flip in a minute.
DEFAULT_TTL_MIN = {
    "workflow_census": 180,
    "runs_list": 30,
    "run_jobs": 30,
    "run_logs": 1440,  # a finished run's log does not change
    "annotations": 1440,
    "pr_list": 15,
    "pr_checks": 10,
    "pr_files": 120,
    # Issues change as slowly as PRs, and the cost of a stale answer is the same
    # shape: an agent re-lists them, reads the same two numbers, and re-derives
    # the same triage. Added after recording an issue list and being warned that
    # the kind was unknown, which is the tool telling you it cannot help yet.
    "issue_list": 60,
    "rate_limit": 5,
    "repo_meta": 1440,
    "dispatch": 60,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_ts(value: str) -> Optional[datetime]:
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            dt = datetime.strptime(value, fmt)
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
        except (TypeError, ValueError):
            continue
    return None


def make_record(
    kind: str,
    key: str,
    summary: str,
    source: str = "api",
    cost: int = 0,
    ttl_min: Optional[int] = None,
    agent: str = "unknown",
    status: str = "ok",
    artifact: Optional[str] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Build one ledger entry. Pure - no I/O, so it is trivially testable."""
    now = now or _utcnow()
    if ttl_min is None:
        ttl_min = DEFAULT_TTL_MIN.get(kind, 60)
    return {
        "ts": _iso(now),
        "agent": agent,
        "kind": kind,
        "key": key,
        "source": source,
        "cost": int(cost),
        "status": status,
        "summary": " ".join(str(summary).split()),
        "ttl_min": int(ttl_min),
        "artifact": artifact,
        "v": __version__,
    }


def append_record(ledger: Path, record: dict[str, Any]) -> None:
    """Append one JSONL line atomically.

    A single ``write`` of a short line under POSIX ``O_APPEND`` is atomic, so two
    agents appending at the same instant do not interleave. The length check is a
    guard against the one case where that stops being true.
    """
    line = json.dumps(record, sort_keys=True, ensure_ascii=True) + "\n"
    if len(line) > MAX_LINE:
        raise ValueError(
            f"record is {len(line)} bytes, over the {MAX_LINE}-byte atomic-append "
            "limit; shorten the summary or store the detail in an artifact file"
        )
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with open(ledger, "a", encoding="utf-8") as fh:
        fh.write(line)
        fh.flush()
        os.fsync(fh.fileno())


def load_records(ledger: Path) -> list[dict[str, Any]]:
    """Read the ledger, skipping any torn or malformed line rather than raising.

    A ledger that refuses to load because one line was truncated is worse than a
    ledger that silently drops that line and still answers the question.
    """
    try:
        text = ledger.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    out: list[dict[str, Any]] = []
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "key" in obj and "kind" in obj:
            out.append(obj)
    return out


def latest_for(
    records: Iterable[dict[str, Any]], key: str, kind: Optional[str] = None
) -> Optional[dict[str, Any]]:
    """Most recent record for ``key`` (optionally narrowed to one ``kind``)."""
    best: Optional[dict[str, Any]] = None
    best_ts: Optional[datetime] = None
    for rec in records:
        if rec.get("key") != key:
            continue
        if kind is not None and rec.get("kind") != kind:
            continue
        ts = _parse_ts(str(rec.get("ts", "")))
        if ts is None:
            continue
        if best_ts is None or ts > best_ts:
            best, best_ts = rec, ts
    return best


def assess(
    record: Optional[dict[str, Any]], now: Optional[datetime] = None
) -> dict[str, Any]:
    """Decide whether a record still answers the question.

    Returns ``state`` of ``missing`` / ``fresh`` / ``stale`` plus the age, because
    "we already know" and "we knew four hours ago" are different answers and
    collapsing them is how a ledger starts lying.
    """
    now = now or _utcnow()
    if record is None:
        return {"state": "missing", "age_min": None, "expires_in_min": None}
    ts = _parse_ts(str(record.get("ts", "")))
    if ts is None:
        return {"state": "stale", "age_min": None, "expires_in_min": None}
    age_min = int((now - ts).total_seconds() // 60)
    ttl = int(record.get("ttl_min") or 0)
    expires_in = ttl - age_min
    return {
        "state": "fresh" if age_min < ttl else "stale",
        "age_min": age_min,
        "expires_in_min": expires_in,
    }


def coverage(
    records: Iterable[dict[str, Any]],
    kind: Optional[str] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Summarise what exists, how much it cost, and how much is stale.

    ``now`` is injectable for the same reason it is in ``assess`` and
    ``recent``: without it the result depends on the wall clock, so a test that
    passes at one minute fails at another. That is not hypothetical - two tests
    here were green at 06:20Z and red at 06:35Z because ``assess`` measured
    against the real clock while the fixtures used a fixed timestamp.
    """
    now = now or _utcnow()
    by_kind: dict[str, int] = {}
    by_source: dict[str, int] = {}
    cost_by_source: dict[str, int] = {}
    fresh = stale = 0
    counted = 0
    seen: dict[tuple[str, str], dict[str, Any]] = {}

    for rec in records:
        k = str(rec.get("kind"))
        if kind is not None and k != kind:
            continue
        counted += 1
        by_kind[k] = by_kind.get(k, 0) + 1
        src = str(rec.get("source", "api"))
        by_source[src] = by_source.get(src, 0) + 1
        cost_by_source[src] = cost_by_source.get(src, 0) + int(rec.get("cost") or 0)
        # Only the newest record per (kind,key) can be fresh or stale.
        seen[(k, str(rec.get("key")))] = rec

    for rec in seen.values():
        if assess(rec, now)["state"] == "fresh":
            fresh += 1
        else:
            stale += 1

    # A record's cost is 0 when it came from the web UI, a local runner or the
    # conditional cache, so summing cost would report 0 free records. The useful
    # number is how many records were obtained without spending quota at all.
    free_records = sum(n for src, n in by_source.items() if src != "api")
    return {
        "records": counted,
        "by_kind": dict(sorted(by_kind.items())),
        "by_source": dict(sorted(by_source.items())),
        "cost_by_source": dict(sorted(cost_by_source.items())),
        "total_cost": sum(cost_by_source.values()),
        "free_records": free_records,
        "fresh": fresh,
        "stale": stale,
    }


def _cmd_record(args: argparse.Namespace) -> int:
    if args.source not in SOURCES:
        print(f"error: --source must be one of {SOURCES}", file=sys.stderr)
        return 2
    if args.status not in STATUSES:
        print(f"error: --status must be one of {STATUSES}", file=sys.stderr)
        return 2
    if args.source != "api" and args.cost:
        print(
            f"warning: --source {args.source} billed --cost {args.cost}; a "
            "non-API source should normally cost 0",
            file=sys.stderr,
        )
    if args.kind not in KNOWN_KINDS:
        print(
            f"note: unknown --kind {args.kind!r}; known kinds are "
            f"{', '.join(KNOWN_KINDS)}",
            file=sys.stderr,
        )
    rec = make_record(
        kind=args.kind,
        key=args.key,
        summary=args.summary,
        source=args.source,
        cost=args.cost,
        ttl_min=args.ttl_min,
        agent=args.agent,
        status=args.status,
        artifact=args.artifact,
    )
    append_record(Path(args.ledger), rec)
    print(f"recorded {rec['kind']} {rec['key']} ({rec['source']}, cost={rec['cost']})")
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    recs = load_records(Path(args.ledger))
    rec = latest_for(recs, args.key, args.kind)
    verdict = assess(rec)
    if args.json:
        print(json.dumps({"key": args.key, "record": rec, **verdict}, indent=2))
    else:
        if verdict["state"] == "missing":
            print(f"{args.key}: NOT IN LEDGER - a pull is justified")
        else:
            print(
                f"{args.key}: {verdict['state']} "
                f"(age {verdict['age_min']} min, expires in "
                f"{verdict['expires_in_min']} min)"
            )
            print(f"  {rec.get('ts')}  {rec.get('agent')}  "
                  f"{rec.get('source')}  cost={rec.get('cost')}")
            print(f"  {rec.get('summary')}")
            if rec.get("artifact"):
                print(f"  artifact: {rec.get('artifact')}")
    return 0 if verdict["state"] == "fresh" else 1


def _cmd_coverage(args: argparse.Namespace) -> int:
    recs = load_records(Path(args.ledger))
    cov = coverage(recs, kind=args.kind)
    if args.json:
        print(json.dumps(cov, indent=2))
        return 0
    if not cov["records"]:
        print("ledger is empty - nothing has been recorded yet")
        return 0
    print(f"records ......... {cov['records']}")
    print(f"fresh / stale ... {cov['fresh']} / {cov['stale']}")
    print(f"total API cost .. {cov['total_cost']} REST calls")
    print(f"free records .... {cov['free_records']} "
          f"(obtained without spending quota)")
    print("by source ....... " + ", ".join(
        f"{k}={v}" for k, v in cov["by_source"].items()))
    print("by kind ......... " + ", ".join(
        f"{k}={v}" for k, v in cov["by_kind"].items()))
    return 0


def recent(
    records: Iterable[dict[str, Any]],
    limit: int = 10,
    kind: Optional[str] = None,
    agent: Optional[str] = None,
    now: Optional[datetime] = None,
) -> list[dict[str, Any]]:
    """Newest records first, with freshness resolved.

    ``check`` is exact-match on a key, which assumes every agent names the same
    resource the same way. They do not: one agent files ``logs:run-123``, another
    files ``sweep:7d-failure`` covering 349 runs. Without a way to browse, an
    agent looking up its own key would miss that the work was already done. This
    is the discoverability half of the ledger.
    """
    now = now or _utcnow()
    out: list[dict[str, Any]] = []
    for rec in records:
        if kind is not None and rec.get("kind") != kind:
            continue
        if agent is not None and rec.get("agent") != agent:
            continue
        row = dict(rec)
        row["state"] = assess(rec, now)["state"]
        ts = _parse_ts(str(rec.get("ts", "")))
        row["_ts"] = ts.timestamp() if ts else 0.0
        out.append(row)
    out.sort(key=lambda r: r["_ts"], reverse=True)
    return out[: max(0, limit)]


def _cmd_recent(args: argparse.Namespace) -> int:
    recs = load_records(Path(args.ledger))
    rows = recent(recs, limit=args.limit, kind=args.kind, agent=args.agent)
    if args.json:
        for row in rows:
            row.pop("_ts", None)
        print(json.dumps(rows, indent=2))
        return 0
    if not rows:
        print("ledger is empty - nothing has been recorded yet")
        return 0
    for row in rows:
        print(f"{row.get('ts')}  {row['state']:5}  {row.get('kind'):16} "
              f"{row.get('agent')}")
        print(f"  {row.get('key')}")
        print(f"  {row.get('summary')}")
        if row.get("artifact"):
            print(f"  artifact: {row['artifact']}")
        print()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gha_pull_ledger",
        description="Track GitHub Actions data already pulled, so no agent pulls "
                    "it twice.",
    )
    p.add_argument("--ledger", default=str(DEFAULT_LEDGER),
                   help=f"ledger path (default {DEFAULT_LEDGER})")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("record", help="append a conclusion to the ledger")
    r.add_argument("--kind", required=True, help=f"one of {', '.join(KNOWN_KINDS)}")
    r.add_argument("--key", required=True,
                   help="resource identity, e.g. workflow:ci-tests.yml or pr:1290")
    r.add_argument("--summary", required=True,
                   help="the CONCLUSION, not 'I called the endpoint'")
    r.add_argument("--source", default="api", choices=SOURCES)
    r.add_argument("--cost", type=int, default=0, help="REST calls spent")
    r.add_argument("--ttl-min", type=int, default=None, dest="ttl_min",
                   help="minutes this stays valid (default per kind)")
    r.add_argument("--agent", default=os.environ.get("COMS_AGENT", "unknown"))
    r.add_argument("--status", default="ok", choices=STATUSES)
    r.add_argument("--artifact", default=None,
                   help="path to stored raw detail, if any")
    r.set_defaults(func=_cmd_record)

    c = sub.add_parser("check", help="has this been pulled, and is it still valid?")
    c.add_argument("key")
    c.add_argument("--kind", default=None)
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=_cmd_check)

    v = sub.add_parser("coverage", help="what does the ledger already cover?")
    v.add_argument("--kind", default=None)
    v.add_argument("--json", action="store_true")
    v.set_defaults(func=_cmd_coverage)

    n = sub.add_parser(
        "recent",
        help="browse newest findings - catches keys named differently by peers",
    )
    n.add_argument("--limit", type=int, default=10)
    n.add_argument("--kind", default=None)
    n.add_argument("--agent", default=None)
    n.add_argument("--json", action="store_true")
    n.set_defaults(func=_cmd_recent)
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
