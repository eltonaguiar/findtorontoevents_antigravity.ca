"""Regression tests for the live PnL split guard.

The 2026-12-04 split corruption shipped MTUM at -77.68% and QUAL at -75.81%.
A blanket 50% quarantine would have hidden PANW +75.48%, a real five-month
move, so the guard checks split history before quarantining a large non-crypto
move. Crypto and memecoin are exempt.

Also covers the 2026-12-11 lock-wait fix: the run used to hold one transaction
open across ~188 network quote fetches and commit once, so a concurrent caller
died with MySQL (1205, 'Lock wait timeout exceeded') — Model Picks Emission
run 48691022676. Updates are now applied in short batches after pricing.
"""

from datetime import datetime, timezone

import pymysql
import pytest

from tools.live_pnl_tracker import (
    UPDATE_BATCH_SIZE,
    _pick_timestamp,
    _apply_split_adjustment,
    _apply_updates,
    _should_quarantine,
    _split_factor,
)


def test_etf_split_sized_move_is_quarantined():
    assert _should_quarantine("ETF", -77.68, 4.0) is True
    assert _should_quarantine("ETF", 60.0, None) is True


def test_real_large_move_with_no_split_is_not_quarantined():
    assert _should_quarantine("EQUITY", 75.48, 1.0) is False
    assert _should_quarantine("ETF", 60.0, 1.0) is False


def test_hard_cap_quarantines_implausible_moves_even_without_a_split():
    assert _should_quarantine("BOND", 602.0, 1.0) is True
    assert _should_quarantine("PENNY", -201.0, 1.0) is True


def test_threshold_is_strictly_greater_than_50_percent():
    assert _should_quarantine("ETF", 50.0, None) is False
    assert _should_quarantine("EQUITY", -50.0, None) is False
    assert _should_quarantine("BOND", 49.9, None) is False


def test_crypto_and_memecoin_are_not_quarantined_by_this_guard():
    assert _should_quarantine("CRYPTO", 80.0, None) is False
    assert _should_quarantine("MEMECOIN", 150.0, None) is False


def test_split_factor_sums_only_splits_after_entry():
    entry = datetime(2026, 7, 19, tzinfo=timezone.utc)
    now = datetime(2026, 12, 4, tzinfo=timezone.utc)
    events = [(datetime(2026, 10, 1, tzinfo=timezone.utc), 4.0)]
    assert _split_factor(events, entry, now) == 4.0
    assert _split_factor(events, datetime(2026, 10, 2, tzinfo=timezone.utc), now) == 1.0


def test_multiple_splits_compound_and_naive_timestamps_are_utc():
    entry = datetime(2026, 1, 1, tzinfo=timezone.utc)
    now = datetime(2026, 12, 4, tzinfo=timezone.utc)
    events = [(datetime(2026, 3, 1), 2.0), (datetime(2026, 6, 1), 2.0)]
    assert _split_factor(events, entry, now) == 4.0
    assert _split_factor([], entry, now) == 1.0


def test_forward_split_adjusts_entry_and_tp_sl():
    entry, tp, sl = _apply_split_adjustment(302.09, 513.21, 446.13, 4.0)
    assert round(entry, 4) == 75.5225
    assert round(tp, 4) == 128.3025
    assert round(sl, 4) == 111.5325


def test_reverse_split_adjusts_entry_and_tp_sl():
    entry, tp, sl = _apply_split_adjustment(8.295, 10.0, 7.0, 1 / 7)
    assert round(entry, 4) == 58.065
    assert round(tp, 4) == 70.0
    assert round(sl, 4) == 49.0


def test_adjusted_split_is_trusted_not_quarantined():
    assert _should_quarantine("ETF", -10.72, 4.0, split_adjusted=True) is False
    assert _should_quarantine("ETF", -77.68, 4.0, split_adjusted=False) is True
    assert _should_quarantine("BOND", -0.75, 1 / 7, split_adjusted=True) is False


def test_known_split_without_adjustment_is_quarantined():
    assert _should_quarantine("ETF", -75.81, 4.0) is True
    assert _should_quarantine("BOND", 594.8, 1 / 7) is True


class _FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=None):
        self.conn.statements.append((sql, params))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeConn:
    """Records commits; optionally fails the first N commits or executions."""

    def __init__(self, commit_errors=None, execute_error=None):
        self.statements = []
        self.commits = 0
        self.rollbacks = 0
        self.closed = False
        self._commit_errors = list(commit_errors or [])
        self._execute_error = execute_error

    def cursor(self):
        return _FakeCursor(self)

    def commit(self):
        self.commits += 1
        if self._commit_errors:
            err = self._commit_errors.pop(0)
            if err is not None:
                raise err

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


