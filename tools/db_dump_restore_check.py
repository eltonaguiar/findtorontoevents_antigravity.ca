#!/usr/bin/env python3
"""Prove a gzipped SQL dump is restorable: load one table for real, reconcile the rest by count.

A dump that is never loaded is a file, not a backup: a truncated gzip, a CREATE TABLE the target
server rejects, or a bad hex/UTF-8 literal all look identical to a good dump from outside. This
tool does two independent proofs off the manifest tools/godaddy_db_dump.py writes:

  1. restore    — one table is loaded for real into a throwaway MySQL server, and its COUNT(*)
                  and column count are compared with the manifest.
  2. reconcile  — with --host/--user/--password-env, every dumped table's manifest row count is
                  compared with the live server's COUNT(*). This is what covers tables too large
                  to load (a 27 GB table cannot be restored onto a runner with ~9 GB free), and
                  it is the only check that catches a dump that silently stopped early.

The throwaway server is a `mysql:<image>` container reached only through `docker exec`: no
published port, no host MySQL client, root password generated per run.

Usage:
  python tools/db_dump_restore_check.py --outdir /tmp/bt
  python tools/db_dump_restore_check.py --outdir /tmp/bt --table pattern_trials
  python tools/db_dump_restore_check.py --outdir /tmp/bt-small /tmp/bt-big \\
      --host mysql.50webs.com --user ejaguiar1_backtests --password-env BACKTESTS_DB_PASS

Exit codes: 0 proven, 1 mismatch or load failure, 2 nothing could be checked.
"""
import argparse
import gzip
import json
import os
import secrets
import subprocess
import sys
import time

MANIFEST_NAME = "_manifest.json"
LOAD_LIMIT = 200 * 1024 * 1024      # never try to restore a dump file larger than this


def sh(args):
    return subprocess.run(args, capture_output=True, text=True)


def load_manifests(outdirs):
    """Return [(dir, manifest)] and refuse duplicates.

    A table split into shards is one logical table described by several manifest entries, all
    under the same outdir. Two outdirs claiming the same logical table means two disagreeing
    dumps of it, which cannot both be verified.
    """
    loaded, owner = [], {}
    for outdir in outdirs:
        path = os.path.join(outdir, MANIFEST_NAME)
        if not os.path.exists(path):
            raise SystemExit(f"::error title=No manifest::{path} is missing, nothing to verify")
        with open(path, encoding="utf-8") as fh:
            manifest = json.load(fh)
        for db, info in manifest["databases"].items():
            for name, entry in info["tables"].items():
                key = (db, entry.get("table", name))
                if key in owner and owner[key] != outdir:
                    raise SystemExit(f"::error title=Duplicate dump::{db}.{key[1]} is described by "
                                     f"both {owner[key]} and {outdir}")
                owner[key] = outdir
        loaded.append((outdir, manifest))
    return loaded


def pick_restore_target(manifests, requested):
    """(outdir, db, table, entry) — the requested table, else the largest under LOAD_LIMIT.

    Only tables dumped as a single file are restorable targets: one shard of a split table
    loads cleanly but its row count is the shard's, not the table's, so restoring one proves
    nothing about the table.
    """
    candidates = []
    sharded = {}
    for outdir, manifest in manifests:
        for db, info in manifest["databases"].items():
            for name, entry in info["tables"].items():
                table = entry.get("table", name)
                if table != name:                    # one shard of a split table
                    sharded.setdefault(table, []).append(name)
                    continue
                if requested and table == requested:
                    return outdir, db, table, entry
                candidates.append((outdir, db, table, entry))
    if requested:
        if requested in sharded:
            raise SystemExit(f"::error title=Table is split into shards::{requested} is dumped as "
                             f"{len(sharded[requested])} part files; pick a single-file table")
        have = ", ".join(c[2] for c in candidates)
        raise SystemExit(f"::error title=Table not in dump::{requested} is not in any manifest "
                         f"(have: {have})")
    loadable = [c for c in candidates if c[3]["bytes"] <= LOAD_LIMIT and c[3]["rows"] > 0]
    if not loadable:
        raise SystemExit("::error title=Nothing to restore::every dumped table is either over "
                         f"{LOAD_LIMIT // 1048576} MB or empty")
    return max(loadable, key=lambda c: c[3]["rows"])


