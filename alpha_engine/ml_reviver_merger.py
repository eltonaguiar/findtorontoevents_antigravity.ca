#!/usr/bin/env python3
"""
Merge ML Reviver picks into alpha_engine/data/active_picks.json.

Standalone script that can be called from the workflow or CLI.
Reads ml_reviver_picks.json and merges into active_picks.json through the
single-owner store (alpha_engine.active_picks_store). The store holds a file
lock and replaces only this producer's slice, preserving rows written by the
other workflows that share active_picks.json. The previous direct whole-file
write dropped every foreign pick merged in the same hour.

Safety gates (2026-12-26):
- The merge is gated on the reviver's DISABLED kill switch
  (ml_strategy_reviver.is_reviver_enabled, ML_REVIVER_ENABLED=1). The reviver
  writes NOTHING when disabled, so without this gate the merger re-read a stale
  committed ml_reviver_picks.json and re-merged July-dated picks every 2 hours.
- Incoming picks are expired by age before the merge (prune_active_picks
  .is_expired): a pick past its expires_at / max hold is never written back.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Running as `python alpha_engine/ml_reviver_merger.py` puts alpha_engine/ on
# sys.path, not the repo root, so make the package importable either way.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine.active_picks_store import merge_write  # noqa: E402
from alpha_engine.prune_active_picks import is_expired  # noqa: E402

DATA_DIR = Path(__file__).resolve().parent / "data"
REVIVER_PATH = DATA_DIR / "ml_reviver_picks.json"

OWNER = "ml_strategy_reviver"


def _reviver_enabled() -> bool:
    """The reviver's own DISABLED flag; shared so the two cannot drift.

    Fail-closed: if the reviver module cannot be imported, do NOT merge.
    """
    try:
        from alpha_engine.ml_strategy_reviver import is_reviver_enabled
    except Exception:
        return False
    return is_reviver_enabled()


def merge_reviver_picks(now: datetime | None = None) -> int:
    if not _reviver_enabled():
        print("ML Reviver is DISABLED (ML_REVIVER_ENABLED != 1); not merging.")
        return 0

    if not REVIVER_PATH.exists():
        print("No reviver picks to merge.")
        return 0

    with open(REVIVER_PATH) as f:
        reviver_picks = json.load(f)

    if not reviver_picks:
        print("Reviver returned empty picks.")
        return 0

    now = now or datetime.now(timezone.utc)
    fresh = [p for p in reviver_picks if not is_expired(p, now)]
    expired = len(reviver_picks) - len(fresh)
    if expired:
        print(f"Expired {expired} reviver picks by age; keeping {len(fresh)}.")
    if not fresh:
        print("All reviver picks are expired; nothing to merge.")
        return 0

    for p in fresh:
        p["category"] = "CRYPTO"
        p["asset_class"] = "CRYPTO"

    stats = merge_write(owner=OWNER, incoming=fresh)
    print(
        f"Merged {stats['rows_owned']} reviver picks into active_picks.json "
        f"(owner={OWNER}, duplicates={stats['duplicates_collapsed']}, "
        f"foreign preserved={stats['foreign_preserved']}, total={stats['total_rows']})"
    )
    return stats["rows_owned"]


if __name__ == "__main__":
    merge_reviver_picks()
