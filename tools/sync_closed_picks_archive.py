#!/usr/bin/env python3
"""Append rows from the hot closed-picks ledger to an append-only JSONL archive.

Used by .github/workflows/closed-picks-archive-sync.yml to keep full closed-pick
history in the external archive repo (eltonaguiar/findtorontoevents_antigravity.ca-
archive-2026-05-23). The hot ledger is trimmed to CLOSED_PICKS_RETENTION rows;
this script snapshots every row it sees so rows rotated out of the ledger are
still kept in the archive.

Dedupe: a row is skipped when its key is already in the archive.
  - id:<id> when the row has a non-empty id
  - dk:<dedup_key> when it has emitter_dedup's dedup_key
  - h:<sha256 of canonical JSON> otherwise
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def row_key(row: dict) -> str:
    rid = str(row.get("id") or "").strip()
    if rid:
        return "id:" + rid
    dk = str(row.get("dedup_key") or "").strip()
    if dk:
        return "dk:" + dk
    canonical = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "h:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def append_rows(hot_path: Path, archive_path: Path) -> tuple[int, int]:
    """Append hot rows missing from archive_path. Returns (added, total_hot)."""
    data = json.loads(hot_path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("picks") or data.get("closed_picks") or []
    if not isinstance(data, list):
        raise SystemExit(f"sync_closed_picks_archive: {hot_path} is not a row list")

    seen: set[str] = set()
    if archive_path.exists():
        with archive_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict):
                    seen.add(row_key(row))

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    added = 0
    with archive_path.open("a", encoding="utf-8") as fh:
        for row in data:
            if not isinstance(row, dict):
                continue
            key = row_key(row)
            if key in seen:
                continue
            seen.add(key)
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            fh.write("\n")
            added += 1
    return added, len(data)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hot", default="alpha_engine/data/closed_picks.json",
                    help="hot closed-picks JSON ledger")
    ap.add_argument("--archive", required=True,
                    help="append-only JSONL archive file to create/append")
    args = ap.parse_args()
    added, total = append_rows(Path(args.hot), Path(args.archive))
    print(f"sync_closed_picks_archive: {added} new row(s) from {total} hot row(s) -> {args.archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