def pick_shard_restore_target(manifests, table):
    """(outdir, db, table, entry) for the first shard of a split table, else None.

    A single shard's row count proves nothing about the whole table, so this is only used
    for a smoke restore of the sharded layout: the load must succeed and the restored row
    count must equal that shard's manifest count. Completeness is proven by reconcile_counts.
    """
    for outdir, manifest in manifests:
        for db, info in manifest["databases"].items():
            for name, entry in info["tables"].items():
                if entry.get("table") == table and name != table:
                    return outdir, db, table, entry
    return None


def start_scratch(image):
    name = "dump-restore-" + secrets.token_hex(4)
    pw = secrets.token_urlsafe(16)
    p = sh(["docker", "run", "-d", "--rm", "--name", name,
            "--tmpfs", "/var/lib/mysql:rw,size=2g",
            "-e", f"MYSQL_ROOT_PASSWORD={pw}",
            "-e", "MYSQL_DATABASE=restore_check",
            "--memory", "3g", image])
    if p.returncode != 0:
        raise SystemExit(f"::error title=Cannot start scratch MySQL::{p.stderr.strip()[:400]}")
    # `mysqladmin ping` exits 0 even while the server is still unreachable (it reports the error
    # on stderr and returns success), so the readiness probe has to be a real query.
    probe = ["docker", "exec", name, "mysql", "-uroot", f"-p{pw}", "-N", "-B", "-e", "SELECT 1"]
    deadline = time.time() + 180
    while time.time() < deadline:
        if sh(probe).returncode == 0:
            return name, pw
        if sh(["docker", "inspect", "-f", "{{.State.Running}}", name]).stdout.strip() != "true":
            logs = sh(["docker", "logs", "--tail", "20", name])
            sh(["docker", "rm", "-f", name])
            raise SystemExit(f"::error title=Scratch MySQL exited early::"
                             f"{(logs.stdout + logs.stderr).strip()[-600:]}")
        time.sleep(3)
    sh(["docker", "rm", "-f", name])
    raise SystemExit("::error title=Scratch MySQL never became ready::gave up after 180s")