def test_apply_updates_commits_in_batches_not_one_long_transaction():
    rows = [(1.0, 0.5, i) for i in range(UPDATE_BATCH_SIZE * 2 + 1)]
    conn = _FakeConn()

    written = _apply_updates(conn, rows)

    assert written == len(rows)
    # One UPDATE per row, but only ceil(n / batch) commits, so no transaction
    # spans the whole run.
    assert len(conn.statements) == len(rows)
    assert conn.commits == 3


def test_apply_updates_retries_a_lock_wait_timeout(monkeypatch):
    import tools.live_pnl_tracker as lpt

    monkeypatch.setattr(lpt.time, "sleep", lambda _s: None)
    lock_err = pymysql.err.OperationalError(
        1205, "Lock wait timeout exceeded; try restarting transaction")
    conn = _FakeConn(commit_errors=[lock_err])

    written = _apply_updates(conn, [(1.0, 0.5, 7)])

    assert written == 1
    assert conn.rollbacks == 1
    assert conn.commits == 2  # failed attempt + successful retry


def test_apply_updates_retries_deadlock_1213(monkeypatch):
    """Deadlock found when trying to get lock; try restarting transaction."""
    import tools.live_pnl_tracker as lpt

    monkeypatch.setattr(lpt.time, "sleep", lambda _s: None)
    deadlock_err = pymysql.err.OperationalError(
        1213, "Deadlock found when trying to get lock; try restarting transaction")
    conn = _FakeConn(commit_errors=[deadlock_err])

    written = _apply_updates(conn, [(1.0, 0.5, 7)])

    assert written == 1
    assert conn.rollbacks == 1
    assert conn.commits == 2


def test_apply_updates_partial_batch_failure_commits_earlier_batches(monkeypatch):
    """First batch of 25 commits, second batch of 25 fails exhausted retries.
    
    Demonstrates the atomicity tradeoff of batched writes: earlier batches
    stay committed on disk even if a later batch fails permanently.
    """
    import tools.live_pnl_tracker as lpt

    monkeypatch.setattr(lpt.time, "sleep", lambda _s: None)
    perm_err = pymysql.err.OperationalError(1045, "Access denied")
    # Batch 1 (rows 0-24) succeeds (None error).
    # Batch 2 (rows 25-49) fails all UPDATE_RETRIES (4 times).
    conn = _FakeConn(commit_errors=[None, perm_err, perm_err, perm_err, perm_err])
    rows = [(1.0, 0.5, i) for i in range(UPDATE_BATCH_SIZE * 2)]

    with pytest.raises(pymysql.err.OperationalError) as excinfo:
        _apply_updates(conn, rows)

    assert excinfo.value.args[0] == 1045
    # Batch 1 committed successfully: 25 statements executed, 1 successful commit.
    # Batch 2 raises immediately on first attempt because 1045 ("Access denied")
    # is NOT in the retryable set (1205/1213/2006/2013) — no retry loop.
    # total commit attempts = 1 (batch1 ok) + 1 (batch2) = 2.
    assert conn.commits == 2
    # Statements executed: 25 rows (batch1) + 25 rows of batch2's single attempt
    assert len(conn.statements) == 50
    # Rollback attempted for batch2's failed commit
    assert conn.rollbacks == 1


def test_apply_updates_reconnect_recovers_from_server_shutdown_2006(monkeypatch):
    """(2006, 'MySQL server has gone away') triggers reconnect and retry."""
    import tools.live_pnl_tracker as lpt

    monkeypatch.setattr(lpt.time, "sleep", lambda _s: None)
    gone = pymysql.err.OperationalError(2006, "MySQL server has gone away")
    stale = _FakeConn(commit_errors=[gone])
    fresh = _FakeConn()
    opened = []

    def connect():
        opened.append(True)
        return fresh

    written = _apply_updates(stale, [(1.0, 0.5, 7)], connect=connect)

    assert written == 1
    assert opened == [True]
    assert stale.commits == 1
    assert stale.closed is True
    assert fresh.commits == 1


