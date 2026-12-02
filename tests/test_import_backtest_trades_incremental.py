"""Unit tests for the incremental import guards in
audit_trail/import_backtest_trades.py (no DB, no network).

Added 2026-12-01 with the fix that revived the dead bt_backtest_trades
producer: the importer must be safe to run on a schedule, which means it
cannot re-insert every historical closed trade on every run.
"""
from __future__ import annotations

import pytest

from audit_trail import import_backtest_trades as imp


def _trade(symbol="BTCUSDT", strategy="s", entry="2026-05-01 00:00:00",
           exit_time="2026-05-02 00:00:00", pnl=1.0):
    return {
        "symbol": symbol, "strategy": strategy,
        "entry_time": entry, "exit_time": exit_time, "pnl_pct": pnl,
    }


def test_dedupe_trades_collapses_exact_duplicates():
    trades = [_trade(), _trade(), _trade(symbol="ETHUSDT")]
    out = imp._dedupe_trades(trades)
    assert len(out) == 2
    assert [t["symbol"] for t in out] == ["BTCUSDT", "ETHUSDT"]


def test_dedupe_keeps_rows_that_differ_in_one_field():
    trades = [
        _trade(pnl=1.0),
        _trade(pnl=-1.0),
        _trade(exit_time="2026-05-03 00:00:00"),
    ]
    assert len(imp._dedupe_trades(trades)) == 3


def test_filter_since_drops_rows_without_exit_time():
    t = _trade()
    t["exit_time"] = None
    kept, no_exit = imp._filter_since([t], None)
    assert kept == []
    assert no_exit == 1


def test_filter_since_keeps_only_strictly_newer_trades():
    since = "2026-05-13 00:03:45"
    older = _trade(exit_time="2026-05-13 00:03:45")   # equal -> skip
    newer = _trade(exit_time="2026-05-13 00:03:46")
    kept, no_exit = imp._filter_since([older, newer], since)
    assert kept == [newer]
    assert no_exit == 0


def test_filter_since_none_keeps_all_closed_trades():
    kept, no_exit = imp._filter_since([_trade(), _trade(symbol="ETHUSDT")], None)
    assert len(kept) == 2
    assert no_exit == 0


class _FakeCursor:
    def __init__(self, row):
        self._row = row
        self.last_sql = None

    def execute(self, sql, args=None):
        self.last_sql = sql

    def fetchone(self):
        return self._row


def test_read_watermark_returns_string_timestamp():
    cur = _FakeCursor(("2026-05-13 00:03:45",))
    assert imp._read_watermark(cur) == "2026-05-13 00:03:45"
    assert cur.last_sql is not None and "ORDER BY id DESC" in cur.last_sql


def test_read_watermark_empty_table_returns_none():
    assert imp._read_watermark(_FakeCursor((None,))) is None
    assert imp._read_watermark(_FakeCursor(None)) is None
