"""Offline tests for tools/godaddy_db_dump.py and tools/db_dump_restore_check.py.

Network-free and docker-free: the dumper is driven against a fake DB-API cursor, and the
restore checker's table selection and reconcile verdicts are exercised on manifests built in
tmp_path. What is pinned here is the behaviour the backup job relies on — which tables get
dumped, what the manifest claims about them, and when a reconcile is judged to have failed.
"""
import gzip
import json
import sys
import types
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import db_dump_restore_check as drc  # noqa: E402
import godaddy_db_dump as gdd  # noqa: E402


# --------------------------------------------------------------------------- fake DB-API cursor


class FakeCursor:
    """Just enough of mysql.connector's cursor for _write_table and dump_db."""

    def __init__(self, tables, description, rows_by_table):
        self.tables = tables
        self.description = description
        self.rows_by_table = rows_by_table
        self._pending = []
        self.executed = []

    def execute(self, sql):
        self.executed.append(sql)
        if sql.startswith("SHOW CREATE TABLE"):
            table = sql.split("`")[1]
            self._pending = [(table, f"CREATE TABLE `{table}` (id int)")]
        elif sql.startswith("SELECT * FROM"):
            table = sql.split("`")[1]
            self._pending = list(self.rows_by_table[table])
        elif sql == "SHOW FULL TABLES":
            self._pending = [(t, "BASE TABLE") for t in self.tables]

    def fetchone(self):
        return self._pending.pop(0)

    def fetchall(self):
        rows, self._pending = self._pending, []
        return rows

    def fetchmany(self, n):
        rows, self._pending = self._pending[:n], self._pending[n:]
        return rows

    def close(self):
        pass


class FakeConn:
    def __init__(self, cur):
        self.cur = cur

    def cursor(self):
        return self.cur

    def close(self):
        pass


def _patch_dump_db(monkeypatch, tables, rows_by_table, cols=("id", "symbol")):
    cur = FakeCursor(tables, [(c, None, None, None, None, None, None) for c in cols], rows_by_table)
    monkeypatch.setattr(gdd, "mc", types.SimpleNamespace(connect=lambda **kw: FakeConn(cur)))
    return cur


def _read_dump(path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return fh.read()


# --------------------------------------------------------------------------- sql_value


def test_sql_value_escapes_quotes_backslashes_and_newlines():
    assert gdd.sql_value(None) == "NULL"
    assert gdd.sql_value(7) == "7"
    assert gdd.sql_value(True) == "1"
    assert gdd.sql_value(b"\x00\xff") == "0x00ff"
    assert gdd.sql_value("") == "''"
    # A raw newline or quote in a JSON column would otherwise terminate the literal early.
    assert gdd.sql_value("it's\na\\b\r") == "'it\\'s\\na\\\\b\\r'"


def test_parse_creds_file_returns_empty_map_for_missing_file(tmp_path):
    # A missing --creds-file must not crash the run: the job passes /nonexistent on purpose
    # because its credentials come from --user/--password-env.
    assert gdd.parse_creds_file(str(tmp_path / "absent.txt")) == ({}, None)
    assert gdd.parse_creds_file(None) == ({}, None)


def test_parse_creds_file_extracts_blocks_and_default(tmp_path):
    f = tmp_path / "dbpasses.txt"
    f.write_text(
        "GODADDY DATABASE for ejaguiar1_stocks\nuser: gduser\npw: gdpass\n\n"
        "GODADDY DATABASE for ejaguiar1_deals\nuser: dealuser\npw: dealpass\n"
    )
    mapping, default = gdd.parse_creds_file(str(f))
    assert mapping["ejaguiar1_stocks"] == ("gduser", "gdpass")
    assert mapping["ejaguiar1_deals"] == ("dealuser", "dealpass")
    assert default == ("gduser", "gdpass")      # first complete block


def test_resolve_prefers_fixed_creds_over_env_and_file(monkeypatch):
    monkeypatch.setenv("GODADDY_DB_USER", "envuser")
    monkeypatch.setenv("GODADDY_DB_PASSWORD", "envpass")
    file_map = {"db": ("fileuser", "filepass")}
    # --user/--password-env wins: one account for every --databases entry.
    assert gdd.resolve("db", file_map, {}, ("fileuser", "filepass"), ("cli", "clipw")) == ("cli", "clipw")
    assert gdd.resolve("db", file_map, {}, None, None) == ("envuser", "envpass")


def test_resolve_falls_back_to_passwords_json(monkeypatch):
    monkeypatch.delenv("GODADDY_DB_USER", raising=False)
    monkeypatch.delenv("GODADDY_DB_PASSWORD", raising=False)
    assert gdd.resolve("db", {}, {"db": "pw"}) == ("db", "pw")
    assert gdd.resolve("db", {}, {"db": ["u", "p"]}) == ("u", "p")
    assert gdd.resolve("other", {}, {"db": "pw"}) == (None, None)


# --------------------------------------------------------------------------- per-table layout


def test_per_table_writes_one_file_per_dumped_table_with_manifest(tmp_path, monkeypatch):
    rows = {"a": [(1, "x"), (2, "y")], "b": [(3, "z")]}
    _patch_dump_db(monkeypatch, ["a", "b"], rows)

    results = gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=True)

    assert sorted(results) == ["a", "b"]
    assert results["a"]["rows"] == 2 and results["a"]["columns"] == 2
    assert results["a"]["file"] == "db__a.sql.gz"
    assert (tmp_path / "db__a.sql.gz").exists() and (tmp_path / "db__b.sql.gz").exists()
    body = _read_dump(tmp_path / "db__a.sql.gz")
    assert "DROP TABLE IF EXISTS `a`;" in body
    assert "INSERT INTO `a` (`id`,`symbol`) VALUES\n(1,'x'),\n(2,'y');" in body
    # Each table's file carries a matching row count, so the manifest can be reconciled.
    assert "-- end table `a` rows=2" in body
    assert len(results["a"]["sha256"]) == 64