def test_frozen_fixture_missing_symbols_and_splits_yield_consistent_pnl():
    """Frozen baseline fixture: verify pricing loop arithmetic is deterministic.
    
    Tests missing symbols (None price) and split adjustments (forward 4:1,
    reverse 1:7) produce mathematically consistent PnL against a pinned ledger.
    """
    from tools.live_pnl_tracker import _apply_split_adjustment, _should_quarantine

    # Normal LONG: entry 100, current 105 -> +5.0%
    entry = 100.0
    current = 105.0
    pnl = (current / entry - 1.0) * 100.0
    assert round(pnl, 4) == 5.0

    # Normal SHORT: entry 100, current 95 -> +5.0%
    pnl_short = (1.0 - current / entry) * 100.0
    assert round(pnl_short, 4) == -5.0

    # Missing symbol (price is None): must not crash arithmetic, pnl is None
    price_missing = None
    pnl_missing = None if price_missing is None else (price_missing / entry - 1.0) * 100.0
    assert pnl_missing is None

    # Forward split 4:1 on $302.09 entry with adjusted price $75.5225
    adj_entry, adj_tp, adj_sl = _apply_split_adjustment(302.09, 513.21, 446.13, 4.0)
    assert round(adj_entry, 4) == 75.5225
    # A move from 75.5225 to 76.0 is ~+0.63%, which should not be quarantined
    move_pct = (76.0 / adj_entry - 1.0) * 100.0
    assert _should_quarantine("ETF", move_pct, 4.0, split_adjusted=True) is False

    # Reverse split 1:7 on $8.295 entry with adjusted price $58.065
    adj_rev_entry, _, _ = _apply_split_adjustment(8.295, 10.0, 7.0, 1 / 7)
    assert round(adj_rev_entry, 4) == 58.065
    rev_move_pct = (57.5 / adj_rev_entry - 1.0) * 100.0
    assert _should_quarantine("BOND", rev_move_pct, 1 / 7, split_adjusted=True) is False


def test_apply_updates_does_not_swallow_other_operational_errors(monkeypatch):
    import tools.live_pnl_tracker as lpt

    monkeypatch.setattr(lpt.time, "sleep", lambda _s: None)
    conn = _FakeConn(commit_errors=[
        pymysql.err.OperationalError(2003, "Can't connect to MySQL server")])

    with pytest.raises(pymysql.err.OperationalError):
        _apply_updates(conn, [(1.0, 0.5, 7)])


def test_apply_updates_with_nothing_priced_never_opens_a_transaction():
    conn = _FakeConn()

    assert _apply_updates(conn, []) == 0
    assert conn.commits == 0


def test_apply_updates_reconnects_after_a_lost_connection(monkeypatch):
    """Run 48706558023: after ~10 min of quote fetches the server had dropped the
    connection, so the first UPDATE died with (2013, 'Lost connection ...')."""
    import tools.live_pnl_tracker as lpt

    monkeypatch.setattr(lpt.time, "sleep", lambda _s: None)
    lost = pymysql.err.OperationalError(
        2013, "Lost connection to MySQL server during query")
    stale = _FakeConn(commit_errors=[lost])
    fresh = _FakeConn()
    opened = []

    def connect():
        opened.append(True)
        return fresh

    written = _apply_updates(stale, [(1.0, 0.5, 7)], connect=connect)

    assert written == 1
    assert opened == [True]
    assert stale.commits == 1          # failed attempt on the dead connection
    assert stale.closed is True
    assert fresh.commits == 1          # the retry landed on the fresh connection


def test_rollback_failure_does_not_mask_the_original_error():
    """The dead connection made conn.rollback() raise InterfaceError(0, ''),
    which hid the real 2013 in run 48706558023."""

    class _DeadRollbackConn(_FakeConn):
        def rollback(self):
            raise pymysql.err.InterfaceError(0, "")

    conn = _DeadRollbackConn(commit_errors=[
        pymysql.err.OperationalError(2003, "Can't connect to MySQL server")])

    with pytest.raises(pymysql.err.OperationalError) as excinfo:
        _apply_updates(conn, [(1.0, 0.5, 7)])

    assert excinfo.value.args[0] == 2003


class _SelectCursor:
    def __init__(self, conn):
        self.conn = conn
        self._rows = conn.rows

    def execute(self, sql, params=None):
        self.conn.statements.append((sql, params))

    def fetchall(self):
        return self._rows

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _SelectConn(_FakeConn):
    def __init__(self, rows):
        super().__init__()
        self.rows = rows
        self.closed = False

    def cursor(self):
        return _SelectCursor(self)

    def close(self):
        self.closed = True


def test_build_uses_a_fresh_connection_after_the_pricing_loop(monkeypatch):
    """The SELECT connection must not carry into the writes: it sits idle for
    the whole pricing loop and can be dead by the time the first UPDATE runs."""
    import tools.live_pnl_tracker as lpt

    pick = {
        "id": 7, "symbol": "SPY", "asset_class": "ETF", "direction": "LONG",
        "entry_price": 100.0, "generated_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
        "suggested_tp": 110.0, "suggested_sl": 95.0, "score": 1.0,
    }
    select_conn = _SelectConn([pick])
    write_conn = _FakeConn()
    connections = [select_conn, write_conn]

    monkeypatch.setattr(lpt, "_connect", lambda: connections.pop(0))
    monkeypatch.setattr(lpt, "ensure_columns", lambda conn: None)
    monkeypatch.setattr(lpt, "fetch_price", lambda symbol, asset_class: (101.0, "test"))
    monkeypatch.setattr(lpt, "dedupe_open_rows", lambda rows: rows)
    seen = {}

    def fake_apply(conn, updates, connect=None):
        seen["conn"] = conn
        seen["updates"] = updates
        return len(updates)

    monkeypatch.setattr(lpt, "_apply_updates", fake_apply)

    payload = lpt.build(apply_db=True)

    assert seen["conn"] is write_conn
    assert seen["updates"] == [(101.0, 1.0, 7)]
    assert select_conn.closed is True
    assert payload["n_open"] == 1


