"""A Last-Write-Wins row must cost one changelog row, not one per save.

Why this exists
---------------
``favcreators/docs/api/sync_log.php::sync_log_write`` appended a full row body to
``sync_changelog`` on every save. ``user_lists`` carries the whole creator blob
(~175 KB for user 2), so a client that re-saved every ~26 s wrote ~24 MB/hour for
one user, and the unsynced backlog reached 140 MB — more than a daily export can
drain inside the host's memory_limit.

Under LWW only the newest version of a row is ever applied: ``db_sync_apply.php``
compares ``sync_version`` and discards anything older. So every earlier *unsynced*
version is dead weight, and the writer now deletes it before inserting the new one.

These tests execute the real PHP function, then run the statements it emitted
against a stdlib SQLite database. The SQL is the function's own — no paraphrase —
so the DELETE predicate is evaluated for real rather than pattern-matched.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
API = REPO_ROOT / "favcreators" / "docs" / "api"
SYNC_LOG = API / "sync_log.php"
SYNC_CONFIG = REPO_ROOT / "scripts" / "sync" / "sync_config.php"
PHP = os.environ.get("PHP_BINARY") or shutil.which("php")

ORIGIN = "findtorontoevents.ca"
ROW_KEY = "user_id=2"

SCHEMA = """
CREATE TABLE sync_changelog (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT NOT NULL,
    operation TEXT NOT NULL,
    row_key TEXT NOT NULL,
    row_data TEXT,
    user_email TEXT,
    origin_site TEXT NOT NULL,
    sync_version INTEGER NOT NULL DEFAULT 1,
    changed_at TEXT NOT NULL,
    synced_to TEXT
)
"""

# Only mysqli's shape is stubbed; the SQL is whatever sync_log_write() builds.
DRIVER = r"""<?php
require_once __SYNC_LOG__;

class StubConn {
    public $sql = array();
    function real_escape_string($s) { return str_replace("'", "''", (string) $s); }
    function query($sql) {
        $this->sql[] = preg_replace('/\s+/', ' ', trim($sql));
        return true;
    }
}

$conn = new StubConn();
$origin = __ORIGIN__;

foreach (json_decode($argv[1], true) as $call) {
    sync_log_write(
        $conn,
        $call['table'],
        $call['op'],
        array('user_id' => 2),
        $call['row'],
        'zerounderscore@gmail.com',
        $origin
    );
}