def test_exclude_tables_removes_the_big_table_only(tmp_path, monkeypatch):
    rows = {"big": [(1, "x")], "small": [(2, "y")]}
    _patch_dump_db(monkeypatch, ["big", "small"], rows)

    results = gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=True,
                          exclude=["big"])

    assert list(results) == ["small"]
    assert not (tmp_path / "db__big.sql.gz").exists()


def test_tables_selector_dumps_only_the_named_table(tmp_path, monkeypatch):
    rows = {"big": [(1, "x")], "small": [(2, "y")]}
    _patch_dump_db(monkeypatch, ["big", "small"], rows)

    results = gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=True,
                          tables=["big"])

    assert list(results) == ["big"]
    assert not (tmp_path / "db__small.sql.gz").exists()


def test_tables_selector_ignores_a_name_that_does_not_exist(tmp_path, monkeypatch, capsys):
    _patch_dump_db(monkeypatch, ["present"], {"present": [(1, "x")]})

    results = gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=True,
                          tables=["absent"])

    assert results == {}
    assert "Table(s) not found in db" in capsys.readouterr().out


# --------------------------------------------------------------------------- out-of-space guard


def test_free_mb_reads_available_bytes_not_total(tmp_path, monkeypatch):
    # The floor must be about space the dump can actually use, so the arithmetic reads
    # f_bavail (unprivileged free), not f_blocks/f_bfree.
    fake = types.SimpleNamespace(f_bavail=300, f_frsize=1024 * 1024, f_blocks=99999, f_bfree=99999)
    monkeypatch.setattr(gdd.os, "statvfs", lambda path: fake, raising=False)
    assert gdd.free_mb(str(tmp_path)) == 300
    monkeypatch.delattr(gdd.os, "statvfs", raising=False)     # Windows: unmeasurable, not zero
    assert gdd.free_mb(str(tmp_path)) is None


def test_low_disk_aborts_the_table_and_leaves_no_partial_file(tmp_path, monkeypatch):
    """ENOSPC must fail the run, not leave a truncated .sql.gz that looks like a backup.

    On 2026-12-24 a full disk killed a 34.6M-row dump at 124 MB, left a zero-byte manifest and
    exited through a traceback. What the job needs is: raise, name the table, delete the file.
    """
    rows = {"big": [(i, "x") for i in range(1, 2001)]}
    _patch_dump_db(monkeypatch, ["big"], rows)
    monkeypatch.setattr(gdd, "free_mb", lambda path: 100)    # below DEFAULT_MIN_FREE_MB

    try:
        gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=True, min_free_mb=512)
    except RuntimeError as e:
        assert "out of space" in str(e) and "`big`" in str(e) and "after 500 rows" in str(e)
    else:
        raise AssertionError("a dump below the disk floor must raise")
    assert not (tmp_path / "db__big.sql.gz").exists(), "a partial dump must not survive"