def restore_one(outdir, db, table, entry, container, pw, timeout, shard=False):
    """Load one dump file into the container. Returns (ok, detail)."""
    path = os.path.join(outdir, entry["file"])
    if not os.path.exists(path):
        return False, f"{path} is in the manifest but not on disk"
    expected = int(entry["rows"])
    what = f"first shard of {table}" if shard else table
    print(f"Restoring {what} ({entry['file']}): {expected} rows "
          f"({entry['bytes'] / 1048576:.1f} MB gz) into the scratch server")
    load = ["docker", "exec", "-i", container, "mysql", "-uroot", f"-p{pw}",
            "--default-character-set=utf8mb4", "restore_check"]
    started = time.time()
    proc = subprocess.Popen(load, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    try:
        with gzip.open(path, "rb") as src:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                proc.stdin.write(chunk)
        proc.stdin.close()
    except BrokenPipeError:
        pass                    # the server rejected a statement; its stderr says which
    try:
        proc.stdin = None       # closed by hand above, keep communicate() from flushing it
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        return False, f"the load was still running after {timeout}s"
    elapsed = time.time() - started
    if proc.returncode != 0:
        detail = (err or out).decode("utf-8", "replace").strip()
        return False, f"mysql exited {proc.returncode} after {elapsed:.0f}s: {detail[:800]}"
    print(f"  loaded in {elapsed:.1f}s")

    q = sh(["docker", "exec", container, "mysql", "-uroot", f"-p{pw}", "-N", "-B", "restore_check",
            "-e", f"SELECT COUNT(*) FROM `{table}`; "
                  f"SELECT COUNT(*) FROM information_schema.columns WHERE table_schema="
                  f"'restore_check' AND table_name='{table}';"])
    lines = [ln for ln in q.stdout.split("\n") if ln.strip()]
    if q.returncode != 0 or len(lines) < 2:
        return False, f"verify query failed: {(q.stderr or q.stdout).strip()[:400]}"
    got, got_cols = int(lines[0]), int(lines[1])
    want_cols = entry.get("columns")
    print(f"  restored {got} rows / {got_cols} columns; manifest says {expected} rows"
          + (f" / {want_cols} columns" if want_cols else ""))
    problems = []
    if got != expected:
        problems.append(f"{got} rows != {expected}")
    if want_cols and got_cols != want_cols:
        problems.append(f"{got_cols} columns != {want_cols}")
    if problems:
        return False, "; ".join(problems)
    if shard:
        print(f"RESTORE OK: {db}.{table} first shard — {got} rows match the shard's manifest count")
    else:
        print(f"RESTORE OK: {db}.{table} — {got} rows match the dump manifest exactly")
    return True, "ok"


def reconcile_counts(a, manifests, growth_pct=2.0, growth_rows=1000):
    """Compare every dumped table's manifest row count with the live server's COUNT(*).

    The check runs minutes-to-hours after the dump and these tables keep receiving inserts, so
    live > dump is normal. What it catches is the opposite failure: a dump that stopped early,
    where live is far larger than what was written. Hence the growth allowance — more than
    growth_pct percent (plus growth_rows) past the dumped count is an incomplete dump, not
    normal growth. A live count below the dumped count is impossible and always fails.
    """
    pw = os.environ.get(a.password_env or "", "")
    if not a.user or not pw:
        print(f"::error title=Missing credentials::{a.password_env or '(no --password-env given)'} "
              f"is empty, cannot reconcile against the source")
        return False
    try:
        import mysql.connector as mc
    except ImportError:
        print("::error title=mysql.connector missing::cannot reconcile against the source")
        return False

    bad = 0
    total = 0
    for db in sorted({db for _, m in manifests for db in m["databases"]}):
        # Shards of one table reconcile as a single table: their row counts add up.
        tables = {}
        for _, manifest in manifests:
            for name, entry in manifest["databases"].get(db, {}).get("tables", {}).items():
                table = entry.get("table", name)
                if table in tables:
                    tables[table] = dict(tables[table], rows=tables[table]["rows"] + entry["rows"])
                else:
                    tables[table] = entry
        conn = mc.connect(host=a.host, port=a.port, user=a.user, password=pw, database=db,
                          connection_timeout=20, use_pure=True)
        cur = conn.cursor()
        try:
            for table, entry in sorted(tables.items()):
                cur.execute(f"SELECT COUNT(*) FROM `{table}`")
                live = int(cur.fetchone()[0])
                want = int(entry["rows"])
                total += want
                allowance = int(want * growth_pct / 100) + growth_rows
                if live > want + allowance:
                    flag, note = "FAIL", f"+{live - want} rows beyond normal growth — dump is short"
                    bad += 1
                elif live < want:
                    flag, note = "FAIL", f"{want - live} dumped rows no longer exist on the source"
                    bad += 1
                else:
                    flag, note = "OK  ", f"+{live - want} rows since the dump" if live else ""
                print(f"  {flag} {db}.{table:<38} dump {want:>12}  source {live:>12}  {note}")
        finally:
            cur.close()
            conn.close()
    if bad:
        print(f"::error title=Row count mismatch::{bad} table(s) do not reconcile with the source "
              f"— the dump is incomplete or the source lost rows")
        return False
    print(f"COUNTS OK: all {total} dumped rows reconcile with the source")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", nargs="+", required=True,
                    help="directory (or directories) holding a dump manifest")
    ap.add_argument("--table", default=None, help="table to restore; default = largest loadable one")
    ap.add_argument("--image", default="mysql:8.0")
    ap.add_argument("--timeout", type=int, default=900, help="seconds allowed for the load")
    ap.add_argument("--shard-table", default=None,
                    help="smoke-restore the first shard of this split table when no single-file "
                         "table is loadable (completeness still comes from reconcile)")
    ap.add_argument("--host", default=None, help="source server, enables the per-table count check")
    ap.add_argument("--port", type=int, default=3306)
    ap.add_argument("--user", default=None)
    ap.add_argument("--password-env", default=None)
    a = ap.parse_args()

    manifests = load_manifests(a.outdir)
    is_shard = False
    try:
        outdir, db, table, entry = pick_restore_target(manifests, a.table)
    except SystemExit as e:
        # A dump of nothing but one split table (e.g. a single giant table) has no single-file
        # table to restore; with --shard-table, smoke-restore its first shard instead. That
        # proves the shard layout loads and matches its own manifest count — completeness of the
        # whole table still comes from reconcile_counts below.
        if not a.shard_table:
            raise
        target = pick_shard_restore_target(manifests, a.shard_table)
        if not target:
            raise
        print(f"No single-file table to restore ({e}); "
              f"smoke-restoring the first shard of {a.shard_table} instead")
        outdir, db, table, entry = target
        is_shard = True

    container, pw = start_scratch(a.image)
    try:
        ok, detail = restore_one(outdir, db, table, entry, container, pw, a.timeout,
                                  shard=is_shard)
    finally:
        sh(["docker", "rm", "-f", container])
    if not ok:
        print(f"::error title=Restore failed::{db}.{table}: {detail}")
        return 1
    if not a.host:
        return 0
    return 0 if reconcile_counts(a, manifests) else 1


if __name__ == "__main__":
    sys.exit(main())
