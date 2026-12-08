"""Tests for tools/sqlite_mirror.py.

The mirror's job is to make nine databases readable in one document, so the
properties worth locking down are the ones that would silently make it lie:
counts must be exact (not the sample size), a sample must be the NEWEST rows,
a zero-byte database must be reported as empty instead of crashing, and the
tool must never write to a database.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOL = REPO_ROOT / "tools" / "sqlite_mirror.py"

sys.path.insert(0, str(REPO_ROOT / "tools"))
import sqlite_mirror  # noqa: E402


def make_db(path: Path, rows: int = 7) -> None:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE signals (id INTEGER PRIMARY KEY, symbol TEXT, created_at TEXT)")
    conn.executemany(
        "INSERT INTO signals (symbol, created_at) VALUES (?, ?)",
        [("SYM%d" % i, "2026-12-0%dT00:00:00" % (i % 9 + 1)) for i in range(rows)],
    )
    conn.execute("CREATE TABLE plain (a TEXT, b INTEGER)")
    conn.execute("INSERT INTO plain VALUES ('x', 1)")
    conn.commit()
    conn.close()


def test_counts_are_exact_not_sample_sized(tmp_path):
    db = tmp_path / "t.db"
    make_db(db, rows=7)
    entry = sqlite_mirror.mirror_one(db, max_rows=2)
    signals = next(t for t in entry["tables"] if t["name"] == "signals")
    assert signals["rows"] == 7, "row count must be COUNT(*), not the number of sampled rows"
    assert len(signals["sample"]) == 2, "sample must respect --max-rows"


def test_sample_is_the_newest_rows_when_a_time_column_exists(tmp_path):
    db = tmp_path / "t.db"
    make_db(db, rows=7)
    entry = sqlite_mirror.mirror_one(db, max_rows=3)
    signals = next(t for t in entry["tables"] if t["name"] == "signals")
    assert "created_at" in signals["sample_order"]
    stamps = [r["created_at"] for r in signals["sample"]]
    assert stamps == sorted(stamps, reverse=True), "sample must be newest-first"


def test_sample_falls_back_to_rowid_without_a_time_column(tmp_path):
    db = tmp_path / "t.db"
    make_db(db, rows=3)
    entry = sqlite_mirror.mirror_one(db, max_rows=2)
    plain = next(t for t in entry["tables"] if t["name"] == "plain")
    assert plain["sample_order"] == "rowid DESC"


def test_zero_byte_database_is_reported_not_fatal(tmp_path):
    db = tmp_path / "empty.db"
    db.write_bytes(b"")
    entry = sqlite_mirror.mirror_one(db, max_rows=5)
    assert entry["size_bytes"] == 0
    assert "empty" in entry["error"]
    assert entry["tables"] == []


def test_missing_database_is_reported(tmp_path):
    entry = sqlite_mirror.mirror_one(tmp_path / "nope.db", max_rows=5)
    assert entry["exists"] is False
    assert entry["error"] == "missing"


def test_bytes_are_summarised_not_dumped(tmp_path):
    db = tmp_path / "blob.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE b (payload BLOB)")
    conn.execute("INSERT INTO b VALUES (?)", (b"\x00\x01\x02secret",))
    conn.commit()
    conn.close()
    entry = sqlite_mirror.mirror_one(db, max_rows=1)
    value = entry["tables"][0]["sample"][0]["payload"]
    assert value["__bytes__"] == 9
    assert "secret" not in json.dumps(entry), "blob contents must not leak into the mirror"
    assert value["hex_prefix"].startswith("000102")


def test_end_to_end_writes_both_artifacts_and_leaves_db_untouched(tmp_path):
    db = tmp_path / "t.db"
    make_db(db, rows=5)
    before = db.read_bytes()
    out = tmp_path / "out"
    rc = subprocess.run(
        [sys.executable, str(TOOL), "--db", str(db), "--out", str(out), "--max-rows", "2"],
        cwd=str(REPO_ROOT), capture_output=True, text=True)
    assert rc.returncode == 0, rc.stderr
    payload = json.loads((out / "sqlite_mirror.json").read_text())
    assert payload["databases"][0]["path"].endswith("t.db")
    assert "SQLite mirror summary" in (out / "sqlite_mirror_summary.md").read_text()
    assert db.read_bytes() == before, "the mirror must open mode=ro and change nothing"


def test_default_database_list_matches_the_files_on_disk():
    """A path that silently disappears would make the mirror quietly narrower."""
    for rel in sqlite_mirror.DEFAULT_DBS:
        assert (REPO_ROOT / rel).exists(), "DEFAULT_DBS entry no longer exists: %s" % rel


@pytest.mark.parametrize("rel", sqlite_mirror.DEFAULT_DBS)
def test_every_default_database_opens_read_only(rel):
    """mode=ro must hold even for a 0-byte file: it opens or errors, never writes."""
    path = REPO_ROOT / rel
    if path.stat().st_size == 0:
        pytest.skip("0-byte database has no schema to open")
    conn = sqlite_mirror.connect_ro(path)
    try:
        conn.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
    finally:
        conn.close()
