#!/usr/bin/env python3
"""Export the 50webs MySQL databases to the ``.b64gz`` dumps the mirror importer reads.

CLI only, and that is the point
-------------------------------
This replaces ``scripts/db_export_runner.php``, a 19 KB PHP file that had to be
uploaded into the 50webs docroot because ``mysql.50webs.com`` only accepts
connections from the host's own network (the runner's server-side view of the
client address is ``10.123.0.229``). Every byte of PHP in a docroot is
world-reachable for as long as it is there: the sync had to leave the runner in
``/findtorontoevents.ca/db_export_tmp.php`` for the length of a run, an aborted
run left it in ``/tdotevent.ca`` for hours, and the host's own security audit
found it serving whole-database dumps. A token gate and an IP allowlist only
narrow who can hit it. Running the export from the self-hosted runner (which is
on that same network) removes the web surface entirely: nothing is uploaded to
the source host, and only the compressed dumps leave the runner.

Dump contract - unchanged, ``scripts/db_import_runner.php`` depends on it
-----------------------------------------------------------------------
``<db>.b64gz`` is ``base64(gzip(SQL))`` where

* the gzip stream is a **single member** (the importer pipes it through one
  ``inflate`` context; concatenated members would silently drop all but the
  first),
* the base64 is emitted in **3,145,728-byte slices** of the compressed stream -
  the importer's ``fread`` size, and a multiple of 3 so per-slice base64
  concatenates back into valid base64,
* the SQL is a header, ``SET FOREIGN_KEY_CHECKS=0;``, then per table
  ``DROP TABLE IF EXISTS`` + ``SHOW CREATE TABLE`` + ``INSERT`` batches of 500
  rows, then ``SET FOREIGN_KEY_CHECKS=1;`` - the importer splits statements on
  ``;\\n`` and replays ``DROP``/``CREATE`` against the mirror, so a table whose
  dump is half-written would rewrite the mirror's schema around half its rows.
  Each table is therefore dumped to a ``.part`` file and only appended to the
  gzip stream once it completes.

An empty database (``ejaguiar1_deals`` has no tables) is a successful export
with **no file**: the Upload step globs ``/tmp/db_sync/*.b64gz`` and the Import
step imports every file it finds, so an empty file would be a dropped database
on the mirror rather than an empty one.

Usage (CI):
    DB_CREDENTIALS_JSON='{...}' python3 tools/db_mirror_export.py
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import gzip
import json
import os
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# The eight databases the mirror has always carried. ``ejaguiar1_stocks`` alone is
# 43 GB of table data across 457 tables; see --max-table-bytes.
DEFAULT_DATABASES = (
    "ejaguiar1_deals",
    "ejaguiar1_events",
    "ejaguiar1_favcreators",
    "ejaguiar1_memecoin",
    "ejaguiar1_news",
    "ejaguiar1_sportsbet",
    "ejaguiar1_stocks",
    "ejaguiar1_tvmoviestrailers",
)

DEFAULT_HOST = "mysql.50webs.com"

# The importer's fread() size. A multiple of 3, so each slice's base64 is
# self-contained and the concatenation decodes to the same bytes.
B64_SLICE = 3145728

# 256 MB by information_schema.data_length. Measured on the source:
# bt_backtest_trades is 29.9 GB (40.0 M rows) and at_local_picks 14.5 GB
# (76.3 M rows); they alone are ~44 GB of SQL, ~37 minutes of reads, and they
# never reached the mirror (every attempt over the web runner answered HTTP 500).
# Everything under the cap totals ~0.6 GB of SQL -> ~75 MB of .b64gz, which fits
# a nightly run, the runner's disk and the target host.
DEFAULT_MAX_TABLE_BYTES = 268435456

# Lanes: how many tables of one database may be dumped at the same time. Two is
# what PR #2690 settled on for the web runner (EXPORT_MAX_WORKERS) after four
# pushed the shared host into a refusal window. A database with at least
# BIG_DB_TABLES tables gets ONE lane regardless, because a 477-table database is
# where the pool died; small ones (60/58/50/2 tables) keep their parallelism.
# Same names as #2690's workflow constants, env-overridable.
MAX_WORKERS = int(os.environ.get("EXPORT_MAX_WORKERS", "2"))
BIG_DB_TABLES = int(os.environ.get("EXPORT_BIG_DB_TABLES", "120"))

# Rows per INSERT. Bounds the statement text and the importer's per-statement
# memory in its PHP split fallback.
INSERT_BATCH = 500
FETCH_BATCH = 2000

# Types whose text form is not losslessly round-trippable through a quoted string.
BINARY_TYPES = frozenset({
    "binary", "varbinary", "tinyblob", "blob", "mediumblob", "longblob",
    "bit", "geometry", "point", "linestring", "polygon", "multipoint",
    "multilinestring", "multipolygon", "geometrycollection",
})


class TableTimeout(Exception):
    """A single table burned its wall-clock allowance, or the socket hung."""


def _is_connection_error(exc: BaseException) -> bool:
    """True when ``exc`` means the MySQL socket died, so a reconnect can recover.

    mysql.connector raises ``OperationalError("MySQL Connection not available")``
    when the server has dropped the connection mid-export (run 51744465525:
    ``ejaguiar1_stocks`` lost its socket while reading one table and every
    following table in that database failed with that exact error). The process
    still holds the host and credentials, so a fresh connection usually works.

    Authentication and privilege errors (1044, 1045, 1049) are NOT connection
    errors: retrying them per table would only re-fail identically.
    """
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return True
    name = type(exc).__name__
    if name in ("ReadTimeoutError", "WriteTimeoutError"):
        return True
    if name in ("OperationalError", "InterfaceError"):
        errno = getattr(exc, "errno", None)
        return errno not in (1044, 1045, 1049)
    return False


class _GzB64Sink:
    """A binary sink that base64-encodes what it receives in :data:`B64_SLICE` slices.

    Wrapping the gzip stream rather than the SQL keeps the file at the importer's
    exact alignment without ever holding a whole dump in memory.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._fh = open(path, "wb")
        self._buf = bytearray()
        self.compressed_bytes = 0
        self.written_bytes = 0

    def write(self, data: bytes) -> int:
        self.compressed_bytes += len(data)
        self._buf += data
        while len(self._buf) >= B64_SLICE:
            chunk = bytes(self._buf[:B64_SLICE])
            del self._buf[:B64_SLICE]
            self._fh.write(base64.b64encode(chunk))
            self.written_bytes += (B64_SLICE // 3) * 4
        return len(data)

    def flush(self) -> None:
        pass

    def close(self) -> None:
        if self._buf:
            encoded = base64.b64encode(bytes(self._buf))
            self._fh.write(encoded)
            self.written_bytes += len(encoded)
            self._buf.clear()
        self._fh.close()


@contextlib.contextmanager
def _alarm(seconds: float):
    """Interrupt the enclosed block after ``seconds`` on the main thread.

    ``signal.setitimer`` is the only guard that also covers a socket that stopped
    answering mid-``fetchmany``: a wall-clock check between batches cannot fire
    while the read blocks, and the job cap is 90 minutes. Signals only exist on
    the main thread, so parallel lanes rely on the connection's ``read_timeout``
    instead (set by ``connect`` when --table-timeout-s is given).
    """
    if not (seconds and seconds > 0 and hasattr(signal, "setitimer")
            and hasattr(signal, "ITIMER_REAL")
            and threading.current_thread() is threading.main_thread()):
        yield
        return
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def sql_value(value: object, data_type: str = "") -> bytes:
    """One SQL literal for ``value``, escaped the way the web runner did.

    Binary columns become hex literals because they have no quoted-string form;
    everything else takes the backslash escapes the import target parses.
    Backslashes are doubled first, or the escapes added for the other characters
    would themselves be escaped.
    """
    if value is None:
        return b"NULL"
    if not isinstance(value, bytes):
        if isinstance(value, bool):
            return b"1" if value else b"0"
        if isinstance(value, (int, float)):
            return str(value).encode("ascii")
        value = str(value).encode("utf-8", "surrogateescape")
    if data_type.lower() in BINARY_TYPES:
        return b"0x" + value.hex().encode("ascii")
    return (
        b"'"
        + value.replace(b"\\", b"\\\\")
        .replace(b"'", b"\\'")
        .replace(b"\n", b"\\n")
        .replace(b"\r", b"\\r")
        .replace(b"\x00", b"\\0")
        .replace(b"\x1a", b"\\Z")
        + b"'"
    )


def connect(host: str, user: str, password: str, database: str,
            read_timeout: int | None = None):
    try:
        import mysql.connector
    except ImportError as exc:  # pragma: no cover - CI fail-closed path
        raise SystemExit(
            "::error::mysql-connector-python is not installed, so the databases cannot be "
            "exported from here. This export must run on the self-hosted runner that shares "
            "mysql.50webs.com's network (runner label 'gx10-arm64' via "
            f"vars.ACTIONS_RUNNER_LABEL); on any other runner the source host is unreachable "
            f"by design. ({exc})"
        )
    kwargs = {}
    if read_timeout and read_timeout > 0:
        # The per-table SIGALRM alarm is main-thread only; parallel lanes still need
        # the socket to give up after --table-timeout-s instead of hanging the job.
        kwargs["read_timeout"] = int(read_timeout)
    return mysql.connector.connect(
        host=host,
        user=user,
        password=password,
        database=database,
        connection_timeout=30,
        use_pure=True,
        **kwargs,
    )


def table_plan(cur, schema: str) -> list[tuple[str, int]]:
    """Every base table of ``schema`` with its data length, in name order.

    Views are excluded: ``ejaguiar1_stocks`` has 20 of them, they hold no rows, and
    ``DROP TABLE``/``CREATE TABLE`` against a view fails on the import target.
    """
    cur.execute(
        "SELECT table_name, COALESCE(data_length, 0) FROM information_schema.tables "
        "WHERE table_schema = %s AND table_type = 'BASE TABLE' ORDER BY table_name",
        (schema,),
    )
    return [(name, int(size or 0)) for name, size in cur.fetchall()]


def insert_columns(cur, schema: str, table: str) -> list[tuple[str, str]]:
    """Writable columns as ``(name, data_type)`` in ordinal order.

    Generated columns are excluded: MySQL 8 rejects an INSERT that names them
    (``ejaguiar1_stocks.analyst_actions.dedupe_key`` and
    ``picks_now_tracker.pick_date`` are STORED GENERATED). Invisible columns are
    excluded for the same reason a bare ``SELECT *`` would not match.
    """
    cur.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = %s AND table_name = %s "
        "AND UPPER(extra) NOT LIKE '%%VIRTUAL GENERATED%%' "
        "AND UPPER(extra) NOT LIKE '%%STORED GENERATED%%' "
        "AND UPPER(extra) NOT LIKE '%%INVISIBLE%%' "
        "ORDER BY ordinal_position",
        (schema, table),
    )
    return [(name, (data_type or "").lower()) for name, data_type in cur.fetchall()]


