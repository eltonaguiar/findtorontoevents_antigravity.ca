#!/usr/bin/env python3
"""db_passes_loader.py - parse the local DB credential notes file at RUNTIME.

SECRET HANDLING (non-negotiable)
-------------------------------
* Values are read only when a caller actually connects. Nothing here prints,
  logs, writes or returns a password in a human-readable form.
* ``--describe`` prints only ``database -> credential present (redacted)``.
* Errors are reduced to a class name; the raw exception text (which could
  echo a credential) is never surfaced.
* The loader accepts a path argument so tests can run against a temporary
  fixture file with FAKE values.

FILE FORMAT (structural summary only, as of 2026-12-03)
-------------------------------------------------------
``dbpasses.txt`` is a free-form notes file. The DB section is anchored by a
line mentioning ``mysql.50webs.com`` and ``database passwords``, followed by:

    1. the 10 database names, one per line
       (ejaguiar1_backtests, ejaguiar1_backups, ejaguiar1_deals,
        ejaguiar1_events, ejaguiar1_favcreators, ejaguiar1_memecoin,
        ejaguiar1_news, ejaguiar1_sportsbet, ejaguiar1_stocks,
        ejaguiar1_tvmoviestrailers)
    2. a ``db passwords on mysql.50webs.com`` marker
    3. exactly 10 single-token lowercase alphanumeric values

The values carry no database label, so their order is ambiguous. The loader
therefore:
  * anchors ``ejaguiar1_stocks`` / ``ejaguiar1_backtests`` against the
    already-verified environment credentials (``DB_PASS_STOCKS`` /
    ``DB_PASS_BACKTESTS``) by comparing in memory, and
  * only assigns the remaining values when the leftover values map 1:1 onto
    the leftover database names (otherwise it refuses to guess).

This module also parses an explicit block when one is present::

    database <name>
    host: mysql.50webs.com
    user: <name>
    password: <value>

Usage
-----
    python3 trading_scan/db_passes_loader.py --describe
    python3 trading_scan/db_passes_loader.py --describe --file /tmp/fixture.txt
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from typing import Dict, List, Optional

DEFAULT_PATH = "/home/eaguiar2015/dbpasses.txt"
DEFAULT_HOST = "mysql.50webs.com"
DEFAULT_PORT = 3306

DATABASES: List[str] = [
    "ejaguiar1_backtests",
    "ejaguiar1_backups",
    "ejaguiar1_deals",
    "ejaguiar1_events",
    "ejaguiar1_favcreators",
    "ejaguiar1_memecoin",
    "ejaguiar1_news",
    "ejaguiar1_sportsbet",
    "ejaguiar1_stocks",
    "ejaguiar1_tvmoviestrailers",
]

# Marker lines that start the DB credential region.
_ANCHOR_DB = re.compile(r"database\s+passwords", re.IGNORECASE)
_ANCHOR_HOST = re.compile(r"mysql\.50webs\.com", re.IGNORECASE)
_MARKER_DBPW = re.compile(r"\bdb\b.*\bpass", re.IGNORECASE)

# A bare credential value: single token, lowercase alphanumeric, no separators.
_VALUE = re.compile(r"^[a-z0-9]{6,64}$")
_NAME = re.compile(r"^ejaguiar1_[a-z0-9_]+$")

# Explicit block keys.
_KV = re.compile(r"^\s*(host|user|username|port|password|pass|pw|database|db)\s*[:=]\s*(.*)$",
                 re.IGNORECASE)

# Environment variables that are already verified for the two trading DBs.
_ENV_ANCHORS = {
    "ejaguiar1_stocks": "DB_PASS_STOCKS",
    "ejaguiar1_backtests": "DB_PASS_BACKTESTS",
}


def _err_class(exc: BaseException) -> str:
    """Reduce an exception to a class name - never its message."""
    return type(exc).__name__


def _read_lines(path: str) -> List[str]:
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read().splitlines()


def _explicit_blocks(lines: List[str]) -> Dict[str, Dict[str, str]]:
    """Parse explicit ``database <name>`` blocks (host/user/password lines)."""
    out: Dict[str, Dict[str, str]] = {}
    current: Optional[str] = None
    for line in lines:
        s = line.strip()
        m = _KV.match(s)
        if m:
            key, val = m.group(1).lower(), m.group(2).strip()
            if key in ("database", "db"):
                current = val if val in DATABASES else None
                if current:
                    out.setdefault(current, {})
                continue
            if current and val:
                if key in ("user", "username"):
                    out[current]["user"] = val
                elif key in ("password", "pass", "pw"):
                    out[current]["password"] = val
                elif key == "host":
                    out[current]["host"] = val
                elif key == "port":
                    out[current]["port"] = val
    return out


def _implicit_values(lines: List[str]) -> List[str]:
    """Collect the ordered values after the ``db passwords`` marker.

    Stops at the first line that is not a bare value (blank lines are skipped
    only after at least one value has been collected).
    """
    marker_idx: Optional[int] = None
    for i, line in enumerate(lines):
        if _MARKER_DBPW.search(line) and _ANCHOR_HOST.search(line):
            marker_idx = i
        elif _MARKER_DBPW.search(line) and marker_idx is None and "passwords" in line.lower():
            marker_idx = i
    if marker_idx is None:
        return []
    values: List[str] = []
    for line in lines[marker_idx + 1:]:
        s = line.strip()
        if not s:
            if values:
                break
            continue
        if _VALUE.match(s):
            values.append(s)
        else:
            break
    return values


def _map_values(values: List[str], databases: List[str]) -> Dict[str, str]:
    """Assign unlabeled values to databases without guessing.

    Only returns an assignment when:
      * the counts match exactly, and
      * the known env-anchored entries pin their values, and
      * the remaining values are all distinct, so the leftover mapping is a
        single 1:1 possibility.
    """
    if not values or len(values) != len(databases):
        return {}
    mapped: Dict[str, str] = {}
    used: Dict[int, str] = {}
    for db, env_name in _ENV_ANCHORS.items():
        known = (os.environ.get(env_name) or "").strip()
        if not known or db not in databases:
            return {}
        hits = [i for i, v in enumerate(values) if v == known]
        if len(hits) != 1:
            return {}
        mapped[db] = values[hits[0]]
        used[hits[0]] = db
    remaining_dbs = [d for d in databases if d not in mapped]
    remaining_idx = [i for i in range(len(values)) if i not in used]
    remaining_vals = [values[i] for i in remaining_idx]
    if len(remaining_dbs) != len(remaining_vals):
        return {}
    if len(set(remaining_vals)) != len(remaining_vals):
        return {}
    for db, val in zip(remaining_dbs, remaining_vals):
        mapped[db] = val
    return mapped


def load_creds(path: str = DEFAULT_PATH) -> Dict[str, Dict[str, object]]:
    """Return ``{database: {host, user, password, port}}`` - never printed.

    ``password`` is ``None`` when the file does not provide an unambiguous
    credential for that database. Raises FileNotFoundError if ``path`` is
    missing; any other error is re-raised with only the class name exposed.
    """
    try:
        lines = _read_lines(path)
    except FileNotFoundError:
        raise
    except Exception as exc:  # noqa: BLE001 - never surface the raw message
        raise RuntimeError(f"credential file unreadable: {_err_class(exc)}") from None

    explicit = _explicit_blocks(lines)

    # Database names listed in the file, in order of appearance.
    listed = [d for d in DATABASES if any(d == line.strip() for line in lines)]
    implicit_values = _implicit_values(lines)
    implicit = _map_values(implicit_values, listed)

    out: Dict[str, Dict[str, object]] = {}
    for db in DATABASES:
        host = DEFAULT_HOST
        user = db
        port = DEFAULT_PORT
        password: Optional[str] = None
        block = explicit.get(db, {})
        if block.get("host"):
            host = block["host"]
        if block.get("user"):
            user = block["user"]
        if block.get("port"):
            try:
                port = int(block["port"])
            except ValueError:
                port = DEFAULT_PORT
        if block.get("password"):
            password = block["password"]
        elif db in implicit:
            password = implicit[db]
        out[db] = {"host": host, "user": user, "password": password, "port": port}
    return out


def all_secret_values(path: str = DEFAULT_PATH) -> List[str]:
    """Every credential value found in the file, for leak-checking only.

    Never print this list. Used by ``--leak-check`` to assert that no report
    or script contains a literal value.
    """
    lines = _read_lines(path)
    values = list(_implicit_values(lines))
    for block in _explicit_blocks(lines).values():
        if block.get("password"):
            values.append(block["password"])
    return sorted(set(values))


def describe(path: str = DEFAULT_PATH) -> List[str]:
    """Return one ``database -> credential present (redacted)`` line per DB."""
    try:
        creds = load_creds(path)
    except FileNotFoundError:
        return [f"credential file not found: {path}"]
    except RuntimeError as exc:
        return [str(exc)]
    lines: List[str] = []
    for db in DATABASES:
        present = "credential present (redacted)" if creds[db].get("password") else "no credential"
        lines.append(f"{db} -> {present}")
    return lines


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="DB credential loader (values never printed)")
    ap.add_argument("--describe", action="store_true",
                    help="print only 'database -> credential present (redacted)'")
    ap.add_argument("--file", default=DEFAULT_PATH, help="credential notes file")
    args = ap.parse_args(argv)
    if not args.describe:
        ap.print_help()
        return 2
    for line in describe(args.file):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
