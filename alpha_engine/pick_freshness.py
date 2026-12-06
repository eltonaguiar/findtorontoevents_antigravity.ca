#!/usr/bin/env python3
"""Stamp picks with their OWN creation time so age-based expiry is honest.

The defect this exists for (2026-12-06)
---------------------------------------
`copy_trader_intel` publishes clone picks whose `timestamp` / `entry_time` is the
**source trader's** position-open time, not the time we started tracking it. A
real example from `active_picks.json`:

    id          clone_hl_copy_whale_433roi::RENDERUSDT::2026-03-19_1150
    timestamp   2026-03-19T11:50:50.918967+00:00
    entry_date  2026-03-19
    created_at  (absent)
    expires_at  (absent)

`prune_active_picks.is_expired()` reads `timestamp` and applies
`MAX_HOLD_HOURS["CRYPTO"] = 48`. The pick therefore looks ~8 months old the
instant it is merged, so the very next prune run archives all 48 of them — which
is exactly what commit `635d89feaa28` did at 2026-12-06 02:56:44Z ("resolved 0
picks", 48 copy_trader picks gone). The picks were never stale; the field meant
something else.

What "fresh" means here
-----------------------
A pick is fresh from when it entered our book. So:

  * `created_at`  <- now, if absent (the pick's own creation time)
  * `expires_at`  <- created_at + the asset class hold window, if absent
  * `source_timestamp` <- the original `timestamp`, preserved for provenance

`timestamp`, `entry_time` and `entry_date` are NOT rewritten: they are the
source signal's history and other consumers depend on them.

Generalising: any producer that re-publishes a historical signal (clone picks,
backfilled picks, imported trader positions) needs this stamp, or the pruner will
delete its output. Stamping is idempotent, so it is safe to run on every pass.

Usage
-----
    python alpha_engine/pick_freshness.py --file copy_trader_intel/data/active_picks.json
    python alpha_engine/pick_freshness.py --file ... --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Single source of truth for hold windows: the pruner that enforces them.
# Imported rather than duplicated so the two cannot drift.
try:  # pragma: no cover - import shape only
    from alpha_engine.prune_active_picks import (
        DEFAULT_MAX_HOLD_HOURS,
        MAX_HOLD_HOURS,
    )
except ImportError:  # pragma: no cover - direct script invocation
    REPO_ROOT = Path(__file__).resolve().parent.parent
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from alpha_engine.prune_active_picks import (
        DEFAULT_MAX_HOLD_HOURS,
        MAX_HOLD_HOURS,
    )


def parse_dt(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def hold_hours(asset_class):
    return MAX_HOLD_HOURS.get((asset_class or "").upper(), DEFAULT_MAX_HOLD_HOURS)


def stamp_pick(pick, now=None):
    """Give one pick its own created_at/expires_at. Returns True if changed.

    Idempotent: a pick that already has both fields is left alone, so running
    this on every pipeline pass cannot keep pushing expiry into the future.
    """
    if not isinstance(pick, dict):
        return False
    now = now or datetime.now(timezone.utc)
    changed = False

    if pick.get("timestamp") and not pick.get("source_timestamp"):
        pick["source_timestamp"] = pick["timestamp"]
        changed = True

    created = parse_dt(pick.get("created_at"))
    if created is None:
        created = now
        pick["created_at"] = created.isoformat()
        changed = True

    if parse_dt(pick.get("expires_at")) is None:
        pick["expires_at"] = (
            created + timedelta(hours=hold_hours(pick.get("asset_class")))
        ).isoformat()
        changed = True

    return changed


def stamp_picks(picks, now=None):
    """Stamp a list in place. Returns (total, changed)."""
    total = changed = 0
    for pick in picks:
        total += 1
        if stamp_pick(pick, now=now):
            changed += 1
    return total, changed


def stamp_file(path, now=None, dry_run=False):
    """Stamp a JSON file holding a list of picks. Returns (total, changed)."""
    path = Path(path)
    with path.open(encoding="utf-8") as handle:
        picks = json.load(handle)
    if not isinstance(picks, list):
        raise ValueError("%s does not hold a list of picks" % path)
    total, changed = stamp_picks(picks, now=now)
    if changed and not dry_run:
        with path.open("w", encoding="utf-8") as handle:
            json.dump(picks, handle, indent=2)
    return total, changed


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Stamp picks with their own created_at/expires_at."
    )
    parser.add_argument("--file", action="append", required=True, help="JSON pick file")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    status = 0
    for name in args.file:
        path = Path(name)
        if not path.exists():
            print("pick_freshness: %s not found -- skipped" % name)
            continue
        total, changed = stamp_file(path, dry_run=args.dry_run)
        verb = "would stamp" if args.dry_run else "stamped"
        print("pick_freshness: %s: %d picks, %s %d" % (name, total, verb, changed))
    return status


if __name__ == "__main__":
    sys.exit(main())
