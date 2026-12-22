#!/usr/bin/env python3
"""Dump MySQL databases to gzipped SQL using mysql.connector — no mysqldump binary needed.

Needed because the GoDaddy cPanel host has no mysqldump on our side and GitHub-hosted
runners cannot be whitelisted in cPanel Remote MySQL (their IPs rotate). The gx10
self-hosted runner has a static public IP that is already allowed.

Credentials resolution order, per database:
  1. $GODADDY_DB_USER / $GODADDY_DB_PASSWORD          (repository secret, preferred)
  2. <creds-file> block "GODADDY DATABASE for <dbname>" with user:/pw: lines
     (default ~/dbpasses.txt — the self-hosted runner's own credential file)
  3. $DB_PASSWORDS_JSON  {"db": "pw"} or {"db": ["user", "pw"]}

Usage:
  python tools/godaddy_db_dump.py --outdir /tmp/db_backups \
      --databases ejaguiar1_deals ejaguiar1_stocks ...
"""
import argparse
import gzip
import json
import os
import re
import sys
import time

try:
    import mysql.connector as mc
except ImportError:  # pragma: no cover
    print("::error::mysql.connector is required (python3 -m pip install mysql-connector-python)")
    sys.exit(2)

DEFAULT_HOST = "p3plzcpnl508313.prod.phx3.secureserver.net"   # GoDaddy cPanel server
DEFAULT_PORT = 3306
BATCH = 500


def parse_creds_file(path):
    """Return ({dbname: (user, password)}, default) from the 'GODADDY DATABASE for <db>' blocks.

    The file usually documents one GoDaddy block for a single database, while the same user
    (e.g. johndoe) holds privileges on all of them, so callers fall back to that first block
    for databases that are not named explicitly.
    """
    out = {}
    if not path or not os.path.exists(path):
        return out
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


def resolve(db, creds_file_map, passwords_json, default_creds=None):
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
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (bytes, bytearray)):
        return "0x" + v.hex() if v else "''"
    if isinstance(v, bool):
        return "1" if v else "0"
    s = str(v)
    s = s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "\\r")
    return "'" + s + "'"


def dump_db(db, host, port, user, password, outdir):
    """Write <outdir>/<db>.sql.gz. Returns (rows, bytes) or raises."""
    conn = mc.connect(host=host, port=port, user=user, password=password, database=db,
                      connection_timeout=20, use_pure=True, autocommit=True)
    cur = conn.cursor()
    path = os.path.join(outdir, f"{db}.sql.gz")
    total_rows = 0
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=6) as fh:
        fh.write(f"-- dump of `{db}` from {host}\n-- generated {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        fh.write("SET FOREIGN_KEY_CHECKS=0;\n\n")
        cur.execute("SHOW FULL TABLES")
        tables = [r[0] for r in cur.fetchall()]
        for t in tables:
            cur.execute(f"SHOW CREATE TABLE `{t}`")
            row = cur.fetchone()
            fh.write(f"\n-- table `{t}`\nDROP TABLE IF EXISTS `{t}`;\n{row[1]};\n\n")
            cur.execute(f"SELECT * FROM `{t}`")
            cols = [d[0] for d in cur.description]
            collist = ",".join(f"`{c}`" for c in cols)
            while True:
                rows = cur.fetchmany(BATCH)
                if not rows:
                    break
                vals = ",\n".join("(" + ",".join(sql_value(v) for v in r) + ")" for r in rows)
                fh.write(f"INSERT INTO `{t}` ({collist}) VALUES\n{vals};\n")
                total_rows += len(rows)
        fh.write("\nSET FOREIGN_KEY_CHECKS=1;\n")
    cur.close()
    conn.close()
    return total_rows, os.path.getsize(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--databases", nargs="+", required=True)
    ap.add_argument("--host", default=os.environ.get("GODADDY_DB_HOST", DEFAULT_HOST))
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--creds-file", default=os.path.expanduser("~/dbpasses.txt"))
    a = ap.parse_args()

    os.makedirs(a.outdir, exist_ok=True)
    file_map, file_default = parse_creds_file(a.creds_file)
    try:
        passwords_json = json.loads(os.environ.get("DB_PASSWORDS_JSON") or "{}")
    except Exception:
        passwords_json = {}

    ok, failed = [], []
    for db in a.databases:
        user, pw = resolve(db, file_map, passwords_json, file_default)
        if not user or not pw:
            print(f"::warning title=No credentials for {db}::skipping (add GODADDY_DB_PASSWORD or an entry in {a.creds_file})")
            failed.append(db)
            continue
        try:
            rows, size = dump_db(db, a.host, a.port, user, pw, a.outdir)
            print(f"  {db}: {rows} rows, {size/1024:.1f} KB -> {a.outdir}/{db}.sql.gz")
            ok.append(db)
        except Exception as e:  # noqa: BLE001
            print(f"::warning title=Dump failed for {db}::{type(e).__name__}: {str(e)[:160]}")
            failed.append(db)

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
