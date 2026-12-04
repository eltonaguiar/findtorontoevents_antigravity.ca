#!/usr/bin/env python3
"""Raise a COMS alarm when the hourly lab records a NEW hold overrun.

The scorecard's hold clock counts, per book, how many picks closed later than
that row's own `max_hold_h`. That is the check that answers "did this book exit
on the clock it booked?" — but a counter buried in a markdown table is not a
signal. Nobody is watching PERFORMANCE.md at 01:40Z, and a book that silently
runs long is not the experiment it claims to be.

This tool compares the current hold clock against the last state it saw and
publishes only when a book's overrun count *increases*. A retained counter is
last-writer-wins, so re-publishing an unchanged count every hour would be noise;
an increase is a fact about the ledger.

Usage:
  python3 tools/hourly_lab_alarm.py --dry-run     # show what would be published
  python3 tools/hourly_lab_alarm.py               # publish if a new overrun exists

Exit codes: 0 = nothing to do or published OK, 1 = publish failed.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LAB = REPO / "reports" / "hourly_edge_lab"
PERF = LAB / "performance.json"
RESOLVED = LAB / "resolved.jsonl"
STATE = LAB / "alarm_state.json"
AUTHOR = "buffy"


def _load(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _resolved_rows(path: Path) -> list[dict]:
    rows = []
    try:
        for line in path.read_text().splitlines():
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    except FileNotFoundError:
        pass
    return rows


def offenders(rows: list[dict], book: str) -> list[dict]:
    """Closed rows of one book that closed after their own hold limit.

    0.02 h (about one minute) of slack: a time exit is stamped on the first bar
    at or after the deadline, so a bar-stamped exit must not read as a breach.
    """
    out = []
    for r in rows:
        if (r.get("book") or "g1") != book or r.get("hours") is None:
            continue
        limit = r.get("max_hold_h")
        if limit is None:
            continue
        if float(r["hours"]) > float(limit) + 0.02:
            out.append(r)
    return out


def alarm_payload(book: str, new_count: int, total: int, rows: list[dict],
                  now: datetime) -> str:
    L = [f"# Hold-clock alarm — {now.strftime('%Y-%m-%dT%H:%MZ')}", ""]
    L.append(f"**{book}**: +{new_count} new overrun(s), {total} total. "
             f"A pick closed later than the hold that book booked.")
    L.append("")
    L.append("| pick | family | class | hours held | booked hold | exit |")
    L.append("|---|---|---|---:|---:|---|")
    for r in rows[-10:]:
        L.append(f"| {r.get('pick_id')} | {r.get('family')} | {r.get('asset_class')} | "
                 f"{float(r['hours']):.2f} | {float(r['max_hold_h']):g} h | "
                 f"{r.get('exit_reason')} |")
    L.append("")
    L.append("An EQUITY hold that expires while the market is shut can only fill at the "
             "next bar, so a legitimate overrun is expected there; crypto and FX are not "
             "excused by market hours.")
    L.append("")
    L.append("paper only · no orders · no capital · money_ready: false")
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--perf", default=str(PERF))
    ap.add_argument("--resolved", default=str(RESOLVED))
    ap.add_argument("--state", default=str(STATE))
    ap.add_argument("--broker", default="192.168.2.52")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="publish the current counts even if they did not increase")
    args = ap.parse_args()

    now = datetime.now(timezone.utc)
    perf = _load(Path(args.perf), {})
    clock = perf.get("hold_clock") or {}
    state_path = Path(args.state)
    state = _load(state_path, {"breaches": {}})
    prior = state.get("breaches") or {}

    bumped = {}
    for book, hc in sorted(clock.items()):
        total = int(hc.get("breaches") or 0)
        was = int(prior.get(book, 0))
        if total > was:
            bumped[book] = (total - was, total)

    if args.force:
        for book, hc in sorted(clock.items()):
            total = int(hc.get("breaches") or 0)
            if total:
                bumped.setdefault(book, (0, total))

    if not bumped:
        print(f"no new hold overruns ({sum(int(h.get('breaches') or 0) for h in clock.values())} "
              f"total across {len(clock)} book(s))")
        state["breaches"] = {b: int(hc.get("breaches") or 0) for b, hc in clock.items()}
        state["checked_utc"] = now.isoformat()
        if not args.dry_run:
            state_path.write_text(json.dumps(state, indent=2))
        return 0

    rows = _resolved_rows(Path(args.resolved))
    published_all = True
    for book, (delta, total) in bumped.items():
        payload = alarm_payload(book, delta, total, offenders(rows, book), now)
        topic = f"notes/hourly-paper/{now.strftime('%Y-%m-%d')}/{AUTHOR}/alerts"
        if args.dry_run:
            print(f"[dry-run] would publish {topic}\n")
            print(payload)
        else:
            from hourly_lab_coms import publish  # local import: tests can stub it
            if not publish(topic, payload, args.broker, args.port):
                published_all = False

    if published_all and not args.dry_run:
        state["breaches"] = {b: int(hc.get("breaches") or 0) for b, hc in clock.items()}
        state["checked_utc"] = now.isoformat()
        state_path.write_text(json.dumps(state, indent=2))
    return 0 if published_all else 1


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
