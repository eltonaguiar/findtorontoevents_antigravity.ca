#!/usr/bin/env python3
"""Backfill a missing ``asset_class`` on closed picks, using the repo's own classifier.

Why (2026-12-06)
----------------
`alpha_engine/data/closed_picks.json` carried **1798 of 2235 rows (80.45%)** with
no `asset_class`, so every per-class statistic derived from that file silently
dropped four rows in five instead of reporting them as unclassified.

`alpha_engine/outcome_resolver._resolve_asset_class()` already computes the class
for win/loss threshold gating -- it just never persisted it onto the row it
closed. This tool repairs the existing rows with that same function (no new
heuristics, no invented data) and the resolver now stamps going forward.

Provenance: backfilled rows get ``_asset_class_source = "backfill_2026-12-06"``
so a later audit can tell a measured class from a reconstructed one. The tool is
idempotent and never overwrites an existing non-empty ``asset_class``.

Usage:
    python3 tools/backfill_asset_class.py --dry-run
    python3 tools/backfill_asset_class.py
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

CLOSED_PICKS = REPO_ROOT / "alpha_engine" / "data" / "closed_picks.json"
SOURCE_MARK = "backfill_2026-12-06"


def _blank(value: Any) -> bool:
    return not str(value or "").strip()


def _resolve_from_classifier(symbol: str) -> str:
    """Fallback for environments without pandas (outcome_resolver imports it).

    Mirrors the suffix rules that take precedence in the resolver, then defers to
    the repo's canonical classifier module.
    """
    sym = str(symbol or "")
    if sym.endswith("=X"):
        return "FOREX"
    if sym.endswith("=F"):
        return "COMMODITY"
    try:
        from audit_trail.asset_classification import (
            is_commodity, is_crypto, is_equity, is_forex,
        )
    except ImportError:
        return ""
    if is_forex(sym):
        return "FOREX"
    if is_commodity(sym):
        return "COMMODITY"
    if is_crypto(sym):
        return "CRYPTO"
    if is_equity(sym):
        return "EQUITY"
    return ""


def _class_resolver():
    """The resolver's own classifier when importable, else the stdlib fallback."""
    try:
        from alpha_engine.outcome_resolver import _resolve_asset_class
        return _resolve_asset_class
    except ImportError:  # outcome_resolver imports pandas at module scope
        return lambda row: _resolve_from_classifier(row.get("symbol", ""))


def backfill(rows: List[dict], dry_run: bool) -> Dict[str, Any]:
    _resolve_asset_class = _class_resolver()

    filled = 0
    unresolved = 0
    already = 0
    by_class: Counter = Counter()
    samples: List[dict] = []

    for row in rows:
        if not isinstance(row, dict):
            continue
        if not _blank(row.get("asset_class")):
            already += 1
            continue
        try:
            resolved = _resolve_asset_class(row)
        except Exception:
            resolved = ""
        if not resolved:
            unresolved += 1
            continue
        by_class[resolved] += 1
        filled += 1
        if len(samples) < 10:
            samples.append({"symbol": row.get("symbol"), "asset_class": resolved})
        if not dry_run:
            row["asset_class"] = resolved
            row["_asset_class_source"] = SOURCE_MARK

    return {
        "rows": len(rows),
        "already_classified": already,
        "filled": filled,
        "unresolved": unresolved,
        "by_class": dict(by_class.most_common()),
        "samples": samples,
        "dry_run": dry_run,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Backfill missing asset_class on closed picks")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--file", default=str(CLOSED_PICKS))
    args = ap.parse_args()

    path = Path(args.file)
    if not path.exists():
        print(f"{path} not found", file=sys.stderr)
        return 2

    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)
    if not isinstance(rows, list):
        print(f"{path} is not a JSON list", file=sys.stderr)
        return 2

    stats = backfill(rows, args.dry_run)
    print(json.dumps(stats, indent=2, default=str))

    if args.dry_run:
        print("\n[DRY-RUN] no changes written")
        return 0
    if not stats["filled"]:
        print("\nNothing to backfill.")
        return 0

    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=2, default=str)
    tmp.replace(path)
    print(f"\nBackfilled {stats['filled']} rows -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