def test_plenty_of_free_space_writes_the_whole_table(tmp_path, monkeypatch):
    rows = {"big": [(i, "x") for i in range(1, 1201)]}
    _patch_dump_db(monkeypatch, ["big"], rows)
    monkeypatch.setattr(gdd, "free_mb", lambda path: 10_000)

    results = gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=True)

    assert results["big"]["rows"] == 1200
    assert (tmp_path / "db__big.sql.gz").exists()
    assert "-- end table `big` rows=1200" in _read_dump(tmp_path / "db__big.sql.gz")


def test_single_file_layout_shares_one_file_and_hashes_it_once(tmp_path, monkeypatch):
    rows = {"a": [(1, "x")], "b": [(2, "y")]}
    _patch_dump_db(monkeypatch, ["a", "b"], rows)

    results = gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=False)

    assert {r["file"] for r in results.values()} == {"db.sql.gz"}
    assert results["a"]["sha256"] == results["b"]["sha256"]
    body = _read_dump(tmp_path / "db.sql.gz")
    assert "-- dump of `db` from host" in body
    assert body.count("DROP TABLE IF EXISTS") == 2


# --------------------------------------------------------------------------- restore checker


def _manifest(tmp_path, name, tables, per_table=True):
    d = tmp_path / name
    d.mkdir()
    payload = {"databases": {"db": {"tables": tables}}}
    (d / "_manifest.json").write_text(json.dumps(payload))
    for entry in tables.values():
        f = d / entry["file"]
        f.parent.mkdir(parents=True, exist_ok=True)     # shard entries live in a subdirectory
        f.write_bytes(b"x")
    return d


class ShardCursor(FakeCursor):
    """FakeCursor plus the keyset-pagination queries _dump_table_in_shards issues."""

    def __init__(self, table, rows, key="id"):
        super().__init__([table], [(c, None, None, None, None, None, None) for c in ("id", "symbol")],
                         {table: rows})
        self.table, self.rows, self.key = table, rows, key

    def execute(self, sql):
        self.executed.append(sql)
        if sql.startswith("SHOW KEYS FROM"):
            self._pending = [("t", 0, "PRIMARY", 1, self.key)]
        elif sql.startswith("SELECT MIN("):
            ids = [r[0] for r in self.rows]
            self._pending = [(min(ids), max(ids), len(self.rows))]
        elif sql.startswith("SELECT * FROM"):
            after = int(sql.split("` > ")[1].split()[0])
            limit = int(sql.split("LIMIT ")[1])
            self._pending = [r for r in self.rows if r[0] > after][:limit]
        elif sql.startswith("SHOW CREATE TABLE"):
            self._pending = [(self.table, f"CREATE TABLE `{self.table}` (id int)")]
        elif sql == "SHOW FULL TABLES":
            self._pending = [(self.table, "BASE TABLE")]


def test_shard_tables_writes_bounded_part_files_with_one_ddl(tmp_path, monkeypatch):
    # 34.6M rows at 12.9x gzip is ~1.7 GiB in one file — more than the runner ever has free.
    rows = [(i, "x") for i in range(1, 8)]
    cur = ShardCursor("big", rows)
    monkeypatch.setattr(gdd, "mc", types.SimpleNamespace(connect=lambda **kw: FakeConn(cur)))

    results = gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=True,
                          shard_tables=["big"], shard_rows=3)

    assert sorted(results) == ["big.part001.sql.gz", "big.part002.sql.gz", "big.part003.sql.gz"]
    assert [results[k]["rows"] for k in sorted(results)] == [3, 3, 1]
    assert sum(r["rows"] for r in results.values()) == len(rows)
    assert all(r["table"] == "big" for r in results.values())
    assert results["big.part001.sql.gz"]["file"] == "db__big/big.part001.sql.gz"
    shard_dir = tmp_path / "db__big"
    assert sorted(p.name for p in shard_dir.iterdir()) == sorted(results)
    # DDL exactly once, in the first shard — a later shard must not drop what an earlier created.
    assert _read_dump(shard_dir / "big.part001.sql.gz").count("DROP TABLE IF EXISTS") == 1
    assert "DROP TABLE IF EXISTS" not in _read_dump(shard_dir / "big.part002.sql.gz")
    assert "(1,'x'),\n(2,'x'),\n(3,'x')" in _read_dump(shard_dir / "big.part001.sql.gz")
    assert "(7,'x')" in _read_dump(shard_dir / "big.part003.sql.gz")
    assert len(results["big.part002.sql.gz"]["sha256"]) == 64


