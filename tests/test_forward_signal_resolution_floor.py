"""A signal must not resolve on a quote that predates it.

The producer (forward_trade_executor_v2.py) imported a pick and then, in the same
run, "resolved" it against one live quote - the exit price being the pick's own
TP or SL by construction. `created_at` was the import clock, so the report's
`avg_duration_days` was the gap between two adjacent shell steps and its
`avg_pnl`/`win_rate` were design targets, not outcomes (see
reports/quality/latest.json, metric_semantics).

These tests lock the fix:
  * `signal_ts` carries the signal's OWN generation time, taken from the
    producer JSON (timestamp / created_at / entry_time / entryDate), falling
    back to the producer file's own header when a pick carries none
    (metadata.generated_at / generated_at / top-level timestamp);
  * a breach only resolves when the observation is in a LATER MINUTE than
    `signal_ts`;
  * a signal with no known generation time is never resolved;
  * a stale producer (newest timestamp older than the expiry window) is
    rejected loudly instead of being imported;
  * expiry stays keyed on `created_at`, so no signal changes its lifecycle.
"""
from __future__ import annotations

import importlib.util
import logging
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def fte2(tmp_path_factory):
    """Load forward_trade_executor_v2.py with its side effects contained.

    The module installs a FileHandler on `forward_tracking.log` and puts
    KIMI_RISEOFTHECLAW on sys.path at import time, so it is loaded inside a
    scratch cwd and sys.path is restored right after.
    """
    scratch = tmp_path_factory.mktemp("fte2-import")
    saved_cwd = os.getcwd()
    saved_path = list(sys.path)
    os.chdir(scratch)
    try:
        spec = importlib.util.spec_from_file_location(
            "fte2_under_test", ROOT / "forward_trade_executor_v2.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = saved_path
        os.chdir(saved_cwd)
    # The module calls logging.basicConfig, which installs a root FileHandler
    # pointing into the scratch dir. Remove it so the rest of the session does
    # not write to a file under pytest's temp tree.
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler, logging.FileHandler):
            root.removeHandler(handler)
            handler.close()
    return module


@pytest.fixture
def executor(fte2, tmp_path, monkeypatch):
    """A ForwardTradeExecutor with a scratch DB and no network calls."""
    ex = fte2.ForwardTradeExecutor(db_path=str(tmp_path / "forward_tracking.db"))
    # Deterministic TP/SL: entry 100 -> TP 110, SL 90. No ATR fetch.
    monkeypatch.setattr(
        ex, "recalculate_tp_sl", lambda entry, direction, symbol: (entry * 1.1, entry * 0.9)
    )
    return ex


def _pick(pick_id: str, **extra):
    pick = {
        "id": pick_id,
        "symbol": "SPY",
        "direction": "LONG",
        "entry_price": 100.0,
        "take_profit": 110.0,
        "stop_loss": 90.0,
    }
    pick.update(extra)
    return pick


def _write_picks(tmp_path, name, picks):
    path = tmp_path / name
    path.write_text(__import__("json").dumps({"picks": picks}), encoding="utf-8")
    return str(path)


def _write_source(tmp_path, name, picks, **header):
    """Write a producer file with a header (metadata.generated_at etc.)."""
    path = tmp_path / name
    path.write_text(__import__("json").dumps({**header, "picks": picks}), encoding="utf-8")
    return str(path)


def _utc_naive(**kwargs):
    return (datetime.now(timezone.utc) - timedelta(**kwargs)).replace(
        tzinfo=None, microsecond=0
    )


