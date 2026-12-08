#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""quarantine_row_identity_conflicts.py -- enforce closed-pick row identity.

Moves every closed-pick row whose id embeds a symbol that disagrees with its
payload ``symbol`` into ``alpha_engine/data/row_identity_quarantine.json`` and
drops it from the book. Full payloads are kept in the registry, so a quarantine
is reversible with ``--restore``.

Background: the ids ``iso_<source>_<SYMBOL>_<digits>`` and
``<system>::<SYMBOL>::<stamp>`` embed the instrument, so a merge/backfill that
grafts one pick's fields into another pick's row leaves a row whose id, symbol,
strategy, category and asset_class describe two different trades. The book then
publishes, e.g., an ``ARBUSDT`` short's exit price under an ``NZDUSD=X`` label --
and the PF registry books that PnL in the wrong asset class (buffy P5,
kanban t_e3de3c8c).

Usage:
  python3 tools/quarantine_row_identity_conflicts.py --dry-run
  python3 tools/quarantine_row_identity_conflicts.py --apply
  python3 tools/quarantine_row_identity_conflicts.py --restore <id> [<id> ...]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine.row_identity import (  # noqa: E402
    DEFAULT_REGISTRY,
    identity_conflict,
    load_registry,
    _save_registry,
)

# Books that carry closed picks. Only files that exist are touched.
BOOKS = [
    "alpha_engine/data/closed_picks.json",
    "battleground/data/closed_picks.json",
    "mercury2/data/closed_picks.json",
    "paper_trading/data/closed_picks.json",
    "crypto_ml_edge/data/closed_picks.json",
    "crypto_signal_engine/data/closed_picks.json",
    "rapid_fire_data/closed_picks.json",
    "breakout_arena/approach_a_sr_breakout/data/closed_picks.json",
    "breakout_arena/approach_b_ml_breakout/data/closed_picks.json",
    "breakout_arena/approach_c_spike_reverse/data/closed_picks.json",
    "ml_battleground/system_a_filter/data/closed_picks.json",
    "ml_battleground/system_b_regime/data/closed_picks.json",
    "ml_battleground/system_c_deeplearn/data/closed_picks.json",
    "ml_battleground/system_d_carry/data/closed_picks.json",
    "ml_battleground/system_e_momentum/data/closed_picks.json",
    "ml_battleground/system_f_clawsofdoom/data/closed_picks.json",
    "ml_battleground/ensemble_data/closed_picks.json",
]


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _save(path: Path, rows: list) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)


def scan(books: list[Path]) -> list[dict]:
    reg = load_registry()
    allow = {str(x) for x in (reg.get("alias_allowlist") or [])}
    found = []
    for book in books:
        if not book.exists():
            continue
        rows = _load(book)
        if not isinstance(rows, list):
            continue
        for row in rows:
            reason = identity_conflict(row, allowlist=allow)
            if reason:
                found.append({
                    "book": str(book.relative_to(REPO_ROOT)).replace("\\", "/"),
                    "id": str(row.get("id") or ""),
                    "reason": reason,
                    "row": row,
                })
    return found


def apply(books: list[Path], registry: Path) -> dict:
    reg = load_registry(registry)
    allow = {str(x) for x in (reg.get("alias_allowlist") or [])}
    known = {str(r.get("id")) for r in reg.get("rows") or []}
    dropped_total = 0
    for book in books:
        if not book.exists():
            continue
        rows = _load(book)
        if not isinstance(rows, list):
            continue
        kept, dropped = [], []
        for row in rows:
            reason = identity_conflict(row, allowlist=allow)
            if reason:
                dropped.append((row, reason))
            else:
                kept.append(row)
        if not dropped:
            continue
        for row, reason in dropped:
            rid = str(row.get("id") or "")
            if rid in known:
                continue
            reg["rows"].append({
                "id": rid,
                "reason": reason,
                "detected_at": datetime.now(timezone.utc)
                .strftime("%Y-%m-%dT%H:%M:%SZ"),
                "source": str(book.relative_to(REPO_ROOT)).replace("\\", "/"),
                "row": row,
            })
            known.add(rid)
        _save(book, kept)
        dropped_total += len(dropped)
        print(f"  {book.relative_to(REPO_ROOT)}: {len(rows)} -> {len(kept)} "
              f"(-{len(dropped)})")
        for row, reason in dropped:
            print(f"    - {reason}")
    if dropped_total:
        _save_registry(reg, registry)
        print(f"  registry: {registry.relative_to(REPO_ROOT)} "
              f"({len(reg['rows'])} row(s) held)")
    return {"dropped": dropped_total, "registry_rows": len(reg["rows"])}


def restore(ids: list[str], registry: Path) -> int:
    reg = load_registry(registry)
    wanted = set(ids)
    held = {str(r.get("id")): r for r in reg.get("rows") or []}
    missing = sorted(wanted - set(held))
    if missing:
        print(f"  not in quarantine: {missing}")
    restored = 0
    for rid in sorted(wanted & set(held)):
        entry = held[rid]
        book = REPO_ROOT / str(entry.get("source") or "")
        if not book.exists():
            print(f"  {rid}: book missing ({book})")
            continue
        rows = _load(book)
        if any(str(r.get("id")) == rid for r in rows):
            print(f"  {rid}: already present in {entry.get('source')}")
            continue
        rows.append(entry.get("row"))
        _save(book, rows)
        reg["rows"] = [r for r in reg.get("rows") or [] if str(r.get("id")) != rid]
        restored += 1
        print(f"  restored {rid} -> {entry.get('source')}")
    if restored:
        _save_registry(reg, registry)
    return restored


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true", help="report only")
    g.add_argument("--apply", action="store_true", help="quarantine + rewrite books")
    g.add_argument("--restore", nargs="+", metavar="ID", help="put ids back")
    ap.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    args = ap.parse_args(argv)

    books = [REPO_ROOT / b for b in BOOKS]
    registry = Path(args.registry)

    if args.restore:
        n = restore(args.restore, registry)
        print(f"restored {n} row(s)")
        return 0

    found = scan(books)
    print(f"row-identity conflicts: {len(found)}")
    for f in found:
        print(f"  {f['book']}  {f['id']}\n      {f['reason']}")

    if args.dry_run:
        print("(dry run -- nothing written)")
        return 0

    result = apply(books, registry)
    print(f"applied: {result['dropped']} row(s) quarantined, "
          f"{result['registry_rows']} held in the registry")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