def test_configure_session_raises_net_timeouts(tmp_path, monkeypatch):
    cur = FakeCursor(["big"], [(c, None, None, None, None, None, None) for c in ("id", "symbol")],
                      {"big": [(1, "x")]})
    monkeypatch.setattr(gdd, "mc", types.SimpleNamespace(connect=lambda **kw: FakeConn(cur)))

    gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=True,
                 tables=["big"])

    sets = [s for s in cur.executed if s.startswith("SET SESSION")]
    assert "SET SESSION net_read_timeout = 600" in sets
    assert "SET SESSION net_write_timeout = 600" in sets


def test_is_connection_lost_matches_the_50webs_disconnect_errors():
    e1158 = Exception("1158 (08S01): Got an error reading communication packets")
    e2013 = Exception("2013: Lost connection to MySQL server during query")
    e2006 = Exception("2006 (HY000): MySQL server has gone away")
    assert gdd.is_connection_lost(e1158)
    assert gdd.is_connection_lost(e2013)
    assert gdd.is_connection_lost(e2006)
    assert not gdd.is_connection_lost(Exception("Access denied for user"))


def test_reconnect_and_resume_after_a_server_side_disconnect(tmp_path, monkeypatch):
    # First connection dies after shard 1; the retry must resume at shard 2 (not redo shard 1)
    # and the finished dump must be the complete 7 rows.
    rows = [(i, "x") for i in range(1, 8)]

    class DyingCursor(ShardCursor):
        def __init__(self, table, rows):
            super().__init__(table, rows)
            self.calls = 0

        def fetchmany(self, n):
            self.calls += 1
            if self.calls > 2:       # shard 1 read 2 batches, then the server drops us
                raise Exception("1158 (08S01): Got an error reading communication packets")
            return super().fetchmany(n)

    conns = []

    def connect(**kw):
        cur = DyingCursor("big", rows) if not conns else ShardCursor("big", rows)
        conns.append(cur)
        return FakeConn(cur)

    monkeypatch.setattr(gdd, "mc", types.SimpleNamespace(connect=connect))
    monkeypatch.setattr(gdd.time, "sleep", lambda s: None)

    results = gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=True,
                           shard_tables=["big"], shard_rows=3)

    assert len(conns) == 2
    assert sorted(results) == ["big.part001.sql.gz", "big.part002.sql.gz", "big.part003.sql.gz"]
    assert sum(r["rows"] for r in results.values()) == 7
    # shard 2 was not re-written from the dead connection, and total rows are exact
    assert _read_dump(tmp_path / "db__big" / "big.part002.sql.gz").count("INSERT INTO") == 1


def test_shards_refuse_a_table_without_a_primary_key(tmp_path, monkeypatch):
    class NoPk(ShardCursor):
        def execute(self, sql):
            if sql.startswith("SHOW KEYS FROM"):
                self._pending = []
                return
            super().execute(sql)

    cur = NoPk("big", [(1, "x")])
    monkeypatch.setattr(gdd, "mc", types.SimpleNamespace(connect=lambda **kw: FakeConn(cur)))
    try:
        gdd.dump_db("db", "host", 3306, "u", "p", str(tmp_path), per_table=True,
                    shard_tables=["big"], shard_rows=3)
    except RuntimeError as e:
        assert "no primary key" in str(e)
    else:
        raise AssertionError("sharding without a primary key must be refused")


def test_shards_of_one_table_are_one_logical_table_for_the_verifier(tmp_path):
    man = _manifest(tmp_path, "a", {
        "big.part001.sql.gz": {"table": "big", "rows": 10, "file": "db__big/p1.gz", "bytes": 10},
        "big.part002.sql.gz": {"table": "big", "rows": 5, "file": "db__big/p2.gz", "bytes": 10},
    })
    assert len(drc.load_manifests([str(man)])) == 1          # shards must not look like a duplicate
    try:
        drc.pick_restore_target(drc.load_manifests([str(man)]), "big")
    except SystemExit as e:
        assert "split into shards" in str(e)
    else:
        raise AssertionError("restoring one shard does not prove the table")


