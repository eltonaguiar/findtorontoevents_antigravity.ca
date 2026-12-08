#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""row_identity -- refuse closed-pick rows whose id names a different instrument.

WHY
---
Every closed-pick writer keys rows on ``id``. Two of the id shapes used in this
repo EMBED the instrument:

  * ``iso_<source>_<SYMBOL>_<hash-digits>``      (isolated_signal_integrator)
  * ``<system>::<SYMBOL>::<stamp>``              (multi_asset / copy-trader ids)

So the id is a second, independent statement of what the row is about. When a
merge/backfill grafts one pick's field block into another pick's row, the id and
the payload stop agreeing and the book publishes a chimera: the id names
``ARBUSDT`` (a crypto SHORT entered at 0.1176) while the payload says
``NZDUSD=X`` with an ``exit_price`` of 0.1123 -- ARB-scale, not FX-scale -- and
``asset_class`` copied from whichever side won the merge. That row then enters
the PF registry under the wrong book (buffy P5, kanban t_e3de3c8c).

Invariant this module enforces: **a row may stay in a closed-pick book only if
the symbol embedded in its id agrees with the symbol in its payload.** Rows that
fail are moved to ``alpha_engine/data/row_identity_quarantine.json`` (full
payload retained, so the move is reversible) and dropped from the write set.

Policy notes
------------
* Fail-OPEN per row when we cannot read an id: ids in an unknown shape are kept
  untouched (the guard must never silently shrink a book it does not understand).
* Fail-SOFT on I/O or import errors: callers get their rows back unchanged.
* An id-symbol/payload-symbol disagreement can only be cleared by adding the id
  to ``alias_allowlist`` in the registry (a deliberate human decision), never by
  rewriting the row in place.

Usage
-----
    python -m alpha_engine.row_identity                 # scan the main book
    python -m alpha_engine.row_identity --json          # machine-readable
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

REGISTRY_SCHEMA = "row-identity-quarantine/1"

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY = REPO_ROOT / "alpha_engine" / "data" / "row_identity_quarantine.json"
DEFAULT_BOOK = REPO_ROOT / "alpha_engine" / "data" / "closed_picks.json"

# ``iso_<source...>_<SYMBOL>_<10 digits>``  -- source may itself contain '_'.
_ISO_ID = re.compile(r"^iso_[a-z0-9_]+?_([A-Za-z0-9\-\.=]+)_\d{6,}$")
# ``<system>::<SYMBOL>::<stamp>``
_DOUBLECOLON_ID = re.compile(r"^[^:]+::([A-Za-z0-9][A-Za-z0-9\-\.=]{0,15})::.+$")
# Id prefixes whose second ``::`` field is NOT an instrument. ``v1::`` ids are
# the synthetic at_pick_outcomes keys (``v1::<provenance>::<SYMBOL>|LONG|...``):
# field 2 there is the provenance tag, not the symbol, so the row is left alone.
_NON_INSTRUMENT_PREFIXES = ("v1::",)

_SUFFIXES = ("=X", "=F")


def _norm_symbol(value) -> str:
    """Normalise a symbol for identity comparison.

    Case, yfinance suffixes (``=X``/``=F``) and the ``-USD`` vs ``USDT`` quote
    convention are formatting, not identity, so they are collapsed. Everything
    else is compared verbatim -- ``ADAUSDT`` must NOT match ``STXUSDT``.
    """
    s = str(value or "").strip().upper()
    if not s:
        return ""
    for suffix in _SUFFIXES:
        if s.endswith(suffix):
            s = s[: -len(suffix)]
            break
    if s.endswith("-USD"):
        s = s[: -len("-USD")] + "USDT"
    s = re.sub(r"[^A-Z0-9]", "", s)
    return s


def symbol_from_id(pick_id) -> str:
    """Return the instrument embedded in ``pick_id``, or "" when unknown."""
    pid = str(pick_id or "").strip()
    if not pid:
        return ""
    if pid.startswith(_NON_INSTRUMENT_PREFIXES):
        return ""
    m = _ISO_ID.match(pid)
    if m:
        return m.group(1)
    m = _DOUBLECOLON_ID.match(pid)
    if m:
        return m.group(1)
    return ""


