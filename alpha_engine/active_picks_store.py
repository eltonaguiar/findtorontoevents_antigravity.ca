#!/usr/bin/env python3
"""Single-owner store for ``alpha_engine/data/active_picks.json``.

The defect this exists for (2026-12-06)
---------------------------------------
``active_picks.json`` had no owner. At least twelve producers wrote it, and
every one of them did a **whole-file replace**:

  * ``alpha_engine/production_scanner.py`` -> ``forward_validator.save_active_picks``
  * ``copy_trader_intel/main.py`` (its own merge block)
  * ``.github/workflows/copy-trader-intelligence.yml`` Step 3 (inline python)
  * ``academic-strategies-daily.yml``, ``momentum-catcher.yml``,
    ``ml-strategy-reviver.yml``, ``winner-pattern-scanner.yml``,
    ``volatile-alt-scanner.yml``, ``prediction-market-agents.yml``,
    ``inject_quan.py``, ``forex_smart_picks.py``, ``top3_consensus_runner.py``

So whichever job finished last decided the contents. Two consecutive copy
trader runs on 2026-12-06 show the book oscillating: run ``47600594627`` left
75 rows, the next whole-file writer cut it to 70, then the copy trader merge
put 50 back. Rows were never *closed* — they were *overwritten*.

Worse, ``copy_trader_intel/main.py`` deduplicated the merged book on
``symbol`` alone. Observed in run ``47605579234``::

    [MERGE-CONFLICT] Resolved 61 LONG/SHORT conflicts after merge
    [MERGE] 163 copy trader picks merged into alpha engine (38 total)

163 picks went in, 38 came out. Every distinct strategy on the same symbol was
collapsed into one row. A pick that is deleted is a pick that never resolves,
so the deleted strategy silently loses its forward-testing observation.

The contract
------------
1. **Every writer declares an owner.** Rows carry ``_owner``. A writer may only
   add or replace rows it owns; rows owned by anyone else are preserved.
2. **One lock.** ``flock`` on ``<file>.lock`` serialises concurrent writers, so
   two jobs cannot interleave read-modify-write.
3. **One cap policy.** Per-symbol and global caps are applied exactly once, by
   the store, and only to the calling owner's rows. A cap must never be the
   reason another producer's pick disappears.
4. **Expiry, not erasure.** Preserved foreign rows are dropped only when
   ``prune_active_picks.is_expired`` says they are past their hold window, and
   they are archived first (same policy as the pruner).
5. **Atomic replace.** Temp file + ``os.replace`` + a ``.bak`` of the previous
   contents, so a crash mid-write cannot truncate the book.

Legacy rows have no ``_owner``. They are attributed by ``source_system`` /
``strategy`` prefix; anything unattributed is treated as ``alpha_engine``'s
because that is the canonical producer.

Usage
-----
    from alpha_engine.active_picks_store import merge_write

    stats = merge_write(owner="copy_trader_intel", incoming=ct_picks)

CLI::

    python -m alpha_engine.active_picks_store merge --from copy_trader_intel/data/active_picks.json --owner copy_trader_intel
    python -m alpha_engine.active_picks_store audit
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:  # direct script invocation
    sys.path.insert(0, str(REPO_ROOT))

ACTIVE_PICKS_PATH = REPO_ROOT / "alpha_engine" / "data" / "active_picks.json"
ARCHIVE_PATH = REPO_ROOT / "alpha_engine" / "data" / "expired_picks_archive.json"

OWNER_KEY = "_owner"
DEFAULT_OWNER = "alpha_engine"

# Portfolio caps. Applied by the store, per owner, exactly once.
MAX_PER_SYMBOL = 2
MAX_PICKS = 100
# Hard sanity ceiling for the whole book. Exceeding it is logged, never enforced
# by deleting another owner's rows.
MAX_TOTAL_ROWS = 400

# Legacy rows carry no ``_owner``. Attribute them by emitter so a save by one
# producer cannot silently take ownership of another producer's book.
FOREIGN_SOURCE_OWNERS: Tuple[Tuple[str, str], ...] = (
    ("copy_trader", "copy_trader_intel"),
    ("copy_hl_", "copy_trader_intel"),
    ("copy_okx_", "copy_trader_intel"),
    ("clone_", "copy_trader_intel"),
    ("multi_asset", "multi_asset"),
    ("cta_replicator", "cta_replicator"),
    ("feature_signals", "feature_signals"),
    ("regime_terminal", "regime_terminal"),
    ("ueps", "ueps"),
    ("prediction_market", "prediction_market"),
    ("polymarket", "prediction_market"),
    ("kalshi", "prediction_market"),
    ("hyro", "hyro"),
    ("wired_in_childlike", "wired_in_childlike"),
    ("forex_copy_trader", "forex_copy_trader"),
    ("inverse_earnings_drift", "inverse_earnings_drift"),
)

HUMAN_TIME = "%Y-%m-%dT%H:%M:%SZ"


# ── audit3 tribunal gate ─────────────────────────────────────────────────────
def audit3_gate(rows: Sequence[dict]) -> Tuple[List[dict], List[dict]]:
    """Split ``rows`` into (kept, denied) using the audit3 kill tribunal.

    The store is the one choke point every producer of active_picks.json goes
    through, so the tribunal check lives here: a pick from a cell, symbol or
    class the tribunal proved harmful is not persisted, whichever producer
    emitted it. Direct cell/symbol kills bind regardless of paper status; the
    class gate keeps its own paper exemption (see audit3_denylist).

    Fails open by construction: a missing/stale ledger denies nothing and the
    audit modules never raise into the write path. ``AUDIT3_DENYLIST_DISABLED=1``
    is the kill switch.
    """
    try:
        from alpha_engine.audit3_denylist import denied_reason
        from alpha_engine.audit3_denylist_hits import record as record_hit
    except Exception:  # pragma: no cover - audit modules must never block writes
        return list(rows), []

    kept: List[dict] = []
    denied: List[dict] = []
    for row in rows:
        reason = denied_reason(row) if isinstance(row, dict) else ""
        if not reason:
            kept.append(row)
            continue
        denied.append({
            "strategy": row.get("strategy"),
            "symbol": row.get("symbol"),
            "direction": row.get("direction"),
            "reason": reason,
        })
        try:
            record_hit(row, reason)
        except Exception:  # pragma: no cover
            pass
    return kept, denied


# ── ownership ────────────────────────────────────────────────────────────────
def infer_owner(row: Any) -> str:
    """Return the owner of ``row``.

    Explicit ``_owner`` wins. Otherwise the first matching emitter prefix decides.
    Unattributed rows belong to ``alpha_engine`` (the canonical producer).
    """
    if not isinstance(row, dict):
        return DEFAULT_OWNER
    explicit = row.get(OWNER_KEY)
    if explicit:
        return str(explicit).strip()
    for field in ("source_system", "strategy"):
        value = str(row.get(field) or "").strip().lower()
        if not value:
            continue
        for prefix, owner in FOREIGN_SOURCE_OWNERS:
            if value.startswith(prefix):
                return owner
    return DEFAULT_OWNER


def tag_owner(rows: Iterable[Any], owner: str) -> List[dict]:
    out: List[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        row = dict(row)
        row[OWNER_KEY] = owner
        out.append(row)
    return out


# ── identity ─────────────────────────────────────────────────────────────────
def _direction(row: dict) -> str:
    raw = str(row.get("direction") or row.get("signal_type") or "LONG").upper()
    return "SHORT" if raw in ("SHORT", "SELL") else "LONG"


def _price(row: dict) -> float:
    for field in ("entry_price", "entry", "price"):
        try:
            value = float(row.get(field))
        except (TypeError, ValueError):
            continue
        if value:
            return round(value, 8)
    return 0.0


def pick_identity(row: Any) -> Tuple[Any, ...]:
    """Stable identity for a pick.

    Deliberately includes ``strategy`` and ``source_system``: two strategies on
    the same symbol are two observations and must both survive a merge. Only an
    exact re-emission of the same strategy/symbol/direction/entry is a duplicate.
    ``id`` short-circuits when the producer supplies one.
    """
    if not isinstance(row, dict):
        return ("invalid", repr(row))
    pid = row.get("id")
    if pid:
        return ("id", str(pid))
    return (
        "composite",
        str(row.get("source_system") or "").lower(),
        str(row.get("strategy") or "").lower(),
        str(row.get("symbol") or "").upper(),
        _direction(row),
        _price(row),
    )


def dedupe(rows: Sequence[dict]) -> Tuple[List[dict], int]:
    """Keep the last occurrence of each identity (newest emitter wins)."""
    seen: Dict[Tuple[Any, ...], int] = {}
    order: List[Tuple[Any, ...]] = []
    for row in rows:
        key = pick_identity(row)
        if key not in seen:
            order.append(key)
        seen[key] = id(row)
    by_id = {id(row): row for row in rows}
    out = [by_id[seen[key]] for key in order if seen[key] in by_id]
    return out, len(rows) - len(out)


# ── expiry ───────────────────────────────────────────────────────────────────
def _is_expired(row: dict) -> bool:
    """Delegate to the pruner so the two cannot drift. Fail-open."""
    try:
        from alpha_engine.prune_active_picks import is_expired
    except ImportError:  # pragma: no cover - direct script invocation
        try:
            from prune_active_picks import is_expired  # type: ignore
        except ImportError:
            return False
    try:
        return bool(is_expired(row, datetime.now(timezone.utc)))
    except Exception:
        return False


# ── caps ─────────────────────────────────────────────────────────────────────
def apply_caps(
    rows: Sequence[dict],
    owner: str,
    max_per_symbol: int = MAX_PER_SYMBOL,
    max_picks: int = MAX_PICKS,
) -> Tuple[List[dict], Dict[str, Any]]:
    """Apply portfolio caps to ``owner``'s rows only.

    Foreign rows pass through untouched: a cap is a statement about the book
    *this* producer is writing, never a licence to delete someone else's pick.
    """
    owned = [r for r in rows if infer_owner(r) == owner]
    foreign = [r for r in rows if infer_owner(r) != owner]

    by_symbol: Dict[str, List[dict]] = defaultdict(list)
    for row in owned:
        by_symbol[str(row.get("symbol") or "").upper()].append(row)

    capped: List[dict] = []
    conflict_drops = 0
    cap_drops = 0
    for symbol, group in by_symbol.items():
        if len(group) > max_per_symbol:
            longs = [p for p in group if _direction(p) == "LONG"]
            shorts = [p for p in group if _direction(p) == "SHORT"]
            if longs and shorts:
                majority = longs if len(longs) >= len(shorts) else shorts
                conflict_drops += len(group) - len(majority)
                group = majority
            if len(group) > max_per_symbol:
                group = sorted(
                    group, key=lambda p: float(p.get("confidence") or 0), reverse=True
                )
                cap_drops += len(group) - max_per_symbol
                group = group[:max_per_symbol]
        capped.extend(group)

    if len(capped) > max_picks:
        proven_markers = (
            "ml_enhanced_",
            "copy_hl_",
            "stocks_rsi2_pullback",
            "myfxbook_retail_contrarian",
            "world_class_strategies_v21",
        )
        proven = [
            p for p in capped
            if any(m in str(p.get("strategy") or "") for m in proven_markers)
        ]
        rest = [p for p in capped if p not in proven]
        rest.sort(
            key=lambda p: float(p.get("ml_composite") or p.get("elite_score") or 0),
            reverse=True,
        )
        before = len(capped)
        capped = proven + rest[: max(0, max_picks - len(proven))]
        cap_drops += before - len(capped)

    stats = {
        "owner": owner,
        "owned_in": len(owned),
        "owned_out": len(capped),
        "foreign_preserved": len(foreign),
        "symbol_cap_drops": cap_drops,
        "direction_conflict_drops": conflict_drops,
        "total_rows": len(capped) + len(foreign),
    }
    return capped + foreign, stats


# ── io ───────────────────────────────────────────────────────────────────────
def load(path: Path = ACTIVE_PICKS_PATH) -> List[dict]:
    if not path.exists():
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError) as exc:
        print(f"[active_picks_store] unreadable {path}: {exc}", file=sys.stderr)
        return []
    if isinstance(data, dict):  # tolerate {"picks": [...]}
        data = data.get("picks") or []
    return [row for row in data if isinstance(row, dict)]


def _atomic_write(path: Path, rows: Sequence[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            with open(path, encoding="utf-8") as src:
                backup = path.with_suffix(path.suffix + ".bak")
                backup.write_text(src.read(), encoding="utf-8")
        except OSError:
            pass
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=2, default=str)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class _Lock:
    """Advisory exclusive lock. No-op where ``fcntl`` is unavailable."""

    def __init__(self, path: Path):
        self.path = path.with_suffix(path.suffix + ".lock")
        self._fh = None

    def __enter__(self):
        try:
            import fcntl
        except ImportError:  # pragma: no cover - Windows
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "a+")
        try:
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX)
        except OSError:  # pragma: no cover
            pass
        return self

    def __exit__(self, *exc):
        if self._fh is not None:
            try:
                import fcntl
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            except Exception:  # pragma: no cover
                pass
            self._fh.close()
            self._fh = None
        return False


def _archive(rows: Sequence[dict], base_path: Path = ACTIVE_PICKS_PATH) -> None:
    """Archive pruned rows next to the book being written.

    The archive path is derived from ``base_path``, not the module constant: a
    caller merging a book in another directory must not append to the repo's
    archive. (The first version used the constant, so tests wrote to the real
    ``expired_picks_archive.json``.)
    """
    if not rows:
        return
    archive_path = (
        ARCHIVE_PATH if base_path == ACTIVE_PICKS_PATH
        else base_path.with_name("expired_picks_archive.json")
    )
    archive: List[dict] = []
    if archive_path.exists():
        try:
            with open(archive_path, encoding="utf-8") as fh:
                archive = json.load(fh)
            if not isinstance(archive, list):
                archive = []
        except (json.JSONDecodeError, OSError):
            archive = []
    stamp = datetime.now(timezone.utc).strftime(HUMAN_TIME)
    for row in rows:
        kept = dict(row)
        kept["_pruned_at"] = stamp
        kept["_pruned_by"] = "active_picks_store"
        archive.append(kept)
    try:
        _atomic_write(archive_path, archive)
    except OSError as exc:  # pragma: no cover
        print(f"[active_picks_store] archive failed: {exc}", file=sys.stderr)


# ── public api ───────────────────────────────────────────────────────────────
def merge_write(
    owner: str,
    incoming: Sequence[dict],
    path: Path = ACTIVE_PICKS_PATH,
    apply_caps_enabled: bool = True,
    prune_expired: bool = True,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Replace ``owner``'s rows with ``incoming``; preserve everyone else's."""
    with _Lock(path):
        disk = load(path)

        foreign = [r for r in disk if infer_owner(r) != owner]
        mine_old = len(disk) - len(foreign)

        expired_foreign: List[dict] = []
        if prune_expired:
            keep: List[dict] = []
            for row in foreign:
                if _is_expired(row):
                    expired_foreign.append(row)
                else:
                    keep.append(row)
            foreign = keep

        owned, dupes = dedupe(tag_owner(incoming, owner))
        owned, denied = audit3_gate(owned)

        rows: List[dict] = foreign + owned

        cap_stats: Dict[str, Any] = {}
        if apply_caps_enabled:
            rows, cap_stats = apply_caps(rows, owner)

        stats = {
            "owner": owner,
            "path": str(path),
            "rows_incoming": len(incoming),
            "rows_owned": len(owned),
            "duplicates_collapsed": dupes,
            "denied_by_audit3": len(denied),
            "denied_by_audit3_detail": denied[:10],
            "replaced_owned_rows": mine_old,
            "foreign_preserved": len(foreign),
            "foreign_expired_dropped": len(expired_foreign),
            "written": 0 if dry_run else len(rows),
            "dry_run": dry_run,
            **{k: v for k, v in cap_stats.items() if k not in ("owner", "total_rows")},
            "total_rows": len(rows),
        }

        if len(rows) > MAX_TOTAL_ROWS:
            print(
                f"[active_picks_store] WARNING book has {len(rows)} rows "
                f"(> {MAX_TOTAL_ROWS}); not enforced by deleting foreign rows",
                file=sys.stderr,
            )

        if not dry_run:
            _archive(expired_foreign, path)
            _atomic_write(path, rows)

        return stats