def test_reconcile_sums_shards_before_comparing_with_the_source(monkeypatch, capsys):
    ok, out = _reconcile(monkeypatch, {
        "big.part001.sql.gz": {"table": "big", "rows": 10},
        "big.part002.sql.gz": {"table": "big", "rows": 5},
    }, {"big": 15}, capsys)
    assert ok is True
    assert "all 15" in out
    # A whole shard missing from the manifest shows up as a short dump, which is the point:
    # 14.6M dumped of 34.6M live is 20M rows short, far past the 2% + 1000 growth allowance.
    ok, out = _reconcile(monkeypatch, {
        "big.part001.sql.gz": {"table": "big", "rows": 20_000_000},
    }, {"big": 34_619_507}, capsys)
    assert ok is False and "dump is short" in out


def test_load_manifests_refuses_a_table_described_twice_across_dirs(tmp_path):
    a = _manifest(tmp_path, "a", {"t": {"rows": 1, "file": "db__t.sql.gz", "bytes": 1}})
    b = _manifest(tmp_path, "b", {"t": {"rows": 1, "file": "db__t.sql.gz", "bytes": 1}})
    try:
        drc.load_manifests([str(a), str(b)])
    except SystemExit as e:
        assert "Duplicate dump" in str(e)
    else:
        raise AssertionError("two manifests describing db.t must be refused")


def test_load_manifests_refuses_two_dumps_of_the_same_sharded_table(tmp_path):
    a = _manifest(tmp_path, "a", {"big.p1.gz": {"table": "big", "rows": 1, "file": "p1.gz",
                                                "bytes": 1}})
    b = _manifest(tmp_path, "b", {"big.p1.gz": {"table": "big", "rows": 1, "file": "p1.gz",
                                                "bytes": 1}})
    try:
        drc.load_manifests([str(a), str(b)])
    except SystemExit as e:
        assert "Duplicate dump" in str(e)
    else:
        raise AssertionError("two outdirs claiming the same logical table must be refused")


def test_load_manifests_requires_a_manifest_in_every_dir(tmp_path):
    good = _manifest(tmp_path, "a", {"t": {"rows": 1, "file": "f.gz", "bytes": 1}})
    empty = tmp_path / "b"
    empty.mkdir()
    try:
        drc.load_manifests([str(good), str(empty)])
    except SystemExit as e:
        assert "is missing" in str(e)
    else:
        raise AssertionError("a directory without a manifest must be refused")


def test_pick_restore_target_prefers_the_largest_loadable_table(tmp_path):
    man = _manifest(tmp_path, "a", {
        "empty": {"rows": 0, "file": "e.gz", "bytes": 10},
        "mid": {"rows": 50, "file": "m.gz", "bytes": 10},
        "large": {"rows": 500, "file": "l.gz", "bytes": 10},
        "huge": {"rows": 10 ** 9, "file": "h.gz", "bytes": drc.LOAD_LIMIT + 1},
    })
    manifests = drc.load_manifests([str(man)])

    assert drc.pick_restore_target(manifests, None)[2] == "large"
    assert drc.pick_restore_target(manifests, "mid")[2] == "mid"


def test_pick_restore_target_fails_loudly_when_nothing_is_loadable(tmp_path):
    man = _manifest(tmp_path, "a", {
        "huge": {"rows": 10 ** 9, "file": "h.gz", "bytes": drc.LOAD_LIMIT + 1},
        "empty": {"rows": 0, "file": "e.gz", "bytes": 10},
    })
    try:
        drc.pick_restore_target(drc.load_manifests([str(man)]), None)
    except SystemExit as e:
        assert "Nothing to restore" in str(e)
    else:
        raise AssertionError("must refuse when every table is too large or empty")


def test_pick_restore_target_reports_an_unknown_requested_table(tmp_path):
    man = _manifest(tmp_path, "a", {"t": {"rows": 5, "file": "t.gz", "bytes": 10}})
    try:
        drc.pick_restore_target(drc.load_manifests([str(man)]), "nope")
    except SystemExit as e:
        assert "`nope`" in str(e) or "nope" in str(e)
    else:
        raise AssertionError("a table absent from the manifest must be refused")