def dump_table(conn, table: str, columns: list[tuple[str, str]], out_path: Path,
               deadline: float | None) -> tuple[int, int]:
    """Write one table's rows to ``out_path``. Returns ``(rows, bytes)``.

    Raises :class:`TableTimeout` if ``deadline`` (monotonic) passes between batches;
    the caller deletes ``out_path`` and reports the table, so a half-written
    ``INSERT`` can never reach the dump.
    """
    names = ", ".join("`%s`" % name for name, _ in columns)
    types = [data_type for _, data_type in columns]
    rows_written = 0
    cur = conn.cursor(buffered=False, raw=True)
    try:
        cur.execute("SELECT %s FROM `%s`" % (names, table))
        header = ("INSERT INTO `%s` (%s) VALUES\n" % (table, names)).encode("utf-8")
        with open(out_path, "wb") as fh:
            batch: list[bytes] = []
            batch_bytes = 0

            def flush_batch() -> None:
                nonlocal batch, batch_bytes
                if batch:
                    fh.write(header + b",\n".join(batch) + b";\n")
                    batch = []
                    batch_bytes = 0

            while True:
                if deadline is not None and time.monotonic() > deadline:
                    raise TableTimeout(
                        "table exceeded the export budget after %d row(s)" % rows_written)
                chunk = cur.fetchmany(FETCH_BATCH)
                if not chunk:
                    break
                for row in chunk:
                    literal = b"(" + b", ".join(
                        sql_value(value, types[i]) for i, value in enumerate(row)
                    ) + b")"
                    batch.append(literal)
                    batch_bytes += len(literal) + 2
                    rows_written += 1
                    if len(batch) >= INSERT_BATCH:
                        flush_batch()
            flush_batch()
            fh.write(b"\n")
    finally:
        try:
            cur.close()
        except Exception:
            pass
    return rows_written, out_path.stat().st_size


