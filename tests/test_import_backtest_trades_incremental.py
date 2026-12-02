"""Unit tests for the incremental / duplicate guards in
audit_trail/import_backtest_trades.py (no DB, no network).

The scheduled importer must be safe to run on a schedule: without a watermark it
re-inserted ~3,052 historical trades every run. These tests pin the guards that
make a repeat run a no-op:

  * in-run exact dedupe by (symbol, strategy, entry_time, exit_time, pnl_pct)
  * watermark read in PK order, filtering on exit_time strictly newer
  * rows without exit_time are skipped
  * bt_backtest_runs pair dedupe on (strategy, symbol)
  * end-to-end: a second run inserts 0 trades and 0 runs

Added with the fix/bt-import-dedupe-main branch.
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


# ── In-run dedupe ────────────────────────────────────────────────────────────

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


def test_dedupe_key_is_exactly_the_five_tuple():
    # Same symbol/strategy/times but different pnl is NOT a duplicate.
    a = _trade(pnl=1.0)
    b = _trade(pnl=2.0)
    assert len(imp._dedupe_trades([a, b])) == 2


# ── exit_time filter (watermark) ─────────────────────────────────────────────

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


# ── Watermark read ───────────────────────────────────────────────────────────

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


# ── Stateful fake DB to exercise the real insert/watermark path ──────────────
#
# The importer has no schema migration to lean on: the guard lives in the Python
# logic, not a UNIQUE index. So we emulate the two tables just enough for the
# real insert_trades()/insert_runs()/_read_watermark()/_filter_since() code to
# run unchanged across two consecutive "scheduled" invocations.

class _FakeDB:
    def __init__(self):
        self.trades = []   # stored param tuples from insert_trades
        self.runs = []     # stored param tuples from insert_runs
        self._result = None
        self.rowcount = 0

    def execute(self, sql, args=None):
        self.rowcount = 0
        self._result = None
        s = sql.strip()
        if s.startswith("INSERT INTO bt_backtest_trades"):
            self.trades.append(args)
            self.rowcount = 1
        elif s.startswith("INSERT INTO bt_backtest_runs"):
            self.runs.append(args)
            self.rowcount = 1
        elif "SELECT strategy, symbol FROM bt_backtest_runs" in s:
            # RUN_INSERT_SQL tuple: (id, source_db, source_table, strategy, symbol, ...)
            self._result = [(r[3], r[4]) for r in self.runs]
        elif "SELECT imported_at FROM bt_backtest_trades" in s:
            if self.trades:
                self._result = [(max(t[-1] for t in self.trades),)]
            else:
                self._result = [(None,)]
        else:
            self._result = []
        return self.rowcount

    def fetchone(self):
        return self._result[0] if self._result else None

    def fetchall(self):
        return list(self._result or [])


def _closed_trades_with_one_duplicate():
    """Two unique (strategy, symbol) pairs plus one exact duplicate row."""
    base = imp.make_trade(
        symbol="BTCUSDT", direction="LONG", strategy="s1",
        entry_time="2000-01-01 00:00:00", exit_time="2000-01-02 00:00:00",
        pnl_pct=1.0,
    )
    eth = imp.make_trade(
        symbol="ETHUSDT", direction="SHORT", strategy="s2",
        entry_time="2000-01-03 00:00:00", exit_time="2000-01-04 00:00:00",
        pnl_pct=-2.0,
    )
    return [base, dict(base), eth]  # dict(base) is an exact duplicate of base


def _simulate_run(cur, trades, since=None):
    """Mirror main()'s order of operations for one importer invocation."""
    valid = imp._dedupe_trades([t for t in trades if t["pnl_pct"] is not None])
    runs = imp.compute_runs(valid)
    if since is None:
        since = imp._read_watermark(cur)
    new_trades, no_exit = imp._filter_since(valid, since)
    inserted = imp.insert_trades(cur, new_trades)
    runs_inserted = imp.insert_runs(cur, runs)
    return {
        "inserted": inserted,
        "runs_inserted": runs_inserted,
        "since": since,
        "new_trades": new_trades,
        "no_exit": no_exit,
    }


def test_duplicate_rows_collapsed_in_single_run():
    db = _FakeDB()
    res = _simulate_run(db, _closed_trades_with_one_duplicate())
    assert res["since"] is None            # empty table -> full backlog
    assert res["inserted"] == 2            # the duplicate collapsed
    assert len(db.trades) == 2
    assert res["runs_inserted"] == 2       # one run per (strategy, symbol) pair


def test_second_run_inserts_zero_trades_and_zero_runs():
    db = _FakeDB()
    trades = _closed_trades_with_one_duplicate()

    first = _simulate_run(db, trades)
    assert first["inserted"] == 2
    assert first["runs_inserted"] == 2
    assert len(db.trades) == 2
    assert len(db.runs) == 2

    second = _simulate_run(db, trades)     # identical scheduled re-run
    assert second["since"] is not None      # watermark picked up from run 1
    assert second["new_trades"] == []       # nothing newer than the watermark
    assert second["inserted"] == 0
    assert second["runs_inserted"] == 0     # (strategy, symbol) pairs seen
    assert len(db.trades) == 2              # table unchanged
    assert len(db.runs) == 2                # no duplicate run rows


def test_explicit_since_imports_only_strictly_newer_trades():
    db = _FakeDB()
    # BTCUSDT exits 2000-01-02 (<= since), ETHUSDT exits 2000-01-04 (> since).
    res = _simulate_run(
        db, _closed_trades_with_one_duplicate(), since="2000-01-03 00:00:00"
    )
    assert res["inserted"] == 1
    assert [t["symbol"] for t in res["new_trades"]] == ["ETHUSDT"]