def test_pick_shard_restore_target_returns_first_shard_of_a_split_table(tmp_path):
    # A dump of nothing but one split table (the at_local_picks / bt_backtest_trades shape)
    # has no single-file target, so the smoke restore has to take a shard by name.
    man = _manifest(tmp_path, "a", {
        "big.part001.sql.gz": {"table": "big", "rows": 10, "file": "db__big/p1.gz", "bytes": 10},
        "big.part002.sql.gz": {"table": "big", "rows": 5, "file": "db__big/p2.gz", "bytes": 10},
    })
    manifests = drc.load_manifests([str(man)])
    try:
        drc.pick_restore_target(manifests, None)
    except SystemExit:
        pass
    else:
        raise AssertionError("a sharded-only dump must have no default single-file target")
    outdir, db, table, entry = drc.pick_shard_restore_target(manifests, "big")
    assert (db, table) == ("db", "big")
    assert entry["rows"] == 10
    assert drc.pick_shard_restore_target(manifests, "other") is None


def test_main_falls_back_to_shard_table_when_no_single_file_table(tmp_path, monkeypatch, capsys):
    man = _manifest(tmp_path, "a", {
        "big.part001.sql.gz": {"table": "big", "rows": 10, "file": "db__big/p1.gz", "bytes": 10},
    })
    seen = {}

    def fake_start(image):
        return "c", "pw"

    def fake_restore(outdir, db, table, entry, container, pw, timeout, shard=False):
        seen.update(table=table, shard=shard, rows=entry["rows"])
        return True, "ok"

    monkeypatch.setattr(drc, "start_scratch", fake_start)
    monkeypatch.setattr(drc, "restore_one", fake_restore)
    monkeypatch.setattr(drc, "sh", lambda args: None)
    monkeypatch.setattr(sys, "argv", ["db_dump_restore_check.py", "--outdir", str(man),
                                        "--shard-table", "big", "--image", "mysql:8.0"])
    assert drc.main() == 0
    assert seen == {"table": "big", "shard": True, "rows": 10}
    assert "smoke-restoring the first shard of big" in capsys.readouterr().out


class _Args:
    def __init__(self, **kw):
        self.host = "h"
        self.port = 3306
        self.user = "u"
        self.password_env = "PW"
        self.__dict__.update(kw)


def _reconcile(monkeypatch, manifest_tables, live_counts, capsys, growth_pct=2.0, growth_rows=1000):
    """Drive reconcile_counts with a fake connector that returns live_counts per table."""
    monkeypatch.setenv("PW", "secret")
    manifests = [(None, {"databases": {"db": {"tables": manifest_tables}}})]

    class Cur:
        def execute(self, sql):
            self.table = sql.split("`")[1]

        def fetchone(self):
            return (live_counts[self.table],)

        def close(self):
            pass

    class Conn:
        def cursor(self):
            return Cur()

        def close(self):
            pass

    fake = type(sys)("mysql.connector")
    fake.connect = lambda **kw: Conn()
    pkg = type(sys)("mysql")
    pkg.connector = fake
    monkeypatch.setitem(sys.modules, "mysql", pkg)
    monkeypatch.setitem(sys.modules, "mysql.connector", fake)
    ok = drc.reconcile_counts(_Args(), manifests, growth_pct=growth_pct, growth_rows=growth_rows)
    return ok, capsys.readouterr().out


def test_reconcile_accepts_normal_growth_after_the_dump(monkeypatch, capsys):
    ok, out = _reconcile(monkeypatch, {"t": {"rows": 1000}}, {"t": 1050}, capsys)
    assert ok is True
    assert "COUNTS OK" in out and "all 1000" in out


def test_reconcile_fails_when_the_source_holds_far_more_than_was_dumped(monkeypatch, capsys):
    # A dump that stopped early looks exactly like this: the source has rows the file lacks.
    ok, out = _reconcile(monkeypatch, {"t": {"rows": 1000}}, {"t": 900000}, capsys)
    assert ok is False
    assert "dump is short" in out


def test_reconcile_fails_when_the_source_lost_dumped_rows(monkeypatch, capsys):
    ok, out = _reconcile(monkeypatch, {"t": {"rows": 1000}}, {"t": 999}, capsys)
    assert ok is False
    assert "no longer exist on the source" in out


def test_reconcile_growth_allowance_is_proportional_plus_floor(monkeypatch, capsys):
    # 2% of 1,000 plus 1,000 rows = 1,020 allowed; 1,019 passes, 1,021 fails.
    ok, _ = _reconcile(monkeypatch, {"t": {"rows": 1000}}, {"t": 2019}, capsys)
    assert ok is True
    ok, _ = _reconcile(monkeypatch, {"t": {"rows": 1000}}, {"t": 2021}, capsys)
    assert ok is False
