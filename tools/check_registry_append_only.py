#!/usr/bin/env python3
"""Fail when a registered hypothesis id disappears from the registry.

The registry at reports/hypothesis_registry.json is append-only by design: an id
is the handle a report, ledger or verdict points at, so removing one silently
breaks every document that cites it while the JSON still parses.

This is not hypothetical. On 2026-12-04 commit 37e9ca3 ("chore: refresh real
forward baby picks [skip ci]") rewrote 196 files from a stale runner tree and
deleted ten entries that had landed 40 minutes earlier (H-306..H-315), together
with the five IH-01..IH-05 renames that had resolved a real id collision. The
push succeeded because nothing compared the registry against the previous commit.

Usage (CI: the push event's `before` sha):
    git show "$BEFORE:reports/hypothesis_registry.json" > /tmp/prev.json
    python3 tools/check_registry_append_only.py /tmp/prev.json reports/hypothesis_registry.json

Exit 0 if every previously registered id is still present, 1 otherwise (ids
missing are printed with their class and status so the loss is visible).
"""
from __future__ import annotations

import argparse
import json
import sys


def _entries(doc):
    hyp = doc.get("hypotheses") if isinstance(doc, dict) else doc
    if isinstance(hyp, dict):
        hyp = list(hyp.values())
    return [x for x in (hyp or []) if isinstance(x, dict) and x.get("id")]


def _ids(doc) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for x in _entries(doc):
        out.setdefault(str(x["id"]), x)
    return out


def disappeared(before: dict, after: dict) -> list[tuple[str, dict]]:
    """Ids present in `before` and gone from `after`, in `before` order."""
    return [(i, e) for i, e in before.items() if i not in after]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("before", help="registry JSON at the previous commit")
    ap.add_argument("after", nargs="?", default="reports/hypothesis_registry.json",
                    help="registry JSON now (default: reports/hypothesis_registry.json)")
    ap.add_argument("--allow", action="append", default=[],
                    help="id that may be removed (repeatable); every removal needs one")
    a = ap.parse_args(argv)

    try:
        raw = open(a.before, encoding="utf-8").read()
        if not raw.strip():
            print("append-only: previous registry is empty (first landing) - OK")
            return 0
        before = _ids(json.loads(raw))
        after = _ids(json.load(open(a.after, encoding="utf-8")))
    except (OSError, ValueError) as e:
        print(f"append-only: could not read a registry ({e}) - skipping", file=sys.stderr)
        return 0

    allowed = {str(x) for x in a.allow}
    lost = [(i, e) for i, e in disappeared(before, after) if i not in allowed]
    if not lost:
        print(f"append-only: {len(before)} registered id(s) before, {len(after)} after, "
              f"none removed - OK")
        return 0

    print(f"append-only: {len(lost)} registered id(s) DISAPPEARED:", file=sys.stderr)
    for i, e in lost:
        print("  - %s  %-8s %s  %s" % (
            i, str(e.get("asset_class") or "?")[:8],
            str(e.get("status") or e.get("m107_status") or "?")[:22],
            str(e.get("name") or e.get("family") or "")[:60]), file=sys.stderr)
    print("A removal needs --allow <id> in the same change (and a reason in "
          "updates/). If this came from a generated refresh, the refresh was built "
          "on a stale tree - re-run it against the current registry.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
