"""A signal must not resolve on a quote that predates it.

The producer (forward_trade_executor_v2.py) imported a pick and then, in the same
run, "resolved" it against one live quote - the exit price being the pick's own
TP or SL by construction. `created_at` was the import clock, so the report's
`avg_duration_days` was the gap between two adjacent shell steps and its
`avg_pnl`/`win_rate` were design targets, not outcomes (see
reports/quality/latest.json, metric_semantics).

These tests lock the fix:
  * `signal_ts` carries the signal's OWN generation time, taken from the
    producer JSON (timestamp / created_at / entry_time / entryDate);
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
from datetime import datetime, timedelta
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


def _rows(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(
            "SELECT id, status, signal_ts, created_at FROM signals ORDER BY id"
        ).fetchall()
    finally:
        conn.close()


def test_stale_nine_month_timestamp_is_rejected_and_count_does_not_grow(
    executor, fte2, tmp_path, caplog
):
    """A 9-month-old producer timestamp is a stale producer, not a live signal.

    The row must not be inserted at all, the run must say so loudly, and the
    signal count must not grow.
    """
    fresh = _write_picks(
        tmp_path, "fresh.json", [_pick("fresh_1", timestamp="2026-12-24T13:00:26Z")]
    )
    stale = _write_picks(
        tmp_path, "stale.json", [_pick("stale_1", timestamp="2026-03-12T00:23:19.069341+00:00")]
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