echo json_encode($conn->sql);
"""


def _php_str(value):
    return "'" + str(value).replace("\\", "/").replace("'", "\\'") + "'"


def _emitted_sql(calls, origin=ORIGIN):
    """Run the real sync_log_write() per call; return every statement it issued."""
    assert PHP, "PHP CLI is required; set PHP_BINARY if it is not on PATH"
    script = DRIVER.replace("__SYNC_LOG__", _php_str(SYNC_LOG)).replace("__ORIGIN__", _php_str(origin))
    with tempfile.TemporaryDirectory() as tmp:
        # A file, not `php -r`: the driver needs no shell quoting and `-r` rejects `<?php`.
        driver = Path(tmp) / "coalesce_driver.php"
        driver.write_text(script, encoding="utf-8")
        proc = subprocess.run(
            [PHP, str(driver), json.dumps(calls)],
            capture_output=True,
            text=True,
            timeout=60,
        )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def _apply(calls, origin=ORIGIN, seed=()):
    """Execute the emitted statements in a fresh SQLite db; return the surviving rows."""
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    for row in seed:
        db.execute(
            "INSERT INTO sync_changelog (table_name, operation, row_key, row_data, user_email,"
            " origin_site, sync_version, changed_at, synced_to)"
            " VALUES (?, 'UPDATE', ?, ?, '', ?, ?, '2026-12-24 00:00:00', ?)",
            (row["table"], row["row_key"], row["row"], row["origin"], row["sync_version"], row["synced_to"]),
        )
    sql = _emitted_sql(calls, origin=origin)
    for statement in sql:
        db.execute(statement)
    rows = [dict(r) for r in db.execute("SELECT * FROM sync_changelog ORDER BY id")]
    db.close()
    return rows, sql


def _save(sv, blob, table="user_lists"):
    return {"table": table, "op": "UPDATE", "row": {"user_id": 2, "creators": blob, "sync_version": sv}}


def test_a_second_save_replaces_the_unsynced_row_instead_of_appending():
    rows, _ = _apply([_save(846, "v846"), _save(847, "v847")])

    assert len(rows) == 1, rows
    assert rows[0]["sync_version"] == 847
    assert json.loads(rows[0]["row_data"])["creators"] == "v847"


def test_the_superseded_row_is_deleted_before_the_new_one_is_inserted():
    _, sql = _apply([_save(846, "v846"), _save(847, "v847")])
    statements = [s for s in sql if "sync_changelog" in s]

    assert statements[-1].startswith("INSERT INTO sync_changelog"), statements[-1]
    # The second call deletes before it inserts, and bounds the delete at its own version.
    second_delete = [s for s in statements if s.startswith("DELETE")][-1]
    assert "sync_version <= 847" in second_delete, second_delete
    assert "'%s'" % ROW_KEY in second_delete, second_delete
    assert statements.index(second_delete) < statements.index(statements[-1])


def test_a_row_already_sent_to_the_other_site_is_kept():
    """synced_to non-empty means a destination applied it; only db_sync_prune.php may drop it."""
    rows, _ = _apply(
        [_save(847, "v847")],
        seed=[{"table": "user_lists", "row_key": ROW_KEY, "row": "v846", "origin": ORIGIN,
               "sync_version": 846, "synced_to": '["torontoevent.net"]'}],
    )

    assert [(r["sync_version"], r["synced_to"]) for r in rows] == [
        (846, '["torontoevent.net"]'),
        (847, None),
    ]


def test_a_union_table_is_not_coalesced():
    """user_saved_events is UNION_DEL: both rows must survive, they merge, they do not overwrite."""
    rows, sql = _apply([_save(1, "e1", table="user_saved_events"),
                        _save(2, "e2", table="user_saved_events")])

    assert [r["sync_version"] for r in rows] == [1, 2]
    assert not [s for s in sql if s.startswith("DELETE")], sql


def test_an_older_version_cannot_delete_a_newer_row():
    rows, _ = _apply([_save(900, "v900"), _save(847, "v847")])

    assert sorted(r["sync_version"] for r in rows) == [847, 900]


def test_another_origin_is_never_deleted():
    rows, sql = _apply([_save(847, "v847")], origin="torontoevent.net",
                       seed=[{"table": "user_lists", "row_key": ROW_KEY, "row": "v846",
                              "origin": ORIGIN, "sync_version": 846, "synced_to": None}])

    assert len(rows) == 2, rows
    assert "'torontoevent.net'" in [s for s in sql if s.startswith("DELETE")][0]


def test_the_lww_whitelist_matches_sync_config():
    """A table promoted to LWW upstream must be coalesced here, or the backlog returns silently."""
    src = SYNC_CONFIG.read_text(encoding="utf-8", errors="replace")
    start = src.index("function sync_get_merge_strategies()")
    body = src[start:src.index(");", start)]
    upstream = set(re.findall(r"'([a-z_0-9]+)'\s*=>\s*'LWW'", body))
    assert len(upstream) >= 8, "sync_get_merge_strategies() parse broke: %r" % sorted(upstream)

    deployed_src = SYNC_LOG.read_text(encoding="utf-8", errors="replace")
    deployed = set(re.findall(
        r"'([a-z_0-9]+)'",
        deployed_src.split("function _sync_log_lww_tables()")[1].split(");")[0],
    ))
    assert deployed == upstream, (
        "sync_log.php::_sync_log_lww_tables() is out of step with sync_config.php: "
        "missing %s, extra %s" % (sorted(upstream - deployed), sorted(deployed - upstream))
    )
