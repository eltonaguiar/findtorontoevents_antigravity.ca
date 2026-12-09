"""The MySQL dual-write must not report success when MySQL did not store the row.

quan-engine-live verifies the MySQL audit trail against the number of picks the recorder
claims to have written (run aadec462 reported status=partial, rows=4, expected=5). Before
this guard the recorder committed SQLite, swallowed the MySQL exception, and still returned
a pick_id, so the expectation was computed from a write that never happened.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

import audit_trail.recorder as rec

REPO = Path(__file__).resolve().parent.parent
SRC = (REPO / "audit_trail" / "recorder.py").read_text(encoding="utf-8")


def _raw_picks_columns():
    # The INSERT is written as a chain of concatenated string literals, so read from
    # "INSERT INTO raw_picks" to "VALUES" and strip the quoting rather than matching
    # one literal.
    start = SRC.index("INSERT INTO raw_picks")
    seg = SRC[start:SRC.index("VALUES", start)]
    body = re.sub(r'"\s*\+?\s*', "", seg).replace("INSERT INTO raw_picks", "").strip().strip('"')
    body = body.strip("()")
    cols = [c.strip() for c in body.split(",") if c.strip()]
    assert len(cols) > 20, f"could not read the raw_picks INSERT column list (got {len(cols)})"
    return cols


def _temp_db():
    conn = sqlite3.connect(":memory:")
    cols = ", ".join(f"{c} TEXT" for c in _raw_picks_columns())
    conn.execute(f"CREATE TABLE raw_picks ({cols})")
    return conn


PICK = {
    "symbol": "BTCUSDT",
    "direction": "LONG",
    "entry_price": 100.0,
    "confidence": 0.6,
    "timestamp": "2026-12-08T00:00:00Z",
}


@pytest.fixture
def recorder(monkeypatch):
    conn = _temp_db()
    monkeypatch.setattr(rec, "get_connection", lambda: conn)
    monkeypatch.setattr(rec, "_HAS_MYSQL", True)
    return conn


def test_mysql_write_failure_removes_sqlite_row(recorder, monkeypatch):
    def boom(**kwargs):
        raise RuntimeError("mysql down")

    monkeypatch.setattr(rec, "mysql_record_raw_pick", boom)
    assert rec.record_raw_pick("src", dict(PICK), "run-1") is None
    assert recorder.execute("select count(*) from raw_picks").fetchone()[0] == 0


def test_mysql_zero_rows_treated_as_failure(recorder, monkeypatch):
    monkeypatch.setattr(rec, "mysql_record_raw_pick", lambda **kwargs: 0)
    assert rec.record_raw_pick("src", dict(PICK), "run-2") is None
    assert recorder.execute("select count(*) from raw_picks").fetchone()[0] == 0


def test_mysql_success_keeps_row(recorder, monkeypatch):
    monkeypatch.setattr(rec, "mysql_record_raw_pick", lambda **kwargs: 1)
    pick_id = rec.record_raw_pick("src", dict(PICK), "run-3")
    assert pick_id
    assert recorder.execute("select count(*) from raw_picks").fetchone()[0] == 1