def _rows(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(
            "SELECT id, status, signal_ts, created_at FROM signals ORDER BY id"
        ).fetchall()
    finally:
        conn.close()


def test_file_level_generated_at_imports_and_resolves_on_later_breach(
    executor, fte2, tmp_path, monkeypatch
):
    """genome/active_picks.json shape: no pick timestamps, only metadata.generated_at.

    The file-level clock must stamp every pick's signal_ts, and a TP breach
    30 minutes after that stamp must resolve the signal to TP_HIT.
    """
    file_ts = _utc_naive(hours=1)
    path = _write_source(
        tmp_path,
        "genome_active_picks.json",
        [_pick("genome_1")],
        metadata={"generated_at": file_ts.isoformat()},
    )

    executor.import_from_json(path, "dna_genome")

    rows = _rows(executor.db_path)
    assert len(rows) == 1
    assert rows[0][0] == "genome_1"
    assert rows[0][2] == file_ts.isoformat(), (
        "a pick with no timestamp must carry the file-level metadata.generated_at"
    )

    monkeypatch.setattr(executor, "fetch_current_price", lambda symbol: 111.0)
    signal = fte2.ActiveSignal(
        id="genome_1",
        symbol="SPY",
        direction="LONG",
        entry_price=100.0,
        tp_price=110.0,
        sl_price=90.0,
        risk_reward=2.0,
        created_at=datetime.now(),
        system="dna_genome",
        quality_score=70.0,
        signal_ts=datetime.fromisoformat(rows[0][2]),
    )
    status = executor.check_signal_resolution(
        signal, observed_at=file_ts + timedelta(minutes=30)
    )
    assert status == fte2.SignalStatus.TP_HIT

    # The scan path resolves it in the DB too.
    executor.scan_all_signals()
    rows = _rows(executor.db_path)
    assert rows[0][1] == "tp_hit", "the file-level-timestamped signal must resolve"


def test_file_level_only_stale_source_is_rejected_and_imports_zero_rows(
    executor, tmp_path, caplog
):
    """A 9-month-old metadata.generated_at with no pick timestamps is a stale source."""
    old = _utc_naive(days=270)
    path = _write_source(
        tmp_path,
        "genome_stale_active_picks.json",
        [_pick("genome_stale_1")],
        metadata={"generated_at": old.isoformat()},
    )

    with caplog.at_level(logging.WARNING, logger="fte2_under_test"):
        executor.import_from_json(path, "dna_genome")

    assert _rows(executor.db_path) == [], "a stale source must import 0 rows"
    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any(
        "STALE SOURCE" in msg and "genome_stale_active_picks.json" in msg
        for msg in warnings
    ), warnings


def test_fresh_file_with_one_stale_pick_rejects_only_that_pick(
    executor, tmp_path, caplog
):
    """The file clock is fresh: the pick-level old timestamp is rejected, the rest imports."""
    file_ts = _utc_naive(hours=1)
    old = _utc_naive(days=270)
    path = _write_source(
        tmp_path,
        "genome_mixed_picks.json",
        # fresh_1 inherits the fresh file clock; old_1 carries its own 9-month-old stamp
        [_pick("fresh_1"), _pick("old_1", timestamp=old.strftime("%Y-%m-%dT%H:%M:%SZ"))],
        metadata={"generated_at": file_ts.isoformat()},
    )

    with caplog.at_level(logging.WARNING, logger="fte2_under_test"):
        executor.import_from_json(path, "dna_genome")

    rows = _rows(executor.db_path)
    assert [r[0] for r in rows] == ["fresh_1"], "only the stale pick is rejected"
    assert rows[0][2] == file_ts.isoformat()

    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any(
        "STALE SIGNAL" in msg and "old_1" in msg for msg in warnings
    ), warnings


def test_file_with_no_timestamp_anywhere_stores_null_and_never_resolves(
    executor, tmp_path, monkeypatch
):
    """No pick timestamp and no file-level clock: NULL signal_ts, never resolves."""
    path = _write_source(
        tmp_path,
        "genome_no_ts.json",
        [_pick("none_1")],
        metadata={"engine": "DNA_Permutation_Engine"},
    )

    executor.import_from_json(path, "dna_genome")

    rows = _rows(executor.db_path)
    assert len(rows) == 1
    assert rows[0][2] is None, "no timestamp anywhere must store signal_ts NULL"

    monkeypatch.setattr(executor, "fetch_current_price", lambda symbol: 111.0)
    executor.scan_all_signals()

    rows = _rows(executor.db_path)
    assert rows[0][1] == "open", "a NULL-signal_ts signal must never resolve"


def test_top_level_generated_at_and_timestamp_are_used_when_metadata_is_absent(
    executor, tmp_path
):
    """Fallback order: metadata.generated_at, then top-level generated_at, then timestamp."""
    fresh = _utc_naive(hours=1)
    gen = _write_source(
        tmp_path, "top_generated_at.json", [_pick("top_gen_1")],
        generated_at=fresh.isoformat(),
    )
    ts = _write_source(
        tmp_path, "top_timestamp.json", [_pick("top_ts_1")],
        timestamp=fresh.isoformat() + "Z",
    )

    executor.import_from_json(gen, "dna_genome")
    executor.import_from_json(ts, "dna_genome")

    rows = _rows(executor.db_path)
    assert [(r[0], r[2]) for r in rows] == [
        ("top_gen_1", fresh.isoformat()),
        ("top_ts_1", fresh.isoformat()),
    ]


def test_stale_nine_month_timestamp_is_rejected_and_count_does_not_grow(
    executor, fte2, tmp_path, caplog
):
    """A 9-month-old producer timestamp is a stale producer, not a live signal.

    The row must not be inserted at all, the run must say so loudly, and the
    signal count must not grow.
    """
    # Relative to now, never a fixed date: the executor rejects a source whose
    # newest timestamp is older than its 72h expiry window, so a hardcoded
    # "fresh" date silently turns this test red ~72h after it was written
    # (2026-12-27: 2026-12-24T13:00:26Z was already 42 min past the cutoff).
    now = datetime.now(timezone.utc)
    fresh = _write_picks(
        tmp_path, "fresh.json",
        [_pick("fresh_1", timestamp=(now - timedelta(hours=1)).isoformat())]
    )
    stale = _write_picks(
        tmp_path, "stale.json",
        [_pick("stale_1", timestamp=(now - timedelta(days=270)).isoformat())]
    )

    executor.import_from_json(fresh, "alpha_engine")
    before = _rows(executor.db_path)
    assert len(before) == 1

    with caplog.at_level(logging.WARNING, logger="fte2_under_test"):
        executor.import_from_json(stale, "genome")

    after = _rows(executor.db_path)
    assert len(after) == 1, "a stale source must not add rows"
    assert [r[0] for r in after] == ["fresh_1"]

    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any("STALE" in msg for msg in warnings), warnings
    assert any("stale.json" in msg for msg in warnings), warnings


def test_missing_timestamp_imports_with_null_signal_ts_and_never_resolves(
    executor, fte2, tmp_path, monkeypatch
):
    """No generation time means no resolution, even with a quote past TP."""
    path = _write_picks(tmp_path, "no_ts.json", [_pick("no_ts_1")])

    executor.import_from_json(path, "kimi")

    rows = _rows(executor.db_path)
    assert len(rows) == 1
    assert rows[0][0] == "no_ts_1"
    assert rows[0][2] is None, "a pick with no timestamp must store signal_ts NULL"

    # A live quote well past the take-profit must not resolve it.
    monkeypatch.setattr(executor, "fetch_current_price", lambda symbol: 200.0)
    executor.scan_all_signals()

    rows = _rows(executor.db_path)
    assert rows[0][1] == "open", "a signal with signal_ts NULL must never resolve"

    # And the resolution check itself refuses it, however far in the future.
    signal = fte2.ActiveSignal(
        id="no_ts_1",
        symbol="SPY",
        direction="LONG",
        entry_price=100.0,
        tp_price=110.0,
        sl_price=90.0,
        risk_reward=2.0,
        created_at=datetime.now(),
        system="kimi",
        quality_score=70.0,
        signal_ts=None,
    )
    status = executor.check_signal_resolution(
        signal, observed_at=datetime.now() + timedelta(days=365)
    )
    assert status == fte2.SignalStatus.OPEN


def test_same_minute_breach_does_not_resolve_until_a_later_observation(
    executor, fte2, monkeypatch
):
    """A quote taken in the signal's own minute cannot confirm the signal."""
    now = datetime.now().replace(second=0, microsecond=0)
    signal = fte2.ActiveSignal(
        id="same_minute_1",
        symbol="SPY",
        direction="LONG",
        entry_price=100.0,
        tp_price=110.0,
        sl_price=90.0,
        risk_reward=2.0,
        created_at=now,
        system="alpha_engine",
        quality_score=70.0,
        signal_ts=now,
    )
    monkeypatch.setattr(executor, "fetch_current_price", lambda symbol: 200.0)

    # Same minute, later second: still not a confirmation.
    status = executor.check_signal_resolution(
        signal, observed_at=now + timedelta(seconds=30)
    )
    assert status == fte2.SignalStatus.OPEN

    # A later minute is a real observation after the signal existed.
    status = executor.check_signal_resolution(
        signal, observed_at=now + timedelta(minutes=2)
    )
    assert status == fte2.SignalStatus.TP_HIT


def test_expiry_still_keyed_on_created_at_with_the_72h_window(executor, fte2):
    """Expiry must not move to signal_ts: the 72h window is unchanged."""
    now = datetime.now()

    def make(created_at, signal_ts):
        return fte2.ActiveSignal(
            id="expiry_probe",
            symbol="SPY",
            direction="LONG",
            entry_price=100.0,
            tp_price=110.0,
            sl_price=90.0,
            risk_reward=2.0,
            created_at=created_at,
            system="alpha_engine",
            quality_score=70.0,
            signal_ts=signal_ts,
        )

    # 71h old on the import clock: not expired.
    assert executor.check_expiration(make(now - timedelta(hours=71), now)) is False
    # 73h old on the import clock: expired.
    assert executor.check_expiration(make(now - timedelta(hours=73), now)) is True
    # A recent import with an ancient signal_ts is NOT expired: expiry reads
    # created_at only.
    assert (
        executor.check_expiration(make(now, now - timedelta(days=200))) is False
    )


def test_existing_database_without_signal_ts_is_migrated(fte2, tmp_path):
    """An existing forward_tracking.db gains the column instead of failing."""
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE signals (
            id TEXT PRIMARY KEY,
            symbol TEXT NOT NULL,
            direction TEXT NOT NULL,
            entry_price REAL NOT NULL,
            tp_price REAL NOT NULL,
            sl_price REAL NOT NULL,
            risk_reward REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            system TEXT,
            quality_score REAL,
            status TEXT DEFAULT 'open',
            resolved_at TIMESTAMP,
            exit_price REAL,
            pnl_pct REAL,
            max_profit_pct REAL,
            max_loss_pct REAL,
            resolution_notes TEXT
        )
        """
    )
    conn.commit()
    conn.close()

    fte2.ForwardTradeExecutor(db_path=str(db_path))

    conn = sqlite3.connect(db_path)
    try:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(signals)")}
    finally:
        conn.close()
    assert "signal_ts" in columns
