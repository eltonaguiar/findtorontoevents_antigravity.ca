#!/usr/bin/env python3
"""
Merge ML Reviver picks into alpha_engine/data/active_picks.json.

Standalone script that can be called from the workflow or CLI.
Reads ml_reviver_picks.json and merges into active_picks.json through the
single-owner store (alpha_engine.active_picks_store). The store holds a file
lock and replaces only this producer's slice, preserving rows written by the
other workflows that share active_picks.json. The previous direct whole-file
write dropped every foreign pick merged in the same hour.
"""
import json
import sys
from pathlib import Path

# Running as `python alpha_engine/ml_reviver_merger.py` puts alpha_engine/ on
# sys.path, not the repo root, so make the package importable either way.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine.active_picks_store import merge_write  # noqa: E402

DATA_DIR = Path(__file__).resolve().parent / "data"
REVIVER_PATH = DATA_DIR / "ml_reviver_picks.json"

OWNER = "ml_strategy_reviver"


def merge_reviver_picks() -> int:
    if not REVIVER_PATH.exists():
        print("No reviver picks to merge.")
        return 0

    with open(REVIVER_PATH) as f:
        reviver_picks = json.load(f)

    if not reviver_picks:
        print("Reviver returned empty picks.")
        return 0

    for p in reviver_picks:
        p["category"] = "CRYPTO"
        p["asset_class"] = "CRYPTO"

    stats = merge_write(owner=OWNER, incoming=reviver_picks)
    print(
        f"Merged {stats['rows_owned']} reviver picks into active_picks.json "
        f"(owner={OWNER}, duplicates={stats['duplicates_collapsed']}, "
        f"foreign preserved={stats['foreign_preserved']}, total={stats['total_rows']})"
    )
    return stats["rows_owned"]


if __name__ == "__main__":
    merge_reviver_picks()
