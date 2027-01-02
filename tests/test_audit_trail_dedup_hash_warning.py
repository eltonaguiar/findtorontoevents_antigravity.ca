"""2026-12-30: an unparseable timestamp must not fall to the epoch-0 dedup hash silently.

`compute_dedup_hash` catches ValueError/TypeError and hashes at epoch 0, so a
pick with an empty or non-ISO stamp gets a hash that ignores its trade time and
can collide on at_raw_picks' UNIQUE dedup_hash under INSERT IGNORE (the row is
dropped with no error). The committed audit DB on main holds 63 such rows
(2026-12-30), all AlphaEngine with an empty signal_timestamp.

The fix keeps the hash exactly as it was (changing it would rewrite dedup
identity) and logs a warning naming the symbol, direction and stamp, so the
next one is visible in the run log instead of silent.
"""
from __future__ import annotations

import logging

from audit_trail.recorder import compute_dedup_hash


def test_empty_timestamp_is_logged(caplog):
    with caplog.at_level(logging.WARNING, logger="audit_trail.recorder"):
        h_empty = compute_dedup_hash("BTCUSDT", "LONG", 49938.75, "")
    assert any("BTCUSDT" in r.getMessage() and "epoch" in r.getMessage().lower()
               for r in caplog.records), caplog.text
    # the hash itself is unchanged
    assert h_empty == compute_dedup_hash("BTCUSDT", "LONG", 49938.75, "")


def test_unparseable_timestamp_is_logged(caplog):
    with caplog.at_level(logging.WARNING, logger="audit_trail.recorder"):
        compute_dedup_hash("SOLUSDT", "SHORT", 132.5, "2026-12-30 20:20:15 UTC")
    assert any("SOLUSDT" in r.getMessage() for r in caplog.records), caplog.text


def test_parseable_timestamp_is_not_logged(caplog):
    with caplog.at_level(logging.WARNING, logger="audit_trail.recorder"):
        compute_dedup_hash("SOLUSDT", "SHORT", 132.5, "2026-12-30T20:20:15+00:00")
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING], caplog.text


def test_distinct_timestamps_still_hash_distinctly():
    a = compute_dedup_hash("BTCUSDT", "LONG", 49938.75, "2026-12-26T01:17:59+00:00")
    b = compute_dedup_hash("BTCUSDT", "LONG", 49938.75, "2026-12-26T03:15:16+00:00")
    z = compute_dedup_hash("BTCUSDT", "LONG", 49938.75, "")
    assert len({a, b, z}) == 3


def test_duplicate_dedup_hash_is_logged_not_silent(caplog, monkeypatch):
    """A UNIQUE violation on dedup_hash must leave a trace, not just return None."""
    import pathlib
    import sqlite3

    from audit_trail import recorder

    conn = sqlite3.connect(":memory:")
    schema = pathlib.Path(recorder.__file__).with_name("schema.sql").read_text()
    conn.executescript(schema)
    conn.execute("PRAGMA foreign_keys = OFF")
    monkeypatch.setattr(recorder, "get_connection", lambda: conn)
    monkeypatch.setattr(recorder, "_HAS_MYSQL", False)
    monkeypatch.setattr(recorder, "derive_asset_class", lambda s: "CRYPTO")
    monkeypatch.setattr(recorder, "_now_iso", lambda: "2026-12-30T22:00:00+00:00")

    pick = {"symbol": "BTCUSDT", "direction": "LONG", "entry_price": 49938.75,
            "timestamp": "2026-12-26T01:17:59+00:00"}
    with caplog.at_level(logging.WARNING, logger="audit_trail.recorder"):
        first = recorder.record_raw_pick("AlphaEngine", pick, "run-1")
        second = recorder.record_raw_pick("AlphaEngine", pick, "run-1")
    assert first and second is None
    assert any("record_raw_pick failed" in r.getMessage()
               and "IntegrityError" in r.getMessage() for r in caplog.records), caplog.text


def test_record_reads_engine_stamp_aliases(monkeypatch):
    """2026-12-31: engines stamp emitted_at / entry_time / created_at, not timestamp.

    record_raw_pick read only timestamp/generated_at/time, so those picks were
    stored with an empty signal_timestamp and an epoch-0 dedup hash.
    """
    import pathlib
    import sqlite3

    from audit_trail import recorder

    conn = sqlite3.connect(":memory:")
    conn.executescript(pathlib.Path(recorder.__file__).with_name("schema.sql").read_text())
    conn.execute("PRAGMA foreign_keys = OFF")
    monkeypatch.setattr(recorder, "get_connection", lambda: conn)
    monkeypatch.setattr(recorder, "_HAS_MYSQL", False)
    monkeypatch.setattr(recorder, "derive_asset_class", lambda s: "CRYPTO")
    monkeypatch.setattr(recorder, "_now_iso", lambda: "2026-12-31T00:10:00+00:00")

    for pick in (
        {"symbol": "ARKMUSDT", "direction": "LONG", "entry_price": 0.42,
         "emitted_at": "2026-12-30T13:21:53+00:00"},
        {"symbol": "SOLUSDT", "direction": "LONG", "entry_price": 132.5,
         "entry_time": "2026-12-30T20:20:15+00:00"},
        {"symbol": "BNBUSDT", "direction": "LONG", "entry_price": 431.77,
         "timestamp": "2026-12-04 19:35:54 EST"},
    ):
        assert recorder.record_raw_pick("AlphaEngine", pick, "run-1")

    got = {r[0]: r[1] for r in conn.execute("select symbol, signal_timestamp from raw_picks")}
    assert got["ARKMUSDT"] == "2026-12-30T13:21:53+00:00"
    assert got["SOLUSDT"] == "2026-12-30T20:20:15+00:00"
    assert got["BNBUSDT"] == "2026-12-04T19:35:54-05:00"
