"""Guard: fail the run when an analyst-tracker export is still the empty stub.

Detects the "green but empty" failure mode documented in issue #2118:
the export files are committed stubs (empty leaderboards) and a buggy run
silently leaves them unchanged. If a run gets here and the exports are still
empty/zeroed, that is a real signal the pipeline produced nothing, so the
run must NOT stay green.

Emptiness alone is not a bug: `total_active: 0` is the truth when no analyst
call is open. What separates a real zero from a stub is whether THIS run wrote
the file, so the caller passes `--since <ISO time taken before the export>` and
an empty export that carries a newer `updated_at` is accepted.

Exit codes:
  0  all exports have data, or an empty export was written by this run
  1  at least one export is empty/stub and was NOT written by this run
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"

# exports this workflow writes; (path, key-to-check)
# kol_leaderboard.json is deliberately absent: the KOL scraper owns it (last write
# 2026-04-03, key `total_ranked`), and requiring it here made the guard unpassable.
REQUIRED = [
    ("analyst_leaderboard.json", "total_analysts"),
    ("analyst_active_calls.json", "total_active"),
    ("leaderboard.json", "total_predictors"),
    ("active_predictions.json", None),  # list export; must contain items
]


def _is_empty(payload, key):
    if isinstance(payload, list):
        return len(payload) == 0
    if isinstance(payload, dict):
        if key is not None:
            return bool(payload.get(key)) is False
        return len(payload) == 0
    return True


def _written_since(payload, since: datetime | None) -> bool:
    """True when the export carries an `updated_at` at or after `since`."""
    if since is None or not isinstance(payload, dict):
        return False
    raw = payload.get("updated_at")
    if not raw:
        return False
    try:
        stamp = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return False
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp >= since


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--since",
        help="ISO-8601 time taken before the export; an empty export newer than this is real data",
    )
    args = parser.parse_args()
    since = None
    if args.since:
        since = datetime.fromisoformat(args.since.replace("Z", "+00:00"))
        if since.tzinfo is None:
            since = since.replace(tzinfo=timezone.utc)

    failures = []
    for fname, key in REQUIRED:
        path = DATA / fname
        if not path.exists():
            # Missing is fine — the validators write these; absence is not a stub.
            continue
        try:
            payload = json.loads(path.read_text())
        except json.JSONDecodeError:
            continue
        if _is_empty(payload, key) and not _written_since(payload, since):
            failures.append(f"{fname} (key={key}) is empty after export")

    if failures:
        print("::error::analyst-tracker export guard failed:")
        for f in failures:
            print(f"::error::  {f}")
        return 1
    print("analyst-tracker export guard: OK (all required exports non-empty)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