def database_workers(table_count: int, max_workers: int = MAX_WORKERS,
                    big_db_tables: int = BIG_DB_TABLES) -> int:
    """Lanes for a database with ``table_count`` tables.

    PR #2690's rule, carried into the Python exporter: a database at or above
    BIG_DB_TABLES is where the host's pool dies under concurrent work, so it gets
    ONE lane regardless of max_workers. It is a count, not a name list, so a
    renamed or newly-large database is covered without editing it.
    """
    if table_count >= big_db_tables:
        return 1
    return max(1, int(max_workers))


def export_database(conn, schema: str, out_dir: Path, max_table_bytes: int,
                    deadline: float | None, table_timeout_s: float = 0,
                    log=print, workers: int = 1, connect_fn=None,
                    big_db_tables: int = BIG_DB_TABLES) -> dict:
    """Export one database to ``<out_dir>/<schema>.b64gz``.

    Returns a report dict: ``exported`` table names, ``rows``, ``sql_bytes``,
    ``compressed_bytes``, ``skipped_size``/``skipped_budget`` ``(table, bytes)``
    pairs, ``errors``, ``hung`` when the socket stopped answering (the caller
    must then drop the connection), and ``tables``/``workers`` (planned table
    count and the lane count actually used). A database with no tables reports
    ``exported=[]`` and writes no file.

    ``workers`` is the lane ceiling for a small database: ``len(plan) >=
    big_db_tables`` pins it to one lane regardless. Parallel lanes need their own
    connection each (mysql-connector's pure-Python protocol is not safe to share
    between threads), so they come from ``connect_fn``; without one, or for a big
    database, the export runs on the connection passed in.
    """
    report = {
        "database": schema,
        "exported": [],
        "rows": 0,
        "sql_bytes": 0,
        "compressed_bytes": 0,
        "skipped_size": [],
        "skipped_budget": [],
        "errors": [],
        "hung": False,
        "tables": 0,
        "workers": 1,
        "reconnects": 0,
    }
    final_path = out_dir / ("%s.b64gz" % schema)
    part_b64 = out_dir / (".%s.b64gz.part" % schema)
    for stale in (final_path, part_b64):
        stale.unlink(missing_ok=True)

    meta = conn.cursor()
    try:
        with _alarm(table_timeout_s):
            plan = table_plan(meta, schema)
    except TableTimeout as exc:
        report["errors"].append("%s: listing tables: %s" % (schema, exc))
        report["hung"] = True
        return report
    finally:
        meta.close()

    report["tables"] = len(plan)
    big_db = len(plan) >= big_db_tables
    lanes = database_workers(len(plan), workers, big_db_tables)
    if lanes > 1 and connect_fn is None:
        lanes = 1
    report["workers"] = lanes
    if big_db and workers > 1:
        # #2690's exact wording, printed rather than sent through `log` so a caller
        # that silences per-table logging still sees why a database was serialised.
        print("   %s: %d tables >= %d; one lane for this database"
              % (schema, len(plan), big_db_tables))

    sink = None
    gz = None
    sql_bytes = 0
    stop = threading.Event()
    extra_conns: list = []
    conn_lock = threading.Lock()
    thread_local = threading.local()
    shared_unclaimed = [lanes > 1]
    try:
        todo: list[tuple[str, int]] = []
        for table, size in plan:
            if size > max_table_bytes:
                report["skipped_size"].append((table, size))
                continue
            if deadline is not None and time.monotonic() > deadline:
                report["skipped_budget"].append((table, size))
                continue
            todo.append((table, size))
        sizes = dict(todo)

        def _lane_conn():
            """This thread's connection.

            Single-lane mode uses the one passed in (reopening via connect_fn if
            it was dropped after a socket error). Parallel lanes each take one
            connection: the first lane takes the caller's, the rest are opened via
            connect_fn and closed in the finally block.
            """
            nonlocal conn
            if lanes <= 1:
                if conn is None:
                    conn = connect_fn()
                    with conn_lock:
                        extra_conns.append(conn)
                return conn
            existing = getattr(thread_local, "conn", None)
            if existing is not None:
                return existing
            with conn_lock:
                if shared_unclaimed[0]:
                    shared_unclaimed[0] = False
                    thread_local.conn = conn
                    return conn
            opened = connect_fn()
            with conn_lock:
                extra_conns.append(opened)
            thread_local.conn = opened
            return opened

        def _drop_lane_conn() -> None:
            """Forget this thread's connection after a socket error so the next
            table opens a fresh one instead of reusing a dead socket."""
            nonlocal conn
            if lanes <= 1:
                try:
                    conn.close()
                except Exception:
                    pass
                conn = None
                return
            current = getattr(thread_local, "conn", None)
            if current is None:
                return
            thread_local.conn = None
            with conn_lock:
                if current in extra_conns:
                    extra_conns.remove(current)
            try:
                current.close()
            except Exception:
                pass

        def _fetch_one(table: str) -> tuple[str, str, str, int]:
            """Dump one table to its own .part file.

            Returns ``(table, err, create_sql, rows)``; ``err`` is ``""`` on success,
            ``"stopped"``, ``"budget"``, ``"hung:<message>"`` or an error string.

            A dead MySQL socket (``MySQL Connection not available`` and friends) is
            retried once on a fresh connection: the host dropped the session, not
            the table. Measured in run 51744465525: after ``ejaguiar1_stocks`` lost
            its socket, 306 following tables failed with that error in one pass.
            """
            if stop.is_set():
                return table, "stopped", "", 0
            if deadline is not None and time.monotonic() > deadline:
                return table, "budget", "", 0
            can_reconnect = lanes > 1 or connect_fn is not None
            for attempt in range(2):
                try:
                    lane = _lane_conn()
                    cur = lane.cursor()
                    try:
                        with _alarm(table_timeout_s):
                            columns = insert_columns(cur, schema, table)
                            cur.execute("SHOW CREATE TABLE `%s`" % table)
                            create_row = cur.fetchone()
                    finally:
                        cur.close()
                    if not create_row:
                        return table, "SHOW CREATE TABLE returned nothing", "", 0
                    part_sql = out_dir / (".%s.%s.sql.part" % (schema, table))
                    try:
                        with _alarm(table_timeout_s):
                            rows, _part_bytes = dump_table(lane, table, columns,
                                                           part_sql, deadline)
                    except Exception:
                        part_sql.unlink(missing_ok=True)
                        raise
                    return table, "", create_row[1], rows
                except TableTimeout as exc:
                    return table, "hung:%s" % exc, "", 0
                except Exception as exc:
                    if attempt == 0 and can_reconnect and _is_connection_error(exc):
                        with conn_lock:
                            report["reconnects"] += 1
                        _drop_lane_conn()
                        continue
                    return table, "%s: %s" % (type(exc).__name__, exc), "", 0
            return table, "connection retry exhausted", "", 0

        def _results():
            """Yield ``(table, err, create_sql, rows)`` in plan order.

            At most ``lanes`` tables are in flight, so a slow early table cannot
            let the other lanes run the whole database ahead of the writer and
            fill the disk with .part files. Results are consumed in plan order
            because the dump's table order is part of the importer contract.
            """
            if lanes <= 1:
                for table, _size in todo:
                    result = _fetch_one(table)
                    yield result
                    if result[1].startswith("hung:"):
                        stop.set()
                        return
                    if result[1] == "stopped":
                        return
                return
            pending = iter(todo)
            pool = ThreadPoolExecutor(max_workers=lanes)
            running: list = []

            def fill() -> None:
                while len(running) < lanes:
                    try:
                        table, _size = next(pending)
                    except StopIteration:
                        return
                    running.append(pool.submit(_fetch_one, table))

            try:
                fill()
                while running:
                    future = running.pop(0)
                    result = future.result()
                    yield result
                    if result[1].startswith("hung:"):
                        stop.set()
                        return
                    fill()
            finally:
                for future in running:
                    future.cancel()
                pool.shutdown(wait=True)

        results = _results()
        try:
            for table, err, create_sql, rows in results:
                part_sql = out_dir / (".%s.%s.sql.part" % (schema, table))
                if err == "stopped":
                    break
                if err == "budget":
                    report["skipped_budget"].append((table, sizes.get(table, 0)))
                    continue
                if err.startswith("hung:"):
                    stop.set()
                    report["errors"].append("%s.%s: %s" % (schema, table, err[5:]))
                    report["hung"] = True
                    break
                if err:
                    report["errors"].append("%s.%s: %s" % (schema, table, err))
                    continue

                if sink is None:
                    sink = _GzB64Sink(part_b64)
                    gz = gzip.GzipFile(filename="", mode="wb", fileobj=sink,
                                       compresslevel=9, mtime=0)
                    header = ("-- db_mirror_export of `%s`\n-- Generated: %s\n\n"
                              "SET FOREIGN_KEY_CHECKS=0;\n\n"
                              % (schema, time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())))
                    gz.write(header.encode("utf-8"))
                    sql_bytes += len(header)

                table_sql = ("DROP TABLE IF EXISTS `%s`;\n%s;\n\n" % (table, create_sql))
                gz.write(table_sql.encode("utf-8"))
                sql_bytes += len(table_sql)
                with open(part_sql, "rb") as replayed:
                    while True:
                        block = replayed.read(1 << 20)
                        if not block:
                            break
                        gz.write(block)
                        sql_bytes += len(block)
                part_sql.unlink(missing_ok=True)

                report["exported"].append(table)
                report["rows"] += rows
                log("   %s.%s: %d row(s)" % (schema, table, rows))
        finally:
            # Closes the generator (and its ThreadPoolExecutor) BEFORE the cleanup
            # below, so no lane can still be writing a .part file when it is swept.
            results.close()
    finally:
        stop.set()
        if gz is not None:
            try:
                gz.write(b"SET FOREIGN_KEY_CHECKS=1;\n")
                sql_bytes += len(b"SET FOREIGN_KEY_CHECKS=1;\n")
                gz.close()
            except Exception:
                pass
            gz = None
        if sink is not None:
            try:
                sink.close()
            except Exception:
                pass
            sink = None
            if report["exported"]:
                os.replace(part_b64, final_path)
                report["compressed_bytes"] = final_path.stat().st_size
        for extra in extra_conns:
            try:
                extra.close()
            except Exception:
                pass
        part_b64.unlink(missing_ok=True)
        for leftover in out_dir.glob(".%s.*.sql.part" % schema):
            leftover.unlink(missing_ok=True)

    report["sql_bytes"] = sql_bytes
    return report


