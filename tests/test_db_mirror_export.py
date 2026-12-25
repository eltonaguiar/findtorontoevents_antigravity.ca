"""Contract tests for ``tools/db_mirror_export.py`` (the on-runner DB export).

Why this exists
---------------
Before 2026-12-24 the export ran inside ``scripts/db_export_runner.php``, a file
uploaded into the 50webs docroot together with the whole per-database credential
map. That file was reachable from the internet and answered
``403 {"error":"Forbidden"}`` / 21 bytes (measured 2026-12-24T20:23:02Z), which is
proof of existence regardless of the status code. The export needs server-side
MySQL access, so it now runs on the self-hosted runner instead, and this file pins
the parts of its output the importer depends on:

* the ``.b64gz`` alignment (base64 in :data:`B64_SLICE` slices, one gzip member) -
  ``_db_import_tmp.php`` streams the file in 3 MB slices and feeds each decoded
  slice to ``inflate_add``, so a second gzip member or a different slice size
  changes the byte stream the importer parses;
* ``SET FOREIGN_KEY_CHECKS=0`` ... ``SET FOREIGN_KEY_CHECKS=1;`` around the whole
  dump, ``DROP TABLE IF EXISTS`` before each ``SHOW CREATE``, ``;\n``-terminated
  statements;
* skip-by-size, budget exhaustion and an empty database each write no file, since
  the upload step globs ``/tmp/db_sync/*.b64gz``.

Everything here runs offline: a fake connection object answers the handful of
cursor calls ``export_database`` makes.
"""
from __future__ import annotations

import base64
import gzip
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tools.db_mirror_export as dme  # noqa: E402

CREATE_SQL = "CREATE TABLE `t` (\n  `id` int NOT NULL,\n  PRIMARY KEY (`id`)\n)"


class _Cursor:
    """Answers the schema queries ``export_database`` issues, in call order."""

    def __init__(self, conn, buffered=None, raw=None):
        self.conn = conn
        self._rows = []

    def execute(self, sql, params=None):
        self.conn.executed.append((sql, params))
        if "information_schema.tables" in sql:
            self._rows = list(self.conn.plan)
        elif "information_schema.columns" in sql:
            self._rows = list(self.conn.columns.get(params[1], []))
        elif sql.startswith("SHOW CREATE TABLE"):
            self._rows = [(params or "t", CREATE_SQL)]
            # export_database calls meta.execute() with the table inlined, then fetchone.
            table = sql.split("`")[1]
            self._rows = [(table, CREATE_SQL)]
        elif sql.startswith("SELECT"):
            self._rows = list(self.conn.rows.pop(0)) if self.conn.rows else []
        else:  # pragma: no cover - unexpected SQL surfaces as a clear failure
            raise AssertionError("unexpected SQL: %r" % (sql,))
        return self

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def fetchmany(self, size):
        if not self._rows:
            return []
        chunk, self._rows = self._rows[:size], self._rows[size:]
        return chunk

    def close(self):
        pass


class _Conn:
    def __init__(self, plan=(), columns=None, rows=()):
        self.plan = list(plan)
        self.columns = dict(columns or {})
        self.rows = [list(r) for r in rows]
        self.executed = []

    def cursor(self, buffered=None, raw=None):
        return _Cursor(self, buffered, raw)


def _decode(path: Path) -> str:
    raw = path.read_bytes()
    return gzip.decompress(base64.b64decode(raw)).decode("utf-8")


def test_sql_value_escapes_round_trip_through_the_importers_parser():
    assert dme.sql_value(None) == b"NULL"
    assert dme.sql_value(3) == b"3"
    assert dme.sql_value(True) == b"1"
    assert dme.sql_value("a'b") == b"'a\\'b'"
    # Backslash first: otherwise the escape added for \n would itself be escaped.
    assert dme.sql_value("a\\b") == b"'a\\\\b'"
    assert dme.sql_value("a\nb") == b"'a\\nb'"
    assert dme.sql_value(b"\x00\x1a") == b"'\\0\\Z'"


def test_binary_columns_become_hex_literals():
    """A BLOB has no quoted form the importer can parse; hex is unambiguous."""
    assert dme.sql_value(b"\x00\xff", "blob") == b"0x00ff"
    assert dme.sql_value("ab", "VARCHAR") == b"'ab'"