def audit(path: Path = ACTIVE_PICKS_PATH) -> Dict[str, Any]:
    """Report ownership, duplicates and expired rows without writing."""
    rows = load(path)
    owners = Counter(infer_owner(r) for r in rows)
    ids = Counter(pick_identity(r) for r in rows)
    dupes = {str(k): v for k, v in ids.items() if v > 1}
    expired = [r for r in rows if _is_expired(r)]
    return {
        "path": str(path),
        "rows": len(rows),
        "owners": dict(owners),
        "duplicate_identities": dupes,
        "expired": len(expired),
        "expired_by_owner": dict(Counter(infer_owner(r) for r in expired)),
    }


def _cli(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Single-owner active_picks.json store")
    ap.add_argument("command", choices=["merge", "audit"])
    ap.add_argument("--from", dest="src", help="JSON file of incoming picks")
    ap.add_argument("--owner", default=DEFAULT_OWNER)
    ap.add_argument("--file", default=str(ACTIVE_PICKS_PATH))
    ap.add_argument("--no-caps", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    target = Path(args.file)

    if args.command == "audit":
        print(json.dumps(audit(target), indent=2, default=str))
        return 0

    if not args.src:
        ap.error("merge requires --from")
    src = Path(args.src)
    if not src.exists():
        # A producer that has not run yet is not an error: the old inline merge
        # step treated a missing/empty copy-trader file as "nothing to merge".
        print(f"[active_picks_store] {src} does not exist — nothing to merge")
        return 0
    with open(src, encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            print(f"[active_picks_store] {src} is not valid JSON ({exc}) — skipping")
            return 0
    if isinstance(data, dict):
        data = data.get("picks") or []
    incoming = [r for r in data if isinstance(r, dict)]
    if not incoming:
        print(f"[active_picks_store] no picks in {args.src} — nothing to merge")
        return 0

    stats = merge_write(
        owner=args.owner,
        incoming=incoming,
        path=target,
        apply_caps_enabled=not args.no_caps,
        dry_run=args.dry_run,
    )
    print(f"[active_picks_store] {json.dumps(stats, sort_keys=True)}")
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
