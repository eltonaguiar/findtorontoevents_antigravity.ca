#!/usr/bin/env python3
"""Normalize asset-class label aliases across the pick books.

`STOCKS`, `STOCK` and `EQUITIES` all mean what the canonical vocabulary calls
`EQUITY`. Leaving them unmerged splits one asset class into two half-samples:
`alpha_engine/data/closed_picks.json` carried 35 `STOCKS` rows next to 35
`EQUITY` rows on 2026-12-06, which halves every per-class count.

Only the *values* of `asset_class` / `assetClass` keys are rewritten. Dict keys
are never touched -- `copy_trader_intel/data/leaderboard.json` legitimately uses
`"STOCKS": {...}` as an aggregate bucket key, and rewriting that would corrupt
its schema.

Frozen run artefacts are out of scope: `2026-11-14/**` and
`final_2026_11_14/**` are historical snapshots and must keep the labels their
runs produced.

Usage:
    python3 tools/normalize_asset_class.py --dry-run   # show what would change
    python3 tools/normalize_asset_class.py --write     # apply

Exit codes: 0 = nothing to do or applied, 1 = changes pending in --dry-run.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent

# alias -> canonical. Kept to the STOCKS/EQUITY family on purpose: FX/FOREX and
# COMMODITIES/COMMODITY are a separate normalization decision.
CANONICAL: Dict[str, str] = {
    "STOCKS": "EQUITY",
    "STOCK": "EQUITY",
    "EQUITIES": "EQUITY",
}

CLASS_KEYS = ("asset_class", "assetClass")

# The live pick books. Frozen archives (2026-11-14/**, final_2026_11_14/**) are
# deliberately excluded -- see the module docstring.
BOOK_GLOBS: Tuple[str, ...] = (
    "alpha_engine/data/*picks*.json",
    "copy_trader_intel/data/*.json",
    "dashboard/live_picks.json",
    "audit_dashboard/data/*picks*.json",
    "audit_dashboard/data/dashboard_data.json",
)

MARKER = "_asset_class_normalized"


def _normalize_node(node: Any, counter: Dict[str, int]) -> None:
    """Rewrite alias values in place, recursing through dicts and lists."""
    if isinstance(node, list):
        for item in node:
            _normalize_node(item, counter)
        return
    if not isinstance(node, dict):
        return

    touched = False
    for key in CLASS_KEYS:
        value = node.get(key)
        if isinstance(value, str):
            canonical = CANONICAL.get(value.strip().upper())
            if canonical:
                counter[f"{value} -> {canonical}"] = (
                    counter.get(f"{value} -> {canonical}", 0) + 1
                )
                node[key] = canonical
                touched = True
    if touched:
        node[MARKER] = True

    for value in node.values():
        _normalize_node(value, counter)


def normalize_file(path: Path, write: bool) -> Tuple[int, Dict[str, int]]:
    """Return (aliases_found, per-alias counts). Writes only when `write`."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"  SKIP {path}: {exc}")
        return 0, {}

    counter: Dict[str, int] = {}
    _normalize_node(data, counter)
    total = sum(counter.values())
    if total and write:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return total, counter


def book_paths() -> List[Path]:
    seen: Dict[Path, None] = {}
    for pattern in BOOK_GLOBS:
        for path in sorted(REPO_ROOT.glob(pattern)):
            if path.is_file():
                seen[path] = None
    return list(seen)


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true", help="apply the rewrite")
    group.add_argument("--dry-run", action="store_true", help="report only (default)")
    args = parser.parse_args(argv)
    write = bool(args.write)

    print(f"Asset-class alias normalization -- {'WRITE' if write else 'DRY RUN'}")
    print(f"canonical map: {CANONICAL}")
    print()

    grand_total = 0
    grand_by_alias: Dict[str, int] = {}
    changed_files: List[Path] = []

    for path in book_paths():
        total, counter = normalize_file(path, write)
        if not total:
            continue
        grand_total += total
        changed_files.append(path)
        for alias, count in counter.items():
            grand_by_alias[alias] = grand_by_alias.get(alias, 0) + count
        rel = path.relative_to(REPO_ROOT)
        print(f"  {rel}: {total}  {counter}")

    print()
    if not grand_total:
        print("OK: no alias labels found in the pick books.")
        return 0

    print(f"{grand_total} alias label(s) across {len(changed_files)} file(s): {grand_by_alias}")
    if not write:
        print("Dry run -- re-run with --write to apply.")
        return 1
    print("Applied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