def _summarise(report: dict, tables_total: int, max_table_bytes: int) -> None:
    name = report["database"]
    if not tables_total:
        print("   %s: no tables - nothing to export, no dump written" % name)
        return
    print("   %s: %d/%d tables, %.1f MB SQL -> %.1f KB compressed, %d rows"
          % (name, len(report["exported"]), tables_total,
             report["sql_bytes"] / 1048576, report["compressed_bytes"] / 1024,
             report["rows"]))
    if report["skipped_size"]:
        biggest = ", ".join("%s %.0f MB" % (t, b / 1048576)
                            for t, b in sorted(report["skipped_size"], key=lambda p: -p[1])[:5])
        print("   %s: %d table(s) skipped-by-size over the %d MB cap: %s"
              % (name, len(report["skipped_size"]),
                 max_table_bytes // 1048576, biggest))
    if report["skipped_budget"]:
        print("   %s: %d table(s) not started, export budget spent"
              % (name, len(report["skipped_budget"])))
    if report.get("reconnects"):
        print("   %s: %d reconnect(s) after a dropped MySQL connection"
              % (name, report["reconnects"]))
    if report["errors"]:
        print("   %s: partial - %s" % (name, "; ".join(report["errors"][:3])))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", default=os.environ.get("DB_SYNC_DIR", "/tmp/db_sync"))
    parser.add_argument("--status-file",
                        default=os.environ.get("DB_SYNC_STATUS", "/tmp/db_sync_status.json"))
    parser.add_argument("--host", default=os.environ.get("DB_EXPORT_HOST", DEFAULT_HOST))
    parser.add_argument("--databases", nargs="*", default=list(DEFAULT_DATABASES))
    parser.add_argument("--max-table-bytes", type=int,
                        default=int(os.environ.get("DB_EXPORT_MAX_TABLE_BYTES",
                                                   DEFAULT_MAX_TABLE_BYTES)))
    parser.add_argument("--budget-s", type=int,
                        default=int(os.environ.get("EXPORT_BUDGET_S", "2400")))
    parser.add_argument("--table-timeout-s", type=int,
                        default=int(os.environ.get("EXPORT_TABLE_TIMEOUT_S", "900")))
    parser.add_argument("--creds-json", default=os.environ.get("DB_CREDENTIALS_JSON", ""),
                        help="JSON object {db: [user, password]}; never logged")
    args = parser.parse_args(argv)

    try:
        creds = json.loads(args.creds_json) if args.creds_json.strip() else {}
    except ValueError as exc:
        print("::error::DB_CREDENTIALS_JSON is not valid JSON (%s). It must be the "
              "FINDTORONTOEVENTS_DB_CREDENTIALS secret: {db: [user, password]}." % exc)
        return 2
    if not isinstance(creds, dict) or not creds:
        print("::error::No database credentials resolved. DB_CREDENTIALS_JSON must carry "
              "{db: [user, password]} for each database in this export.")
        return 2

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    deadline = started + args.budget_s if args.budget_s > 0 else None

    def _alarm_handler(signum, frame):  # noqa: ARG001 - signal handler signature
        raise TableTimeout("no answer within --table-timeout-s %ds" % args.table_timeout_s)

    # SIGALRM exists on the runner (Linux) but not on every dev box; without it the
    # per-table hard timeout is unavailable, so say so instead of dying. --budget-s still
    # bounds the run between batches, so the job cap is still safe.
    alarm_available = hasattr(signal, "SIGALRM")
    previous = signal.signal(signal.SIGALRM, _alarm_handler) if alarm_available else None
    if not alarm_available:
        print("::warning::signal.SIGALRM unavailable here, so --table-timeout-s cannot "
              "interrupt a hung table; --budget-s still bounds the export")

    errors: list[str] = []
    notes: list[str] = []
    exported = 0
    conn = None
    try:
        for db in args.databases:
            pair = creds.get(db)
            if not pair or len(pair) < 2:
                errors.append("%s: no credentials in DB_CREDENTIALS_JSON" % db)
                continue

            def _connect_one(_pair=pair, _db=db):
                return connect(args.host, _pair[0], _pair[1], _db,
                               read_timeout=args.table_timeout_s)
            try:
                conn = _connect_one()
                report = export_database(conn, db, out_dir, args.max_table_bytes,
                                         deadline, args.table_timeout_s,
                                         workers=MAX_WORKERS, connect_fn=_connect_one)
            except SystemExit:
                raise
            except Exception as exc:
                errors.append("%s: %s: %s" % (db, type(exc).__name__, exc))
                print("   %s: could not export: %s: %s" % (db, type(exc).__name__, exc))
                report = None
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
                    conn = None

            if report is None:
                continue

            _summarise(report, len(report["exported"]) + len(report["skipped_size"])
                       + len(report["skipped_budget"]), args.max_table_bytes)
            if report["errors"]:
                errors.append("%s: %d table(s) failed (%s)"
                              % (db, len(report["errors"]), "; ".join(report["errors"][:3])))
            wrote_dump = bool(report["compressed_bytes"])
            has_tables = bool(report["exported"] or report["skipped_size"]
                              or report["skipped_budget"])
            if wrote_dump or not has_tables:
                exported += 1
            else:
                errors.append("%s: no dump written (%d table(s) skipped-by-size, "
                              "%d not started)" % (db, len(report["skipped_size"]),
                                                   len(report["skipped_budget"])))
            for table, size in report["skipped_size"]:
                notes.append("%s.%s: %.1f MB over the %d MB per-table cap"
                             % (db, table, size / 1048576, args.max_table_bytes // 1048576))
            for table, _size in report["skipped_budget"]:
                notes.append("%s.%s: not started, %ds export budget spent"
                             % (db, table, args.budget_s))
    finally:
        if alarm_available:
            signal.signal(signal.SIGALRM, previous)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    elapsed = time.monotonic() - started
    print("\n%s" % ("=" * 50))
    print("Total exported: %d/%d in %.0fs" % (exported, len(args.databases), elapsed))
    for note in notes:
        print("::warning title=db-export skipped::%s" % note)
    for err in errors[:20]:
        print("::warning title=db-export partial::%s" % err)
    if exported == 0:
        print("::error::No database exported - nothing would be mirrored.")
    elif errors:
        print("::warning title=db-sync incomplete::the mirror would be synced from an "
              "incomplete export - see the errors above")

    status = {"exported": exported, "total": len(args.databases),
              "errors": errors, "notes": notes}
    try:
        Path(args.status_file).write_text(json.dumps(status), encoding="utf-8")
    except Exception as exc:
        print("::warning::could not write %s: %s" % (args.status_file, exc))

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary and notes:
        try:
            with open(summary, "a", encoding="utf-8") as fh:
                fh.write("\n### Tables not exported\n\n")
                for note in notes[:40]:
                    fh.write("- %s\n" % note)
                if len(notes) > 40:
                    fh.write("- ... %d more\n" % (len(notes) - 40))
        except Exception:
            pass

    return 1 if exported == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
