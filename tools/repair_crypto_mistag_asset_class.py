#!/usr/bin/env python3
"""Repair rows whose asset-class label says CRYPTO but whose symbol disproves it.

Why this exists (2026-12-06)
---------------------------
`audit_trail/backfill_local_sources.py::derive_asset_class` used to honour an
upstream ``asset_class`` label verbatim. A buggy emitter could therefore stamp
``CRYPTO`` on an ETF (GLD/VTI/SPY/SMH/ARKK), a bond ETF (IEF/TLT/AGG/JNK), a
futures contract (ES=F/NQ=F/ZW=F) or a forex pair (NZDUSD=X/EUR-USD) and the
row would land in the CRYPTO book — inflating that book's win-rate with trades
that were never crypto.

The producer is fixed (`derive_asset_class` now lets a symbol that proves
non-crypto veto a CRYPTO tag), so no *new* rows are minted. This tool cleans up
the rows already written.

What it does
------------
For every row in the two main books whose label is CRYPTO, it recomputes the
class with the SAME function the writer now uses and rewrites the label when the
symbol resolves to a different, non-UNKNOWN class. Rows whose symbol is
genuinely crypto (or unclassifiable) are left alone.

Books covered (label column in parentheses):
  * ``at_signal_outcomes`` (``asset_class``) — the outcome/win-rate book
  * ``trading_picks``      (``category``)    — the live/forward pick book

Usage
-----
    python tools/repair_crypto_mistag_asset_class.py            # dry run (default)
    python tools/repair_crypto_mistag_asset_class.py --apply    # write
    python tools/repair_crypto_mistag_asset_class.py --apply --book at_signal_outcomes

Idempotent: after ``--apply`` a re-run reports 0 corrections.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from audit_trail.backfill_local_sources import derive_asset_class  # noqa: E402
from tools.db_env import get_stocks_creds  # noqa: E402

BOOKS: dict[str, str] = {
    "at_signal_outcomes": "asset_class",
    "trading_picks": "category",
}

# Never move a row into these: they are either "no opinion" or the label we are
# trying to get *away* from.
_SKIP_TARGETS = {"", "UNKNOWN", "CRYPTO"}


def _connect():
    import pymysql

    creds = get_stocks_creds()
    kwargs = {k: creds[k] for k in ("host", "user", "password", "database") if k in creds}
    if creds.get("port"):
        kwargs["port"] = int(creds["port"])
    return pymysql.connect(cursorclass=pymysql.cursors.DictCursor, **kwargs)


def plan_book(cur, table: str, column: str) -> tuple[list[tuple[str, str, str]], Counter]:
    """Return ([(id, symbol, new_class)], Counter(new_class -> n)) for one book.

    ``id`` stays a string: at_signal_outcomes uses an integer PK while
    trading_picks uses a composite text key (`strategy::symbol::date`).
    """
    cur.execute(
        f"SELECT id, symbol, `{column}` AS label FROM `{table}` "
        f"WHERE UPPER(COALESCE(`{column}`, '')) = 'CRYPTO'"
    )
    rows = cur.fetchall()
    changes: list[tuple[str, str, str]] = []
    tally: Counter = Counter()
    for row in rows:
        symbol = row.get("symbol") or ""
        new = derive_asset_class(symbol, "CRYPTO")
        if new in _SKIP_TARGETS:
            continue
        changes.append((str(row["id"]), symbol, new))
        tally[new] += 1
    return changes, tally


def main() -> int:
    ap = argparse.ArgumentParser(description="Repair CRYPTO-mistagged asset-class rows")
    ap.add_argument("--apply", action="store_true", help="write the corrections (default: dry run)")
    ap.add_argument(
        "--book",
        action="append",
        choices=sorted(BOOKS),
        help="limit to one book (repeatable); default: all",
    )
    args = ap.parse_args()

    books = {b: BOOKS[b] for b in (args.book or list(BOOKS))}
    conn = _connect()
    cur = conn.cursor()
    total = 0
    try:
        for table, column in books.items():
            changes, tally = plan_book(cur, table, column)
            total += len(changes)
            print(f"\n== {table}.{column}: {len(changes)} row(s) to move")
            for target, n in tally.most_common():
                print(f"   CRYPTO -> {target:10} {n}")
            if changes and not args.apply:
                for rid, symbol, new in changes[:10]:
                    print(f"   (dry) id={rid} symbol={symbol!r} -> {new}")
                if len(changes) > 10:
                    print(f"   ... {len(changes) - 10} more")
            if args.apply and changes:
                by_target: dict[str, list[str]] = {}
                for rid, _symbol, new in changes:
                    by_target.setdefault(new, []).append(rid)
                for target, ids in by_target.items():
                    for i in range(0, len(ids), 500):
                        chunk = ids[i : i + 500]
                        placeholders = ",".join(["%s"] * len(chunk))
                        cur.execute(
                            f"UPDATE `{table}` SET `{column}` = %s "
                            f"WHERE id IN ({placeholders})",
                            [target, *chunk],
                        )
                    print(f"   wrote CRYPTO -> {target:10} {len(ids)}")

        if args.apply:
            conn.commit()
            print(f"\nAPPLIED {total} correction(s).")
        else:
            print(f"\nDRY RUN: {total} correction(s) pending. Re-run with --apply to write.")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
