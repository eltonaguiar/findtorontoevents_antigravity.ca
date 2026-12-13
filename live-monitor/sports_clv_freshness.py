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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hours", type=int, default=25)
    ap.add_argument("--min-rows", type=int, default=1)
    ap.add_argument("--bookmaker", default="pinnacle",
                    help="book whose rows count (default pinnacle); '' to disable")
    ap.add_argument("--any-book", action="store_true",
                    help="ignore bookmaker (the 2026-05-09 report's exact query)")
    ap.add_argument("--json", action="store_true", help="print JSON only")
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

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(json.dumps(result, indent=2))
        if not result["ok"]:
            print("::error title=CLV pipeline stale::%s" % result["message"])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
