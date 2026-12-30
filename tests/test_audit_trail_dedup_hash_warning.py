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
