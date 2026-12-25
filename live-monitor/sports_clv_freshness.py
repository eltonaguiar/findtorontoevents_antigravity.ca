#!/usr/bin/env python3
"""sports_clv_freshness.py — make the CLV pipeline's death loud.

`reports/sports_clv_pipeline_gap_2026-05-09.md` recorded the whole failure
mode: `lm_sports_clv` stopped receiving rows on 2026-02-12, and the refresh
workflow stayed green for 86 days because the scraper exits 0 when its
dependency is missing. A green check that cannot go red is not a check.

This is the assertion that can go red: at least N rows written in the last
H hours, counted the way the 2026-05-09 report counted them.

    SELECT COUNT(*) FROM lm_sports_clv
     WHERE last_updated >= NOW() - INTERVAL 25 HOUR

Defaults are the report's (25 h, > 0 rows), narrowed to the sharp book
because the whole point of the closing capture is Pinnacle: rows from any
soft book would satisfy "> 0" while the venue guard still had nothing to
read. `--any-book` restores the report's exact query.

Exit codes: 0 fresh, 1 stale, 2 could not check (fail closed).

Usage:
    python3 live-monitor/sports_clv_freshness.py
    python3 live-monitor/sports_clv_freshness.py --hours 25 --min-rows 1 --any-book
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, Optional

FRESHNESS_SQL = (
    "SELECT COUNT(*) AS n, MIN(last_updated) AS oldest, MAX(last_updated) AS newest "
    "FROM lm_sports_clv WHERE last_updated >= NOW() - INTERVAL %s HOUR%s"
)

BOOK_CLAUSE = " AND bookmaker_key = %s"

# When a capture report is available, these thresholds decide the verdict:
#   events_listed == 0  → odds feed / event universe is dead
#   events_listed > 0 & events_in_window == 0 → no closable events right now (e.g. holiday)
#   events_in_window > 0 → writer should have captured, likely dead
DEAD_FEED_THRESHOLD = 0          # events_listed == 0 means the feed is dead
DEAD_WRITER_THRESHOLD = 1        # events_in_window > 0 means writer is dead
NO_CLOSABLE_EVENTS_WARN = True   # events_listed > 0 & events_in_window == 0 → warn+pass


def build_query(hours: int, bookmaker: Optional[str]) -> tuple:
    """Return (sql, params). Kept separate so the SQL is unit-testable."""
    if hours <= 0:
        raise ValueError("hours must be positive")
    clause = BOOK_CLAUSE if bookmaker else ""
    params = [int(hours)]
    if bookmaker:
        params.append(bookmaker)
    return FRESHNESS_SQL % ("%s", clause), tuple(params)


def evaluate(counts: Dict[str, Any], min_rows: int,
             hours: int, bookmaker: Optional[str]) -> Dict[str, Any]:
    """Pure verdict from a row-count dict — no DB, no clock."""
    n = int(counts.get("n") or 0)
    ok = n >= min_rows
    return {
        "ok": ok,
        "rows": n,
        "min_rows": min_rows,
        "window_hours": hours,
        "bookmaker": bookmaker or "any",
        "oldest_in_window": str(counts.get("oldest") or ""),
        "newest": str(counts.get("newest") or ""),
        "verdict": "fresh" if ok else "stale",
        "message": (
            "%d row(s) in the last %dh (>= %d required)" % (n, hours, min_rows)
            if ok else
            "CLV pipeline silent failure — %d row(s) in the last %dh, %d required"
            % (n, hours, min_rows)
        ),
    }


def _report_events(report: Dict[str, Any]) -> tuple:
    """(events_listed, events_in_window, next_event) from a capture report.

    The producer writes per-sport counts in ``sports`` and only some of them in
    ``totals`` (events_in_window yes, events_listed no), so prefer totals when
    present and fall back to summing the per-sport entries. Reading a
    top-level ``events_listed`` would always be 0 and mislabel a holiday as a
    dead feed.
    """
    totals = report.get("totals") or {}
    sports = report.get("sports") or []
    listed = totals.get("events_listed")
    in_window = totals.get("events_in_window")
    if listed is None:
        listed = sum(int(s.get("events_listed") or 0) for s in sports)
    if in_window is None:
        in_window = sum(int(s.get("events_in_window") or 0) for s in sports)
    next_event = totals.get("next_event_utc") or ""
    if not next_event:
        stamps = [s.get("next_event_utc") for s in sports if s.get("next_event_utc")]
        next_event = min(stamps) if stamps else ""
    return int(listed or 0), int(in_window or 0), next_event


def freshness_from_report(counts: Dict[str, Any],
                          report: Dict[str, Any]) -> Dict[str, Any]:
    """Upgrade a pure row-count verdict using a capture report.

    The counts dict has: n (row count from DB), oldest, newest.
    The report dict is the producer's JSON (sports[] + totals).

    Returns a dict with the same shape as evaluate() but with the
    report-informed verdict/message.
    """
    n = int(counts.get("n") or 0)
    events_listed, events_in_window, next_event = _report_events(report)

    # If the count already says fresh, nothing to upgrade
    if n >= 1:  # min_rows default is 1
        return {"ok": True, "rows": n, "min_rows": 1,
                "window_hours": 25, "bookmaker": "pinnacle",
                "oldest_in_window": str(counts.get("oldest") or ""),
                "newest": str(counts.get("newest") or ""),
                "verdict": "fresh",
                "message": "%d row(s) in the last 25h (>= 1 required)" % n}

    if events_listed == 0:
        # The odds feed / event universe returned nothing.
        # This is a hard failure — we can't even see events to capture.
        return {
            "ok": False,
            "rows": n,
            "min_rows": 1,
            "window_hours": 25,
            "bookmaker": "pinnacle",
            "oldest_in_window": str(counts.get("oldest") or ""),
            "newest": str(counts.get("newest") or ""),
            "verdict": "stale",
            "message": ("CLV pipeline stale — 0 Pinnacle rows in the last 25h, "
                        "and capture report shows 0 events listed; "
                        "odds feed / event universe appears dead."),
        }

    if events_in_window == 0:
        # There are events in the universe, but none are within the
        # 15-min close window right now (e.g. holiday break, no games).
        # Warn but pass — the writer is NOT dead, just no closable events.
        warn_msg = ("CLV pipeline stale — 0 Pinnacle rows in the last 25h, "
                    "but capture report has %d events listed with 0 in-window; "
                    "no closable events available at this time" % events_listed)
        if next_event:
            warn_msg += "; next event available at %s" % next_event
        return {
            "ok": True,  # pass with warning
            "rows": n,
            "min_rows": 1,
            "window_hours": 25,
            "bookmaker": "pinnacle",
            "oldest_in_window": str(counts.get("oldest") or ""),
            "newest": str(counts.get("newest") or ""),
            "verdict": "fresh",  # pass, but with ::warning below
            "message": warn_msg,
            "warning": True,
        }

    # events_in_window > 0 but rows < 1 -> writer is dead, events should have been captured
    return {
        "ok": False,
        "rows": n,
        "min_rows": 1,
        "window_hours": 25,
        "bookmaker": "pinnacle",
        "oldest_in_window": str(counts.get("oldest") or ""),
        "newest": str(counts.get("newest") or ""),
        "verdict": "stale",
        "message": ("CLV pipeline stale — 0 Pinnacle rows in the last 25h, "
                    "but capture report has %d events in-window; "
                    "writer appears dead, not just idle." % events_in_window),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hours", type=int, default=25)
    ap.add_argument("--min-rows", type=int, default=1)
    ap.add_argument("--bookmaker", default="pinnacle",
                    help="book whose rows count (default pinnacle); '' to disable")
    ap.add_argument("--any-book", action="store_true",
                    help="ignore bookmaker (the 2026-05-09 report's exact query)")
    ap.add_argument("--json", action="store_true", help="print JSON only")
    ap.add_argument("--report", default=None,
                    help="Path to capture report JSON (from sports-clv-capture job)")
    args = ap.parse_args(argv)

    book = None if args.any_book else (args.bookmaker or None)
    sql, params = build_query(args.hours, book)

    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import sports_clv_writer as w  # noqa: E402

        conn = w.connect()
        try:
            cur = conn.cursor()
            cur.execute(sql, params)
            row = cur.fetchone()
        finally:
            conn.close()
    except SystemExit as e:  # missing credential / pymysql
        print("::error::freshness check could not run: %s" % e)
        return 2
    except Exception as e:
        print("::error::freshness check could not run: %s" % e)
        return 2

    counts = {"n": row[0], "oldest": row[1], "newest": row[2]} if row else {"n": 0}
    result = evaluate(counts, args.min_rows, args.hours, book)

    # If a capture report is available, upgrade the verdict with report context
    report_path = args.report
    if report_path:
        try:
            with open(report_path, "r") as fh:
                report = json.load(fh)
            report_upgrade = freshness_from_report(counts, report)
            # The report can only relax a stale count (no-closable-events) or
            # sharpen its message (dead feed / dead writer); a fresh count stays.
            if not result["ok"]:
                result = report_upgrade
        except Exception as e:
            # Report unavailable — fall back to pure count behavior (fail closed)
            print("::warning::freshness report could not be read: %s" % e)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(json.dumps(result, indent=2))
        if not result["ok"]:
            print("::error title=CLV pipeline stale::%s" % result["message"])
        if result.get("warning"):
            print("::warning title=CLV no-closable-events::%s" % result["message"])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
