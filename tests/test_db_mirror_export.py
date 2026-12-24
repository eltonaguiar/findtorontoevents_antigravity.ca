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
import json
import re
import sys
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


def test_every_table_logs_its_dump_wall_time(tmp_path):
    """The next size/time threshold has to be measured from a run, not argued."""
    lines = []
    conn = _Conn(plan=[("t", 10)], columns={"t": [("id", "int")]},
                 rows=[[(i,) for i in range(3)]])
    dme.export_database(conn, "db1", tmp_path, 1 << 20, None, 0, log=lines.append)
    assert any(re.fullmatch(r"   db1\.t: 3 row\(s\) in \d+\.\ds", line) for line in lines), lines


def test_a_declined_table_is_counted_in_the_status_the_summary_reads(tmp_path, monkeypatch, capsys):
    """The run's own headline must not read as a clean 1/1 when a table was skipped."""
    monkeypatch.setattr(dme, "connect", lambda *a, **k: _Conn(
        plan=[("huge", 5 << 20), ("small", 10)],
        columns={"small": [("id", "int")]}, rows=[[(1,)]]))
    status = tmp_path / "status.json"
    code = dme.main(["--out-dir", str(tmp_path), "--status-file", str(status),
                     "--databases", "db1", "--budget-s", "0",
                     "--max-table-bytes", str(1 << 20),
                     "--creds-json", '{"db1": ["u", "p"]}'])
    out = capsys.readouterr().out
    payload = json.loads(status.read_text())
    assert payload["declined"] == 1, payload
    assert payload["declined_tables"] == ["db1.huge"], payload
    assert payload["exported"] == 1 and payload["total"] == 1, payload
    assert "1 table(s) declined by size" in out, out
    assert code == 0, out