def identity_conflict(row, *, allowlist: Iterable[str] | None = None) -> str:
    """Return a human-readable conflict reason, or "" when the row is consistent.

    ``allowlist`` holds ids a human has deliberately cleared.
    """
    if not isinstance(row, dict):
        return ""
    pid = str(row.get("id") or "")
    if allowlist and pid in allowlist:
        return ""
    id_symbol = symbol_from_id(pid)
    if not id_symbol:
        return ""
    payload_symbol = str(row.get("symbol") or "").strip()
    if not payload_symbol:
        return ""
    if _norm_symbol(id_symbol) == _norm_symbol(payload_symbol):
        return ""
    return (
        f"id names {id_symbol} but payload symbol is {payload_symbol} "
        f"(id={pid})"
    )


# ---------------------------------------------------------------------------
# Registry I/O
# ---------------------------------------------------------------------------
def load_registry(path: Path | str | None = None) -> dict:
    p = Path(path) if path else DEFAULT_REGISTRY
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("schema", REGISTRY_SCHEMA)
            data.setdefault("rows", [])
            data.setdefault("alias_allowlist", [])
            return data
    except (OSError, ValueError):
        pass
    return {"schema": REGISTRY_SCHEMA, "rows": [], "alias_allowlist": []}


def _save_registry(reg: dict, path: Path | str | None = None) -> bool:
    p = Path(path) if path else DEFAULT_REGISTRY
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(reg, indent=2, sort_keys=False), encoding="utf-8")
        tmp.replace(p)
        return True
    except OSError:
        return False


def allowlist_from(reg: dict | None) -> set:
    if not isinstance(reg, dict):
        return set()
    return {str(x) for x in (reg.get("alias_allowlist") or []) if str(x).strip()}


# ---------------------------------------------------------------------------
# Guard
# ---------------------------------------------------------------------------
def quarantine_rows(
    rows: list,
    *,
    label: str = "closed_picks",
    registry_path: Path | str | None = None,
    persist_registry: bool = True,
    allowlist: Iterable[str] | None = None,
) -> tuple:
    """Split ``rows`` into (kept, quarantined) and record the quarantined ones.

    Fail-soft: any unexpected error returns the input rows untouched so a writer
    never loses a book because the guard misbehaved.
    """
    try:
        if not isinstance(rows, list):
            return rows, []
        reg = load_registry(registry_path) if persist_registry else None
        allow = set(allowlist or ()) | (allowlist_from(reg) if reg else set())
        kept = []
        dropped = []
        for row in rows:
            reason = identity_conflict(row, allowlist=allow)
            if not reason:
                kept.append(row)
                continue
            dropped.append(row)
            if reg is not None:
                entry = {
                    "id": str(row.get("id") or ""),
                    "reason": reason,
                    "detected_at": datetime.now(timezone.utc)
                    .strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "source": label,
                    "row": row,
                }
                known = {str(r.get("id")) for r in reg["rows"] if isinstance(r, dict)}
                if entry["id"] not in known:
                    reg["rows"].append(entry)
        if dropped and reg is not None and persist_registry:
            _save_registry(reg, registry_path)
        if dropped:
            print(
                f"  [ROW_IDENTITY] quarantined {len(dropped)} row(s) whose id "
                f"names a different symbol than its payload ({label})"
            )
            for row in dropped:
                print(f"    - {identity_conflict(row)}")
        return kept, dropped
    except Exception as exc:  # pragma: no cover - defensive
        print(f"  [ROW_IDENTITY] WARNING: guard failed ({exc}); rows untouched")
        return rows, []


def scan_book(path: Path | str | None = None) -> dict:
    """Read a closed-pick book and report identity conflicts without writing."""
    p = Path(path) if path else DEFAULT_BOOK
    rows = json.loads(p.read_text(encoding="utf-8"))
    reg = load_registry()
    allow = allowlist_from(reg)
    conflicts = []
    for row in rows if isinstance(rows, list) else []:
        reason = identity_conflict(row, allowlist=allow)
        if reason:
            conflicts.append({"id": str(row.get("id") or ""), "reason": reason,
                              "row": row})
    return {"path": str(p), "rows": len(rows) if isinstance(rows, list) else 0,
            "conflicts": conflicts}


def main(argv: list | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--book", default=str(DEFAULT_BOOK))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    report = scan_book(args.book)
    if args.json:
        print(json.dumps(report, indent=2, default=str))
        return 0
    print(f"{report['path']}: {report['rows']} rows, "
          f"{len(report['conflicts'])} identity conflict(s)")
    for c in report["conflicts"]:
        print(f"  - {c['id']}: {c['reason']}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
