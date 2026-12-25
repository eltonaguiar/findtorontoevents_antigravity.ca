#!/usr/bin/env python3
"""Dump MySQL databases to gzipped SQL using mysql.connector — no mysqldump binary needed.

Needed because the GoDaddy cPanel host has no mysqldump on our side and GitHub-hosted
runners cannot be whitelisted in cPanel Remote MySQL (their IPs rotate). The gx10
self-hosted runner has a static public IP that is already allowed.

Credentials resolution order, per database:
  1. --user with --password-env VAR                  (one account shared by every --databases,
                                                      e.g. the 50webs per-database users)
  2. $GODADDY_DB_USER / $GODADDY_DB_PASSWORD          (repository secret, preferred)
  3. <creds-file> block "GODADDY DATABASE for <dbname>" with user:/pw: lines
     (default ~/dbpasses.txt — the self-hosted runner's own credential file)
  4. $DB_PASSWORDS_JSON  {"db": "pw"} or {"db": ["user", "pw"]}

Every run also writes <outdir>/_manifest.json: per table, the exact dumped row count, the
file name, its size and sha256. The row count is what makes a restore verifiable without
loading the dump (see tools/db_dump_restore_check.py).

Usage:
  python tools/godaddy_db_dump.py --outdir /tmp/db_backups \
      --databases ejaguiar1_deals ejaguiar1_stocks ...

  # one database whose tables are too large to keep in a single file:
  python tools/godaddy_db_dump.py --outdir /tmp/bt --host mysql.50webs.com \
      --databases ejaguiar1_backtests --user ejaguiar1_backtests \
      --password-env BACKTESTS_DB_PASS --per-table --exclude-tables bt_backtest_trades
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import sys
import time

try:
    import mysql.connector as mc
except ImportError:      # reported by main() so the module stays importable (tests, linting)
    mc = None

DEFAULT_HOST = "p3plzcpnl508313.prod.phx3.secureserver.net"   # GoDaddy cPanel server
DEFAULT_PORT = 3306
BATCH = 500
SHARD_ROWS = 2_000_000       # rows per shard for a table too large to hold as one file
MANIFEST_NAME = "_manifest.json"
DEFAULT_MIN_FREE_MB = 512     # refuse to keep writing a dump when the filesystem gets this tight
SESSION_NET_TIMEOUT = 600     # seconds; server default net_write_timeout is 60
CONNECT_ATTEMPTS = 3          # transient connect failures (timeout, 1158/2006/2013)
CONNECT_RETRY_SECONDS = 10
MAX_RECONNECTS = 3            # server-side disconnect mid-dump: reconnect and resume


def parse_creds_file(path):
    """Return ({dbname: (user, password)}, default) from the 'GODADDY DATABASE for <db>' blocks.

    The file usually documents one GoDaddy block for a single database, while the same user
    (e.g. johndoe) holds privileges on all of them, so callers fall back to that first block
    for databases that are not named explicitly.
    """
    out = {}
    if not path or not os.path.exists(path):
        return {}, None
    cur = None
    user = pw = None
    for raw in open(path, encoding="utf-8", errors="replace"):
        line = raw.strip()
        m = re.match(r"GODADDY DATABASE for\s+(\S+)", line, re.I)
        if m:
            if cur and user and pw:
                out[cur] = (user, pw)
            cur, user, pw = m.group(1), None, None
            continue
        if cur:
            if line.lower().startswith("user:"):
                user = line.split(":", 1)[1].strip()
            elif line.lower().startswith("pw:"):
                pw = line.split(":", 1)[1].strip()
                out[cur] = (user, pw)
    clean = {k: v for k, v in out.items() if v[0] and v[1]}
    default = next(iter(clean.values()), None)
    return clean, default


def resolve(db, creds_file_map, passwords_json, default_creds=None, fixed_creds=None):
    if fixed_creds:
        return fixed_creds
    u = os.environ.get("GODADDY_DB_USER")
    p = os.environ.get("GODADDY_DB_PASSWORD")
    if u and p:
        return u, p
    if db in creds_file_map:
        return creds_file_map[db]
    if default_creds:
        # One GoDaddy user typically holds rights on every database in the account.
        return default_creds
    if isinstance(passwords_json, dict):
        v = passwords_json.get(db)
        if isinstance(v, str) and v:
            return db, v
        if isinstance(v, (list, tuple)) and len(v) >= 2:
            return str(v[0]), str(v[1])
    return None, None


def sql_value(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):         # before int: bool is an int subclass
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (bytes, bytearray)):
        return "0x" + v.hex() if v else "''"
    s = str(v)
    s = s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "\\r")
    return "'" + s + "'"


def configure_session(cur, seconds=SESSION_NET_TIMEOUT):
    """Raise this session's net read/write timeout above the server default (60 s).

    mysql.50webs.com ships net_write_timeout=60 / net_read_timeout=30. When the server cannot
    push the next packet to a client that is slow to consume a large result set (two backup
    jobs sharing the gx10 runner, or any loaded client), it aborts the connection and the dump
    dies mid-shard with `OperationalError: 1158 (08S01): Got an error reading communication
    packets` or `InterfaceError: 2013: Lost connection to MySQL server during query`. Both
    failures were observed on the 231M-row at_local_picks dump; SET SESSION is permitted for
    the ejaguiar1_stocks account (verified 2026-12-25).
    """
    for name in ("net_read_timeout", "net_write_timeout"):
        cur.execute(f"SET SESSION {name} = {int(seconds)}")


def is_connection_lost(exc):
    """True for the server-side disconnects that a retry can recover from (1158/2006/2013)."""
    code = getattr(exc, "errno", None)
    if code in (1158, 2006, 2013):
        return True
    text = str(exc)
    return any(s in text for s in ("1158 (08S01)", "2006 (HY000)", "2013 (HY000)",
                                    "Got an error reading communication packets",
                                    "Lost connection to MySQL server"))


def _write_header(fh, db, host, table=None):
    fh.write(f"-- dump of `{db}`" + (f".`{table}`" if table else "") + f" from {host}\n")
    fh.write("-- generated " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + "\n")
    fh.write("SET FOREIGN_KEY_CHECKS=0;\n")


def free_mb(path):
    """Free megabytes on the filesystem holding path, or None if it cannot be measured."""
    try:
        st = os.statvfs(path)
    except (AttributeError, OSError):    # statvfs is POSIX-only
        return None
    return st.f_bavail * st.f_frsize // 1048576


def _write_table(cur, fh, table, guard=None):
    """Write one table's DDL and rows to fh. Returns (rows written, column count).

    `guard(rows_written)` runs after every batch and may raise to abort the table; that is what
    turns "the disk filled up" into a clean error instead of a truncated file that looks whole.
    """
    cur.execute(f"SHOW CREATE TABLE `{table}`")
    ddl = cur.fetchone()[1]
    fh.write(f"\n-- table `{table}`\nDROP TABLE IF EXISTS `{table}`;\n{ddl};\n\n")
    cur.execute(f"SELECT * FROM `{table}`")
    cols = [d[0] for d in cur.description]
    if not cols:            # pathological: a table with no columns has nothing to insert
        return 0, 0
    collist = ",".join(f"`{c}`" for c in cols)
    written = 0
    while True:
        rows = cur.fetchmany(BATCH)
        if not rows:
            break
        vals = ",\n".join("(" + ",".join(sql_value(v) for v in r) + ")" for r in rows)
        fh.write(f"INSERT INTO `{table}` ({collist}) VALUES\n{vals};\n")
        written += len(rows)
        if guard:
            guard(written, table)
    return written, len(cols)


def _discard(path):
    """Remove a half-written dump; reporting why beats leaving a fake backup on disk."""
    try:
        os.unlink(path)
        print(f"::warning title=Removed partial dump::{os.path.basename(path)}")
    except OSError:
        pass


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _dump_table_in_shards(cur, db, host, outdir, table, shard_rows, guard, state=None):
    """Dump `table` as consecutive primary-key range shards into outdir/<db>__<table>/.

    Returns {shard_name: {rows, columns, file, bytes}}. Sharding is by the table's first
    column (its primary key, `id` in practice) using keyset pagination: every shard is a
    separate file that stands alone, so a partial run loses one shard instead of a 2 GB file
    the runner could never hold.

    `state` (optional dict) carries the completed shards so a caller that reconnects after a
    server-side disconnect resumes at the next shard instead of starting over.
    """
    state = state if state is not None else {}
    if state.get("index"):
        entries = state["entries"]
        cursor_at = state["cursor_at"]
        key = state["key"]
        total = state["total"]
        index = state["index"]
    else:
        cur.execute(f"SHOW KEYS FROM `{table}` WHERE Key_name = 'PRIMARY'")
        pk = cur.fetchall()
        if not pk:
            raise RuntimeError(f"`{table}` has no primary key; sharding needs one (use --per-table)")
        key = pk[0][4]

        cur.execute(f"SELECT MIN(`{key}`), MAX(`{key}`), COUNT(*) FROM `{table}`")
        lo, _hi, total = cur.fetchone()
        if not total:
            print(f"::warning title=Empty table::{db}.{table} has no rows; nothing to shard")
            return {}
        entries = {}
        cursor_at = lo - 1
        index = 0
        state.update(entries=entries, cursor_at=cursor_at, key=key, total=total, index=index)
    cols = None
    shard_dir = os.path.join(outdir, f"{db}__{table}")
    os.makedirs(shard_dir, exist_ok=True)

    while True:
        index += 1
        name = f"{table}.part{index:03d}.sql.gz"
        path = os.path.join(shard_dir, name)
        try:
            with gzip.open(path, "wt", encoding="utf-8", compresslevel=6) as fh:
                _write_header(fh, db, host, table)
                fh.write(f"\n-- table `{table}` shard {index}: `{key}` > {cursor_at} "
                         f"ORDER BY `{key}` LIMIT {shard_rows}\n")
                if index == 1:
                    cur.execute(f"SHOW CREATE TABLE `{table}`")
                    ddl = cur.fetchone()[1]
                    fh.write(f"DROP TABLE IF EXISTS `{table}`;\n{ddl};\n\n")
                cur.execute(f"SELECT * FROM `{table}` WHERE `{key}` > {cursor_at} "
                            f"ORDER BY `{key}` LIMIT {shard_rows}")
                cols = [d[0] for d in cur.description]
                collist = ",".join(f"`{c}`" for c in cols)
                written = 0
                while True:
                    # Never read past the shard bound: fetchmany(BATCH) alone would let a shard
                    # overshoot by up to BATCH-1 rows and skew every following shard's key range.
                    rows = cur.fetchmany(min(BATCH, shard_rows - written))
                    if not rows:
                        break
                    vals = ",\n".join("(" + ",".join(sql_value(v) for v in r) + ")" for r in rows)
                    fh.write(f"INSERT INTO `{table}` ({collist}) VALUES\n{vals};\n")
                    written += len(rows)
                    cursor_at = rows[-1][0]
                    guard(written, table)
                    if written >= shard_rows:
                        break
                fh.write(f"\n-- end table `{table}` shard {index} rows={written}\n")
                fh.write("SET FOREIGN_KEY_CHECKS=1;\n")
        except BaseException:
            _discard(path)
            raise
        if not written:
            _discard(path)
            break
        entries[name] = {"table": table, "rows": written, "columns": len(cols),
                         "file": f"{db}__{table}/{name}",
                         "bytes": os.path.getsize(path)}
        state.update(cursor_at=cursor_at, index=index)
        print(f"    {table} shard {index:03d}: {written} rows  "
              f"{os.path.getsize(path)/1048576:.1f} MB  up to {key}={cursor_at}")
    return entries


def _connect(host, port, user, password, db, attempts=CONNECT_ATTEMPTS):
    """mc.connect + configure_session, retrying transient connection errors a few times."""
    last = None
    for attempt in range(1, attempts + 1):
        try:
            conn = mc.connect(host=host, port=port, user=user, password=password, database=db,
                               connection_timeout=20, use_pure=True, autocommit=True)
            cur = conn.cursor()
            configure_session(cur)
            cur.close()
            return conn
        except Exception as e:  # noqa: BLE001
            last = e
            if not is_connection_lost(e) and "timed out" not in str(e).lower() \
                    and "Can't connect" not in str(e):
                raise
            print(f"::warning title=MySQL connect attempt {attempt}/{attempts} failed::"
                  f"{type(e).__name__}: {str(e)[:160]}")
            if attempt < attempts:
                time.sleep(CONNECT_RETRY_SECONDS)
    raise last


def dump_db(db, host, port, user, password, outdir, per_table=False, tables=None, exclude=(),
            min_free_mb=DEFAULT_MIN_FREE_MB, shard_tables=None, shard_rows=SHARD_ROWS,
            max_reconnects=MAX_RECONNECTS):
    """Write this database's dump(s) into outdir.

    Returns {table: {"rows", "file", "bytes", "sha256"}} — one entry per dumped table, or one
    entry per shard for tables listed in `shard_tables`. Raises on a connection, read or
    out-of-space error.

    A server-side disconnect during a sharded dump (`1158`/`2006`/`2013`) is retried by
    reconnecting and resuming at the next uncompleted shard, at most `max_reconnects` times.
    """
    if mc is None:
        raise RuntimeError("mysql.connector is not installed")
    shards = set(shard_tables or ())

    def guard(written, table):
        free = free_mb(outdir)
        if free is not None and free < min_free_mb:
            raise RuntimeError(
                f"out of space: {free}MB free on the dump filesystem, floor is {min_free_mb}MB "
                f"(stopped inside `{table}` after {written} rows)")
    conn = _connect(host, port, user, password, db)
    cur = conn.cursor()
    results = {}
    try:
        cur.execute("SHOW FULL TABLES")
        present = [r[0] for r in cur.fetchall()]
        wanted = present
        if tables:
            missing = [t for t in tables if t not in present]
            if missing:
                print(f"::warning title=Table(s) not found in {db}::" + ", ".join(missing))
            wanted = [t for t in present if t in tables]
        if exclude:
            excluded = set(exclude)
            wanted = [t for t in wanted if t not in excluded]

        if per_table:
            for table in wanted:
                # A table far larger than the free space on the dump filesystem is written as
                # consecutive primary-key shards, in its own subdirectory, so each write is
                # bounded and a full disk costs one shard, not the whole table.
                if table in shards:
                    state = {}
                    reconnects = 0
                    while True:
                        try:
                            results.update(_dump_table_in_shards(
                                cur, db, host, outdir, table, shard_rows, guard, state=state))
                            break
                        except Exception as e:  # noqa: BLE001
                            if not is_connection_lost(e) or reconnects >= max_reconnects:
                                raise
                            reconnects += 1
                            print(f"::warning title=Connection lost during {table}::"
                                  f"{type(e).__name__}: {str(e)[:160]} - reconnecting "
                                  f"({reconnects}/{max_reconnects}) and resuming at shard "
                                  f"{state.get('index', 0) + 1}")
                            try:
                                cur.close()
                                conn.close()
                            except Exception:  # noqa: BLE001
                                pass
                            conn = _connect(host, port, user, password, db)
                            cur = conn.cursor()
                    continue
                path = os.path.join(outdir, f"{db}__{table}.sql.gz")
                try:
                    with gzip.open(path, "wt", encoding="utf-8", compresslevel=6) as fh:
                        _write_header(fh, db, host, table)
                        written, ncols = _write_table(cur, fh, table, guard)
                        fh.write(f"\n-- end table `{table}` rows={written}\n")
                        fh.write("SET FOREIGN_KEY_CHECKS=1;\n")
                except BaseException:
                    # Never leave a truncated table behind: a partial .sql.gz is a file that
                    # looks like a backup and restores as a silently short table.
                    _discard(path)
                    raise
                results[table] = {"table": table, "rows": written, "columns": ncols,
                                  "file": os.path.basename(path),
                                  "bytes": os.path.getsize(path)}
        else:
            path = os.path.join(outdir, f"{db}.sql.gz")
            counts = {}
            try:
                with gzip.open(path, "wt", encoding="utf-8", compresslevel=6) as fh:
                    _write_header(fh, db, host)
                    for table in wanted:
                        counts[table] = _write_table(cur, fh, table, guard)
                    fh.write("\nSET FOREIGN_KEY_CHECKS=1;\n")
            except BaseException:
                _discard(path)
                raise
            size = os.path.getsize(path)
            for table in wanted:
                written, ncols = counts[table]
                results[table] = {"table": table, "rows": written, "columns": ncols,
                                  "file": os.path.basename(path), "bytes": size}
    finally:
        cur.close()
        conn.close()
    # Tables can share one file (single-file layout), so hash each file once, not per table.
    hashes = {}
    for entry in results.values():
        if entry["file"] not in hashes:
            hashes[entry["file"]] = _sha256(os.path.join(outdir, entry["file"]))
        entry["sha256"] = hashes[entry["file"]]
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--databases", nargs="+", required=True)
    ap.add_argument("--host", default=os.environ.get("GODADDY_DB_HOST", DEFAULT_HOST))
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--creds-file", default=os.path.expanduser("~/dbpasses.txt"))
    ap.add_argument("--user", default=None,
                    help="one account for every --databases entry (overrides the creds file)")
    ap.add_argument("--password-env", default=None,
                    help="name of the env var holding that account's password; never logged")
    ap.add_argument("--per-table", action="store_true",
                    help="one <db>__<table>.sql.gz per table instead of a single <db>.sql.gz")
    ap.add_argument("--tables", nargs="+", default=None, help="dump only these tables")
    ap.add_argument("--exclude-tables", nargs="+", default=None, help="skip these tables")
    ap.add_argument("--min-free-mb", type=int, default=DEFAULT_MIN_FREE_MB,
                    help="abort a table when the dump filesystem drops below this (0 disables)")
    ap.add_argument("--shard-tables", nargs="+", default=None,
                    help="write these tables as primary-key range shards, one file per shard")
    ap.add_argument("--shard-rows", type=int, default=SHARD_ROWS,
                    help=f"rows per shard (default {SHARD_ROWS})")
    a = ap.parse_args()

    if mc is None:
        print("::error title=mysql.connector missing::python3 -m pip install mysql-connector-python")
        return 2

    fixed_creds = None
    if a.user:
        pw = os.environ.get(a.password_env or "", "")
        if not pw:
            print(f"::error title=Missing password::{a.password_env or '(no --password-env given)'} "
                  f"is empty on this runner")
            return 2
        fixed_creds = (a.user, pw)

    os.makedirs(a.outdir, exist_ok=True)
    file_map, file_default = parse_creds_file(a.creds_file)
    try:
        passwords_json = json.loads(os.environ.get("DB_PASSWORDS_JSON") or "{}")
    except Exception:
        passwords_json = {}

    manifest = {"generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "host": a.host, "per_table": bool(a.per_table), "databases": {}}
    ok, failed = [], []
    for db in a.databases:
        user, pw = resolve(db, file_map, passwords_json, file_default, fixed_creds)
        if not user or not pw:
            print(f"::warning title=No credentials for {db}::skipping (add GODADDY_DB_PASSWORD, "
                  f"--user/--password-env, or an entry in {a.creds_file})")
            failed.append(db)
            continue
        started = time.time()
        try:
            results = dump_db(db, a.host, a.port, user, pw, a.outdir,
                              per_table=a.per_table, tables=a.tables,
                              exclude=a.exclude_tables or (), min_free_mb=a.min_free_mb,
                              shard_tables=a.shard_tables, shard_rows=a.shard_rows)
        except Exception as e:  # noqa: BLE001
            print(f"::error title=Dump failed for {db}::{type(e).__name__}: {str(e)[:200]}")
            failed.append(db)
            continue
        rows = sum(r["rows"] for r in results.values())
        size = sum({r["file"]: r["bytes"] for r in results.values()}.values())
        manifest["databases"][db] = {"user": user, "elapsed_secs": round(time.time() - started, 1),
                                     "tables": results}
        print(f"  {db}: {len(results)} table(s), {rows} rows, {size/1048576:.1f} MB "
              f"({time.time()-started:.0f}s)")
        if a.per_table:
            for table, r in sorted(results.items(), key=lambda kv: -kv[1]["rows"]):
                print(f"    {table:<40} {r['rows']:>12} rows  {r['bytes']/1048576:>9.1f} MB  "
                      f"sha256 {r['sha256'][:16]}")
        ok.append(db)

    try:
        with open(os.path.join(a.outdir, MANIFEST_NAME), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=1, sort_keys=True)
    except OSError as e:
        # A full disk is exactly when the manifest matters most, so say so plainly instead of
        # dying in a traceback with a zero-byte _manifest.json beside a complete-looking dump.
        print(f"::error title=Cannot write the manifest::{type(e).__name__}: {e}")
        failed.extend(ok)
        ok = []

    print(f"\nEXPORTED {len(ok)}/{len(a.databases)} databases")
    if failed:
        print("NOT EXPORTED: " + ", ".join(failed))
    if not ok:
        print("::error title=No database could be dumped::all targets failed")
        return 1
    if failed:
        print(f"::warning title=Partial backup::{len(failed)} database(s) not dumped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