def test_dump_is_one_gzip_member_wrapped_in_fixed_slices(tmp_path):
    """The importer streams 3 MB base64 slices into inflate_add; alignment is a contract."""
    plan = [("t", 10)]
    conn = _Conn(plan=plan, columns={"t": [("id", "int")]},
                 rows=[[(i,) for i in range(5)]])
    report = dme.export_database(conn, "db1", tmp_path, 1 << 20, None, 0, log=lambda *_: None)

    out = tmp_path / "db1.b64gz"
    assert out.exists()
    assert report["exported"] == ["t"]
    assert report["rows"] == 5

    encoded = out.read_bytes()
    assert len(encoded) % 4 == 0
    assert b"\n" not in encoded
    # Slice arithmetic: everything but the last slice is exactly B64_SLICE base64 chars.
    slices = [encoded[i:i + (dme.B64_SLICE // 3) * 4]
              for i in range(0, len(encoded), (dme.B64_SLICE // 3) * 4)]
    assert len(slices) == 1
    assert len(slices[0]) <= (dme.B64_SLICE // 3) * 4

    sql = _decode(out)
    assert sql.startswith("-- db_mirror_export of `db1`")
    assert "SET FOREIGN_KEY_CHECKS=0;" in sql
    assert sql.rstrip().endswith("SET FOREIGN_KEY_CHECKS=1;")
    assert "DROP TABLE IF EXISTS `t`;" in sql
    assert "INSERT INTO `t` (`id`) VALUES" in sql
    assert "(0),\n(1),\n(2),\n(3),\n(4);" in sql
    # No spill file survives a clean export.
    assert not list(tmp_path.glob(".*.part"))


def test_generated_columns_are_excluded_from_the_insert_list(tmp_path):
    """The source has two STORED GENERATED columns; naming one makes the import fail."""
    conn = _Conn(plan=[("t", 10)], columns={"t": [("id", "int"), ("n", "int")]},
                 rows=[[(1, 2)]])
    dme.export_database(conn, "db1", tmp_path, 1 << 20, None, 0, log=lambda *_: None)
    assert "INSERT INTO `t` (`id`, `n`) VALUES" in _decode(tmp_path / "db1.b64gz")
    column_query = [sql for sql, _ in conn.executed if "information_schema.columns" in sql][0]
    assert "VIRTUAL GENERATED" in column_query and "STORED GENERATED" in column_query


def test_a_table_over_the_size_cap_is_skipped_and_named(tmp_path):
    conn = _Conn(plan=[("huge", 5 << 20), ("small", 10)],
                 columns={"small": [("id", "int")]}, rows=[[(1,)]])
    report = dme.export_database(conn, "db1", tmp_path, 1 << 20, None, 0, log=lambda *_: None)
    assert [t for t, _ in report["skipped_size"]] == ["huge"]
    assert report["exported"] == ["small"]
    sql = _decode(tmp_path / "db1.b64gz")
    assert "`huge`" not in sql


def test_a_spent_budget_starts_no_new_table_and_leaves_no_half_dump(tmp_path):
    """The budget is checked BEFORE each table, so an expired one starts nothing.

    Whatever completed earlier in the same run is already on disk under the final name
    (the sink is renamed on close), which is what makes a partially-exported database
    still importable - and a run that wrote nothing must leave no file at all, because the
    upload step globs /tmp/db_sync/*.b64gz.
    """
    conn = _Conn(plan=[("a", 10), ("b", 10)], columns={"a": [("id", "int")]}, rows=[[(1,)]])
    report = dme.export_database(conn, "db1", tmp_path, 1 << 20, deadline=-1, table_timeout_s=0,
                                 log=lambda *_: None)
    assert report["exported"] == []
    assert [t for t, _ in report["skipped_budget"]] == ["a", "b"]
    assert list(tmp_path.iterdir()) == []


def test_a_database_with_no_tables_writes_no_file(tmp_path):
    """``ejaguiar1_deals`` has zero base tables; an empty .b64gz would be imported as noise."""
    report = dme.export_database(_Conn(plan=[]), "deals", tmp_path, 1 << 20, None, 0,
                                 log=lambda *_: None)
    assert report["exported"] == [] and report["sql_bytes"] == 0
    assert not list(tmp_path.iterdir())


def test_views_are_not_in_the_plan(tmp_path):
    """``stocks`` has 20 views; DROP/CREATE against them fails on the target."""
    conn = _Conn()
    dme.table_plan(_Cursor(conn), "stocks")
    sql = conn.executed[0][0]
    assert "table_type = 'BASE TABLE'" in sql, sql
    assert "information_schema.tables" in sql


def test_main_refuses_to_run_without_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("DB_CREDENTIALS_JSON", raising=False)
    assert dme.main(["--out-dir", str(tmp_path)]) == 2
    assert dme.main(["--out-dir", str(tmp_path), "--creds-json", "not json"]) == 2


def test_main_records_a_status_the_summary_step_reads(tmp_path, monkeypatch, capsys):
    """``Summary`` exits 1 unless exported == total, and reads this exact file."""
    monkeypatch.setattr(dme, "connect", lambda *a, **k: _Conn(plan=[]))
    status = tmp_path / "status.json"
    code = dme.main(["--out-dir", str(tmp_path), "--status-file", str(status),
                     "--databases", "a", "b", "--budget-s", "0",
                     "--creds-json", '{"a": ["u", "p"], "b": ["u", "p"]}'])
    assert code == 0, capsys.readouterr().out
    import json
    payload = json.loads(status.read_text())
    assert payload["exported"] == 2 and payload["total"] == 2


def test_a_missing_credential_pair_counts_as_an_error_not_a_silent_skip(tmp_path, monkeypatch):
    monkeypatch.setattr(dme, "connect", lambda *a, **k: _Conn(plan=[]))
    status = tmp_path / "status.json"
    code = dme.main(["--out-dir", str(tmp_path), "--status-file", str(status),
                     "--databases", "a", "b", "--budget-s", "0",
                     "--creds-json", '{"a": ["u", "p"]}'])
    import json
    payload = json.loads(status.read_text())
    assert payload["exported"] == 1
    assert any("no credentials" in e for e in payload["errors"])
    assert code == 0  # one database exported: the step is not a total failure


# --- BIG_DB_TABLES one-lane rule (ported from PR #2690) -------------------------
#
# PR #2690 established on the old PHP/web export path that a database with at
# least BIG_DB_TABLES (120) tables - `ejaguiar1_stocks` has 477 - is where the
# host's pool dies when more than one table is in flight, so it gets ONE lane
# regardless of the worker ceiling, while small databases (60/58/50/2 tables)
# keep their parallelism. PR #2709 replaced that path with this exporter and the
# rule did not come with it. These tests are #2690's two big-DB tests retargeted
# at `export_database`.


class _LaneConn(_Conn):
    """A fake connection that records how many tables are in flight at once."""

    def __init__(self, plan, columns, inflight, delay=0.02):
        super().__init__(plan=plan, columns=columns, rows=[])
        self.inflight = inflight
        self.delay = delay
        self.closed = False
        self.lock = threading.Lock()

    def close(self):
        self.closed = True

    def cursor(self, buffered=None, raw=None):
        conn = self

        class _LaneCursor(_Cursor):
            def execute(self, sql, params=None):
                conn.executed.append((sql, params))
                if "information_schema.tables" in sql:
                    self._rows = list(conn.plan)
                elif "information_schema.columns" in sql:
                    self._rows = list(conn.columns.get(params[1], []))
                elif sql.startswith("SHOW CREATE TABLE"):
                    table = sql.split("`")[1]
                    self._rows = [(table, CREATE_SQL)]
                elif sql.startswith("SELECT"):
                    table = sql.split("`")[3]
                    with conn.lock:
                        conn.inflight["now"] += 1
                        conn.inflight["max"] = max(conn.inflight["max"],
                                                   conn.inflight["now"])
                    # Hold the lane open long enough for a second lane to overlap;
                    # threading.Event, not time.sleep, so patched sleeps cannot erase it.
                    threading.Event().wait(conn.delay)
                    self._rows = [[1]]
                    with conn.lock:
                        conn.inflight["now"] -= 1
                else:  # pragma: no cover
                    raise AssertionError("unexpected SQL: %r" % (sql,))
                return self

        return _LaneCursor(conn, buffered, raw)


def _lane_harness(plan_count, columns=None):
    plan = [("t%03d" % i, 10) for i in range(plan_count)]
    if columns is None:
        columns = {t: [("id", "int")] for t, _ in plan}
    inflight = {"now": 0, "max": 0}
    conn = _LaneConn(plan, columns, inflight)
    return conn, inflight


def test_database_workers_pins_a_big_database_to_one_lane():
    """#2690: `db_workers = 1 if len(tables) >= BIG_DB_TABLES else MAX_WORKERS`."""
    assert dme.BIG_DB_TABLES == 120
    assert dme.database_workers(120, 4) == 1
    assert dme.database_workers(130, 4) == 1
    assert dme.database_workers(477, 2) == 1
    # The threshold is a table COUNT, not a database name: small databases keep
    # their parallelism so the export keeps its speed.
    assert dme.database_workers(119, 4) == 4
    assert dme.database_workers(50, 2) == 2
    assert dme.database_workers(0, 2) == 2


def test_a_large_database_is_exported_one_table_at_a_time(tmp_path, capsys):
    """Run 51656031176 (2026-12-24): two lanes on `ejaguiar1_stocks` killed the vhost.

    A database at or above BIG_DB_TABLES therefore exports on ONE lane regardless of
    the worker ceiling, and the run says so instead of doing it silently.
    """
    conn, inflight = _lane_harness(130)
    report = dme.export_database(
        conn, "ejaguiar1_stocks", tmp_path, 1 << 20, None, 0,
        log=lambda *_: None, workers=4)
    out = capsys.readouterr().out
    assert report["tables"] == 130
    assert report["workers"] == 1
    assert len(report["exported"]) == 130, report["errors"]
    assert not report["errors"], report["errors"]
    assert inflight["max"] == 1, (
        f"a 130-table database ran {inflight['max']} lanes")
    assert "130 tables >= 120; one lane for this database" in out, out
    assert (tmp_path / "ejaguiar1_stocks.b64gz").exists()


def test_a_production_sized_database_keeps_the_parallel_lane_rule(tmp_path, capsys):
    """The threshold is a table COUNT, not a database name.

    `ejaguiar1_sportsbet` has 50 tables and exports cleanly with 2 lanes;
    `ejaguiar1_stocks` has 477 and kills the pool. Pinning the limit to the count
    keeps a renamed or newly-large database safe without a list of names.
    """
    conn, inflight = _lane_harness(50)

    def connect_fn():
        c, _ = _lane_harness(50)
        c.lock = conn.lock
        c.inflight = inflight
        return c

    report = dme.export_database(
        conn, "ejaguiar1_sportsbet", tmp_path, 1 << 20, None, 0,
        log=lambda *_: None, workers=2, connect_fn=connect_fn)
    out = capsys.readouterr().out
    assert report["tables"] == 50
    assert report["workers"] == 2
    assert len(report["exported"]) == 50, report["errors"]
    assert inflight["max"] > 1, inflight
    assert "one lane for this database" not in out, out


def test_parallel_lanes_open_their_own_connection_and_close_it(tmp_path):
    """mysql-connector's pure-Python protocol is not thread-safe: each lane gets a conn."""
    conn, inflight = _lane_harness(6)
    opened = []

    def connect_fn():
        c, _ = _lane_harness(6)
        c.lock = conn.lock
        c.inflight = inflight
        opened.append(c)
        return c

    report = dme.export_database(
        conn, "small", tmp_path, 1 << 20, None, 0,
        log=lambda *_: None, workers=2, connect_fn=connect_fn)
    assert len(report["exported"]) == 6, report["errors"]
    assert report["workers"] == 2
    assert opened, "no lane connections were opened for a parallel export"
    assert all(c.closed for c in opened), "a lane connection was left open"
    assert inflight["max"] > 1, inflight


def test_a_small_database_without_connect_fn_stays_on_the_given_connection(tmp_path):
    """export_database's default contract (one conn argument) is unchanged."""
    conn, inflight = _lane_harness(6)
    report = dme.export_database(
        conn, "small", tmp_path, 1 << 20, None, 0,
        log=lambda *_: None, workers=2)
    assert report["workers"] == 1
    assert len(report["exported"]) == 6, report["errors"]
    assert inflight["max"] == 1, inflight


def test_a_big_database_with_workers_above_one_still_opens_no_extra_connections(tmp_path):
    conn, inflight = _lane_harness(130)
    opened = []

    def connect_fn():
        c, _ = _lane_harness(130)
        opened.append(c)
        return c

    report = dme.export_database(
        conn, "ejaguiar1_stocks", tmp_path, 1 << 20, None, 0,
        log=lambda *_: None, workers=4, connect_fn=connect_fn)
    assert report["workers"] == 1
    assert not opened, "a big database must run on one lane, not open extra connections"
    assert len(report["exported"]) == 130, report["errors"]
    assert inflight["max"] == 1


def test_table_timeout_alarm_only_arms_on_the_main_thread(monkeypatch):
    """SIGALRM/setitimer is main-thread only; worker lanes must not touch it."""
    import signal

    calls = []
    monkeypatch.setattr(signal, "setitimer", lambda *a: calls.append(a), raising=False)
    monkeypatch.setattr(signal, "ITIMER_REAL", 0, raising=False)

    def worker():
        with dme._alarm(5):
            pass

    t = threading.Thread(target=worker)
    t.start()
    t.join()
    assert calls == [], f"a worker lane armed SIGALRM: {calls}"

    with dme._alarm(5):
        pass
    assert calls and calls[0] == (0, 5), calls
    assert calls[-1] == (0, 0), calls


def test_connect_only_passes_read_timeout_when_asked(monkeypatch):
    """SIGALRM is main-thread only, so lanes bound the socket via read_timeout."""
    import types

    calls = []
    mod = types.ModuleType("mysql")
    connector = types.ModuleType("mysql.connector")
    connector.connect = lambda **kw: calls.append(kw) or object()
    mod.connector = connector
    monkeypatch.setitem(sys.modules, "mysql", mod)
    monkeypatch.setitem(sys.modules, "mysql.connector", connector)

    dme.connect("h", "u", "p", "d")
    dme.connect("h", "u", "p", "d", read_timeout=900)
    assert "read_timeout" not in calls[0]
    assert calls[1]["read_timeout"] == 900


# --- dropped MySQL connection: reconnect and retry once --------------------------
#
# Run 51744465525 (2026-12-25 07:05Z): ejaguiar1_stocks exported some tables, then
# the 50webs session was dropped; 306 following tables in that database each failed
# with ``OperationalError: MySQL Connection not available`` even though the runner
# could still open a fresh connection to mysql.50webs.com (it did for the next
# database in the same run).


class OperationalError(Exception):
    """Name matches mysql.connector.errors.OperationalError."""


class _DropConn(_Conn):
    """Behaves like _Conn until ``fail_on`` SHOW CREATE/SELECT queries have run;
    every query after that raises OperationalError, like a server closing an idle
    session mid-export. ``fail_after`` counts table-export queries, not the plan."""
    table_queries = ("SHOW CREATE TABLE", "SELECT")

    def __init__(self, *a, fail_after=0, fail_all=False, **kw):
        super().__init__(*a, **kw)
        self.remaining = fail_after
        self.fail_all = fail_all
        self.closed = False
        self.reopened = False

    def cursor(self, buffered=None, raw=None):
        conn = self

        class _C(_Cursor):
            def execute(self, sql, params=None):
                is_plan = "information_schema" in sql
                if not is_plan and sql.startswith(conn.table_queries):
                    if conn.fail_all or conn.remaining <= 0:
                        raise OperationalError("MySQL Connection not available")
                    conn.remaining -= 1
                return super().execute(sql, params)

        return _C(self, buffered, raw)

    def close(self):
        self.closed = True


def test_a_dropped_connection_is_reopened_and_the_table_retried(tmp_path):
    """After a socket error the lane opens a fresh connection and finishes the table."""
    plan = [("t1", 10), ("t2", 10), ("t3", 10)]
    cols = {t: [("id", "int")] for t, _ in plan}
    # t1 exports completely (SHOW CREATE + SELECT = 2 queries); then the session
    # is dropped, so t2's SHOW CREATE fails and the lane must reconnect.
    main_conn = _DropConn(plan=plan, columns=cols, rows=[[(1,)]], fail_after=2)
    fresh = _Conn(plan=plan, columns=cols, rows=[[(2,)], [(3,)]])
    opened = []

    def connect_fn():
        opened.append(fresh)
        return fresh

    report = dme.export_database(
        main_conn, "db1", tmp_path, 1 << 20, None, 0,
        log=lambda *_: None, workers=1, connect_fn=connect_fn)

    assert report["errors"] == [], report["errors"]
    assert report["exported"] == ["t1", "t2", "t3"]
    assert report["reconnects"] == 1
    assert opened, "a fresh connection must be opened after the drop"
    assert main_conn.closed, "the dead connection must be closed before reconnecting"
    sql = _decode(tmp_path / "db1.b64gz")
    assert "INSERT INTO `t1`" in sql and "INSERT INTO `t2`" in sql and "INSERT INTO `t3`" in sql


def test_a_dead_connection_that_stays_dead_is_reported_once(tmp_path):
    """One retry per table, then the error is reported - never an infinite loop."""
    plan = [("t1", 10)]
    cols = {"t1": [("id", "int")]}
    main_conn = _DropConn(plan=plan, columns=cols, rows=[], fail_after=0)
    fresh = _DropConn(plan=plan, columns=cols, rows=[], fail_all=True)
    calls = []

    def connect_fn():
        calls.append(1)
        return fresh

    report = dme.export_database(
        main_conn, "db1", tmp_path, 1 << 20, None, 0,
        log=lambda *_: None, workers=1, connect_fn=connect_fn)

    assert report["exported"] == []
    assert len(calls) == 1, "exactly one retry per table"
    assert report["reconnects"] == 1
    assert any("OperationalError: MySQL Connection not available" in e
               for e in report["errors"]), report["errors"]
    assert not list(tmp_path.iterdir())


def test_a_non_connection_error_is_not_retried(tmp_path):
    """Only a dropped connection is retried; an ordinary error stays a plain error."""
    class _BoomCursor(_Cursor):
        def execute(self, sql, params=None):
            if sql.startswith("SHOW CREATE TABLE"):
                raise ValueError("bad SQL")
            return super().execute(sql, params)

    class _BoomConn(_Conn):
        def cursor(self, buffered=None, raw=None):
            return _BoomCursor(self, buffered, raw)

    plan = [("t1", 10)]
    conn = _BoomConn(plan=plan, columns={"t1": [("id", "int")]})
    calls = []
    report = dme.export_database(
        conn, "db1", tmp_path, 1 << 20, None, 0,
        log=lambda *_: None, workers=1,
        connect_fn=lambda: calls.append(1) or _Conn())

    assert report["reconnects"] == 0
    assert calls == []
    assert any("ValueError: bad SQL" in e for e in report["errors"]), report["errors"]


def test_an_auth_error_is_not_retried(tmp_path):
    """1045 (access denied) will fail the same way per table; do not mask it as a drop."""
    class _AuthError(Exception):
        errno = 1045

    class _AuthCursor(_Cursor):
        def execute(self, sql, params=None):
            if sql.startswith("SHOW CREATE TABLE"):
                raise _AuthError("Access denied for user")
            return super().execute(sql, params)

    class _AuthConn(_Conn):
        def cursor(self, buffered=None, raw=None):
            return _AuthCursor(self, buffered, raw)

    plan = [("t1", 10)]
    conn = _AuthConn(plan=plan, columns={"t1": [("id", "int")]})
    calls = []
    report = dme.export_database(
        conn, "db1", tmp_path, 1 << 20, None, 0,
        log=lambda *_: None, workers=1,
        connect_fn=lambda: calls.append(1) or _Conn())

    assert report["reconnects"] == 0
    assert calls == []
    assert any("_AuthError: Access denied" in e for e in report["errors"]), report["errors"]


def test_a_big_database_reconnects_on_its_single_lane(tmp_path):
    """ejaguiar1_stocks is >= BIG_DB_TABLES so lanes == 1; the reconnect path must
    work there too (run 51744465525 failed 306 tables in that exact configuration)."""
    plan = [("t%03d" % i, 10) for i in range(dme.BIG_DB_TABLES + 10)]
    cols = {t: [("id", "int")] for t, _ in plan}
    main_conn = _DropConn(plan=plan, columns=cols,
                           rows=[[(1,)] for _ in plan], fail_after=2)
    fresh = _DropConn(plan=plan, columns=cols,
                       rows=[[(1,)] for _ in range(len(plan) - 1)],
                       fail_after=10_000)
    opened = []

    def connect_fn():
        opened.append(fresh)
        return fresh

    report = dme.export_database(
        main_conn, "ejaguiar1_stocks", tmp_path, 1 << 20, None, 0,
        log=lambda *_: None, workers=4, connect_fn=connect_fn)

    assert report["workers"] == 1
    assert report["errors"] == [], report["errors"]
    assert len(report["exported"]) == len(plan)
    assert report["reconnects"] == 1
    assert opened == [fresh]
    assert fresh.closed, "the reopened connection must be closed at the end"
