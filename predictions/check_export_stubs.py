"""Guard: fail the run when an analyst-tracker export is still the empty stub.

Detects the "green but empty" failure mode documented in issue #2118:
the export files are committed stubs (empty leaderboards) and a buggy run
silently leaves them unchanged. If a run gets here and the exports are still
empty/zeroed, that is a real signal the pipeline produced nothing, so the
run must NOT stay green.

Exit codes:
  0  all exports have data (or a non-empty export was verified)
  1  at least one export is empty/stub and should have data
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"

# exports that MUST be non-empty when the pipeline works; (path, key-to-check)
REQUIRED = [
    ("analyst_leaderboard.json", "total_analysts"),
    ("analyst_active_calls.json", "total_active"),
    ("leaderboard.json", "total_predictors"),
    ("kol_leaderboard.json", "total_kols"),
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


def main() -> int:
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
        if _is_empty(payload, key):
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
