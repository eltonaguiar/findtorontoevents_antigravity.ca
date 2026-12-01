#!/usr/bin/env python3
"""Rewrite JSON files that contain bare NaN / Infinity tokens into strict JSON.

WHY THIS EXISTS
---------------
`tools/feature_signals/orchestrator.py` now writes strict JSON, but the file it
already committed to `main` still contains three bare `NaN` tokens, which fails
the deployable-static-tree check on every CI run:

    audit_dashboard/data/feature_signals_latest.json: not strict JSON (NaN)

This tool fixes such files in place. It is deliberately conservative:

  - it only touches files that actually contain a non-strict token
  - it replaces NaN / Infinity / -Infinity with null
  - it re-serialises with `allow_nan=False`, so a second pass is a no-op
  - `--dry-run` reports without writing

Usage
    python3 tools/sanitize_json_nan.py --dry-run audit_dashboard/data/feature_signals_latest.json
    python3 tools/sanitize_json_nan.py audit_dashboard/data/feature_signals_latest.json
    python3 tools/sanitize_json_nan.py --scan audit_dashboard/data
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BAD_TOKEN = re.compile(r"(?<![\w\"])(NaN|-?Infinity)(?![\w\"])")


def sanitize_value(obj):
    if isinstance(obj, float):
        if obj != obj or obj in (float("inf"), float("-inf")):
            return None
        return obj
    if isinstance(obj, dict):
        return {k: sanitize_value(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_value(v) for v in obj]
    return obj


def process(path: Path, dry_run: bool) -> tuple[str, int]:
    """Return (status, tokens_replaced)."""
    text = path.read_text(encoding="utf-8", errors="ignore")
    hits = len(BAD_TOKEN.findall(text))
    if hits == 0:
        return "clean", 0
    if dry_run:
        return "would-fix", hits
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        return f"unparseable: {exc}", hits
    fixed = json.dumps(sanitize_value(payload), indent=2, allow_nan=False)
    path.write_text(fixed, encoding="utf-8")
    return "fixed", hits


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", help="JSON files to check")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--scan", help="directory to scan for *.json")
    args = ap.parse_args(argv)

    targets = [Path(p) for p in args.paths]
    if args.scan:
        targets += sorted(Path(args.scan).rglob("*.json"))

    if not targets:
        ap.print_help()
        return 2

    bad = 0
    for p in targets:
        if not p.exists():
            print(f"  MISSING  {p}")
            bad += 1
            continue
        status, hits = process(p, args.dry_run)
        if status != "clean":
            bad += 1
            print(f"  {status:12s} {p}  ({hits} non-strict token(s))")
        else:
            print(f"  clean        {p}")

    print(f"\n{bad} file(s) needing attention of {len(targets)} checked")
    return 1 if (bad and not args.dry_run) else 0


if __name__ == "__main__":
    sys.exit(main())
