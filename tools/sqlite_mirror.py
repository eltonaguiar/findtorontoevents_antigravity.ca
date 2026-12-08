#!/usr/bin/env python3
"""Mirror every live SQLite database in this repo to JSON + a readable summary.

Why
---
The repo keeps its local state in nine SQLite files spread across subprojects
(coinglass_strategies/, meta_strategy/, reports/gha_tracker/, ...). Reading the
latest state means opening each one by hand with `sqlite3`, remembering which
table matters, and doing it again tomorrow. This writes a single JSON document
that answers "what is in the databases right now" without touching the DBs, plus
a markdown summary thin enough to read in one screen per database.

What it records per database
----------------------------
path, size, mtime, integrity_check, sqlite version of the file, and per table:
column names/types, row count, and a sample of the newest rows (bounded).

Size discipline
---------------
The 70M coinglass DB has tables in the millions of rows. The mirror samples at
most --max-rows rows per table (default 5) and never copies whole tables, so the
output stays in the low hundreds of KB and a diff between two runs is readable.
Full row counts are always exact - they come from COUNT(*), not from the sample.

Usage
-----
    python3 tools/sqlite_mirror.py                       # -> reports/sqlite_mirror/
    python3 tools/sqlite_mirror.py --out /tmp/mirror --max-rows 10
    python3 tools/sqlite_mirror.py --db reports/gha_tracker/gha_job_tracker.sqlite3

Read-only: every connection is opened with mode=ro, so this cannot modify,
vacuum or checkpoint a database.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Live databases. Snapshots under .kb/, scratch/ and reports/gha_tracker/share/
# are dated copies of these and are deliberately excluded: mirroring them would
# just repeat stale rows.
DEFAULT_DBS = [
    "coinglass_strategies/data/coinglass.db",
    "meta_strategy/data/meta_strategy.db",
    "reports/gha_tracker/gha_job_tracker.sqlite3",
    "audit_trail/audit_trail.db",
    "incubator/forward_test.db",
    "battleground/data/dna_factory.db",
    "data/gha_verdict_cache.db",
    "trading/data/positions.db",
    "quan_engine/data/quan_engine.db",
]

# Column name fragments that indicate "this is the time axis", used to sample the
# NEWEST rows instead of an arbitrary five.
TIME_HINTS = ("created_at", "updated_at", "timestamp", "created", "run_at",
              "recorded_at", "date", "time", "ts")


def connect_ro(path: Path) -> sqlite3.Connection:
    uri = "file:%s?mode=ro" % path.resolve().as_posix()
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def pick_order(columns: list[str]) -> str:
    """ORDER BY the most time-like column, if any; else rowid."""
    lowered = [c.lower() for c in columns]
    for hint in TIME_HINTS:
        for i, name in enumerate(lowered):
            if name == hint:
                return '"%s" DESC' % columns[i]
    for hint in TIME_HINTS:
        for i, name in enumerate(lowered):
            if hint in name:
                return '"%s" DESC' % columns[i]
    return "rowid DESC"


def jsonable(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        b = bytes(value)
        return {"__bytes__": len(b), "hex_prefix": b[:32].hex()}
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def mirror_one(path: Path, max_rows: int) -> dict:
    entry = {
        "path": path.as_posix(),
        "exists": path.exists(),
        "size_bytes": path.stat().st_size if path.exists() else 0,
        "mtime": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        if path.exists() else None,
        "tables": [],
        "error": None,
    }
    if not path.exists():
        entry["error"] = "missing"
        return entry
    if entry["size_bytes"] == 0:
        entry["error"] = "empty file (0 bytes, no schema)"
        return entry

    try:
        conn = connect_ro(path)
    except sqlite3.Error as exc:
        entry["error"] = "open failed: %s" % exc
        return entry

    try:
        try:
            entry["integrity"] = conn.execute("PRAGMA quick_check").fetchone()[0]
        except sqlite3.Error as exc:
            entry["integrity"] = "check failed: %s" % exc

        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]

        for name in names:
            table = {"name": name, "rows": 0, "columns": [], "sample": [], "error": None}
            try:
                cols = conn.execute('PRAGMA table_info("%s")' % name).fetchall()
                table["columns"] = [{"name": c[1], "type": c[2] or None} for c in cols]
                table["rows"] = conn.execute('SELECT COUNT(*) FROM "%s"' % name).fetchone()[0]
                if max_rows > 0 and table["rows"] > 0:
                    order = pick_order([c["name"] for c in table["columns"]])
                    try:
                        cur = conn.execute(
                            'SELECT * FROM "%s" ORDER BY %s LIMIT %d' % (name, order, max_rows))
                    except sqlite3.Error:
                        cur = conn.execute('SELECT * FROM "%s" LIMIT %d' % (name, max_rows))
                    table["sample"] = [{k: jsonable(row[k]) for k in row.keys()} for row in cur]
                    table["sample_order"] = order
            except sqlite3.Error as exc:
                table["error"] = str(exc)
            entry["tables"].append(table)
    finally:
        conn.close()
    return entry


def summarize(mirror: dict) -> str:
    lines = ["# SQLite mirror summary", "",
             "Generated %s by `tools/sqlite_mirror.py` (read-only; no DB was modified)." %
             mirror["generated_at"], ""]
    for db in mirror["databases"]:
        lines.append("## `%s`" % db["path"])
        if db["error"]:
            lines.append("- **%s** (size %s bytes)" % (db["error"], db["size_bytes"]))
            lines.append("")
            continue
        lines.append("- size %s bytes, mtime %s, integrity `%s`, %d table(s)" % (
            db["size_bytes"], db["mtime"], db.get("integrity"), len(db["tables"])))
        if db["tables"]:
            lines.append("")
            lines.append("| table | rows | columns |")
            lines.append("|---|---|---|")
            for t in sorted(db["tables"], key=lambda t: -t["rows"]):
                lines.append("| `%s` | %s | %s |" % (
                    t["name"], t["rows"], len(t["columns"])))
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="reports/sqlite_mirror",
                    help="output directory (default reports/sqlite_mirror)")
    ap.add_argument("--max-rows", type=int, default=5,
                    help="newest rows sampled per table, 0 for counts only (default 5)")
    ap.add_argument("--db", action="append", default=None,
                    help="mirror only this path (repeatable); default is every live DB")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    targets = args.db or DEFAULT_DBS
    out_dir = (REPO_ROOT / args.out) if not os.path.isabs(args.out) else Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    mirror = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo_root": REPO_ROOT.as_posix(),
        "max_rows_per_table": args.max_rows,
        "databases": [mirror_one(REPO_ROOT / p, args.max_rows) for p in targets],
    }

    json_path = out_dir / "sqlite_mirror.json"
    md_path = out_dir / "sqlite_mirror_summary.md"
    json_path.write_text(json.dumps(mirror, indent=2, sort_keys=False) + "\n")
    md_path.write_text(summarize(mirror) + "\n")

    if not args.quiet:
        total_rows = sum(t["rows"] for db in mirror["databases"] for t in db["tables"])
        print("wrote %s (%.1f KB)" % (json_path.as_posix(), json_path.stat().st_size / 1024))
        print("wrote %s" % md_path.as_posix())
        print("databases: %d   tables: %d   rows: %s" % (
            len(mirror["databases"]),
            sum(len(db["tables"]) for db in mirror["databases"]),
            format(total_rows, ",")))
        for db in mirror["databases"]:
            if db["error"]:
                print("  ! %s -- %s" % (db["path"], db["error"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