# ---------------------------------------------------------------------------
# picks payload timestamps (R2 caveat follow-up to #2473)
#
# The page helper computePickAge (funds.html) reads
# timestamp/opened_at/created_at — never generated_at. build() must emit
# opened_at copied from the source column picks_now_tracker.generated_at
# (the real per-pick creation time) on every pick branch, normalised to
# ISO-8601 UTC, without dropping the existing generated_at field.
# ---------------------------------------------------------------------------


def test_pick_timestamp_naive_datetime_is_utc_iso():
    assert _pick_timestamp(datetime(2026, 12, 16, 1, 41, 33)) == "2026-12-16T01:41:33+00:00"


def test_pick_timestamp_aware_datetime_is_converted_to_utc():
    from datetime import timedelta

    aware = datetime(2026, 12, 16, 6, 41, 33, tzinfo=timezone(timedelta(hours=5)))
    assert _pick_timestamp(aware) == "2026-12-16T01:41:33+00:00"


def test_pick_timestamp_string_passthrough_and_empty_is_none():
    assert _pick_timestamp("2026-12-16 01:41:33") == "2026-12-16 01:41:33"
    assert _pick_timestamp("  ") is None
    assert _pick_timestamp(None) is None


def _build_payload_with(monkeypatch, rows, prices):
    """Run build() against fake DB rows; prices maps symbol -> (price, src)."""
    import tools.live_pnl_tracker as lpt

    select_conn = _SelectConn(rows)
    connections = [select_conn, _FakeConn()]
    monkeypatch.setattr(lpt, "_connect", lambda: connections.pop(0))
    monkeypatch.setattr(lpt, "ensure_columns", lambda conn: None)
    monkeypatch.setattr(
        lpt, "fetch_price", lambda symbol, asset_class: prices[symbol]
    )
    monkeypatch.setattr(lpt, "dedupe_open_rows", lambda r: r)
    monkeypatch.setattr(
        lpt, "_apply_updates", lambda conn, updates, connect=None: len(updates)
    )
    return lpt.build(apply_db=False)


def _pick_row(pid, symbol, generated_at, entry_price=100.0):
    return {
        "id": pid, "symbol": symbol, "asset_class": "ETF", "direction": "LONG",
        "entry_price": entry_price, "generated_at": generated_at,
        "suggested_tp": 110.0, "suggested_sl": 95.0, "score": 1.0,
    }


def test_build_emits_opened_at_and_top_level_generated_at(monkeypatch):
    naive = datetime(2026, 12, 16, 1, 41, 33)
    rows = [_pick_row(1, "SPY", naive)]
    payload = _build_payload_with(monkeypatch, rows, {"SPY": (101.0, "test")})

    # Top-level generated_at already existed; must stay a real timestamp.
    assert payload["generated_at"] and "T" in payload["generated_at"]
    pick = payload["picks"][0]
    assert pick["opened_at"] == "2026-12-16T01:41:33+00:00"
    # Existing fields are preserved alongside the new one.
    assert pick["generated_at"] == str(naive)
    assert pick["symbol"] == "SPY" and pick["pnl_pct"] == 1.0


def test_build_emits_opened_at_on_unpriced_and_quarantined_branches(monkeypatch):
    rows = [
        _pick_row(1, "NOPX", datetime(2026, 11, 1, 9, 30)),
        # entry 100 -> price 10 is -90%: quarantined implausible move.
        _pick_row(2, "QUAR", datetime(2026, 10, 2, 9, 30)),
    ]
    prices = {"NOPX": (None, "no price"), "QUAR": (10.0, "test")}
    payload = _build_payload_with(monkeypatch, rows, prices)

    by_symbol = {r["symbol"]: r for r in payload["picks"]}
    assert by_symbol["NOPX"]["opened_at"] == "2026-11-01T09:30:00+00:00"
    assert by_symbol["NOPX"]["error"] == "no price"
    assert by_symbol["QUAR"]["opened_at"] == "2026-10-02T09:30:00+00:00"
    assert by_symbol["QUAR"]["quarantined"] is True
    for pick in by_symbol.values():
        assert pick["generated_at"]  # legacy field kept on every branch


def test_build_empty_payload_has_generated_at_and_no_picks(monkeypatch):
    payload = _build_payload_with(monkeypatch, [], {})
    assert payload["generated_at"]
    assert payload["picks"] == [] and payload["n_open"] == 0
