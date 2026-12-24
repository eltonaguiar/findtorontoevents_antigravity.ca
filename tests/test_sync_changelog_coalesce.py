"""A repeated save must cost one changelog row, not one per save.

Why this exists
---------------
``sync_log_write()`` appended a full row body on every save. ``user_lists`` carries
the whole creator list (~175 KB for user 2), so a tab re-saving every ~26 s wrote
~24 MB/hour for one user and the unsynced backlog on ``ejaguiar1_favcreators``
reached 1272 rows / 140 MB -- more than a daily export drains inside
``memory_limit``.

Only one version of a row can ever be applied (``db_sync_apply.php`` skips a
version that is not newer), so a pending entry nobody has exported yet can be
rewritten instead of duplicated. ``sync_log_write()`` now folds this origin's
newest never-exported entry for the same ``(table_name, row_key)``.

Guarding the guards
-------------------
The fold is only safe because of four conditions, and each one silently corrupts
or loses data if it regresses, with no error anywhere:

- another origin's queued row must not be folded (its body is that site's write);
- an entry already exported somewhere (``synced_to`` set) must not be rewritten,
  or a site ends up having applied a body that changed underneath it;
- a *lower* version must not fold a higher one, since apply would skip the lower
  version and the queued write would vanish;
- field-wise merged tables (``user_visit_days``: ``first_visit_at`` MIN) need every
  body, because a fold drops a value the merge still reads.

So the checks below are as much about the conditions as about the fold: the
static half names every guard at source level, and the executable half drives the
real function through each one.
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

# Only mysqli's response shape is stubbed. The SQL is whatever sync_log_write()
# builds, and $pending is the state MySQL would answer its SELECT with.
DRIVER = r"""<?php
require_once __SYNC_LOG__;

class StubResult {
    public $num_rows;
    public $row;
    function __construct($row) { $this->row = $row; $this->num_rows = $row === null ? 0 : 1; }
    function fetch_assoc() { return $this->row; }
}

class StubConn {
    public $sql = array();
    public $pending;
    function __construct($pending) { $this->pending = $pending; }
    function real_escape_string($s) { return str_replace("'", "''", (string) $s); }
    function query($sql) {
        $this->sql[] = preg_replace('/\s+/', ' ', trim($sql));
        $head = strtoupper(substr(ltrim($sql), 0, 6));
        // The folded row is rewritten in place, so it stays pending for the next
        // save -- exactly what MySQL answers while synced_to remains empty.
        if ($head === 'SELECT') {
            return new StubResult($this->pending);
        }
        return true;
    }
}

$pending = json_decode($argv[2], true);
$conn = new StubConn($pending);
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


def _source():
    return SYNC_LOG.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")


def _php_str(value):
    return "'" + str(value).replace("\\", "/").replace("'", "\\'") + "'"


def _emitted_sql(calls, origin=ORIGIN, pending=None):
    assert PHP, "PHP CLI is required; set PHP_BINARY if it is not on PATH"
    script = DRIVER.replace("__SYNC_LOG__", _php_str(SYNC_LOG)).replace("__ORIGIN__", _php_str(origin))
    with tempfile.TemporaryDirectory() as tmp:
        driver = Path(tmp) / "coalesce_driver.php"
        driver.write_text(script, encoding="utf-8")
        # A file, not `php -r`: no shell quoting, and `-r` rejects a leading `<?php`.
        proc = subprocess.run(
            [PHP, str(driver), json.dumps(calls), json.dumps(pending)],
            capture_output=True, text=True, timeout=60,
        )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def _apply(calls, origin=ORIGIN, seeded=()):
    """Run the real function, then execute the statements it emitted in SQLite.

    The function's lookup is answered by SQLite, not by a hand-fed row: the first
    emission is run to capture that SELECT, the SELECT executes against the seeded
    state, and the emission repeats with whatever the query actually returned. That
    keeps the origin and ``synced_to`` guards under test -- both live in the query,
    so a hand-fed answer would make those tests vacuous.
    """
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    for row in seeded:
        db.execute(
            "INSERT INTO sync_changelog (table_name, operation, row_key, row_data, user_email,"
            " origin_site, sync_version, changed_at, synced_to)"
            " VALUES (?, ?, ?, ?, '', ?, ?, '2026-12-24 00:00:00', ?)",
            (row["table"], row.get("operation", "UPDATE"), row["row_key"], row["row"],
             row["origin"], row["sync_version"], row["synced_to"]),
        )

    sql = _emitted_sql(calls, origin=origin)
    if sql and sql[0].startswith("SELECT"):
        found = db.execute(sql[0]).fetchone()
        if found is not None:
            sql = _emitted_sql(calls, origin=origin,
                               pending={"id": found["id"], "sync_version": found["sync_version"]})

    for statement in sql:
        db.execute(statement)
    rows = [dict(r) for r in db.execute("SELECT * FROM sync_changelog ORDER BY id")]
    db.close()
    return rows, sql


def _save(sv, blob, table="user_lists"):
    return {"table": table, "op": "UPDATE", "row": {"user_id": 2, "creators": blob, "sync_version": sv}}


def _unsynced(sv=846, table="user_lists", origin=ORIGIN, synced_to=None):
    return {"table": table, "row_key": ROW_KEY, "row": "v846", "origin": origin,
            "sync_version": sv, "synced_to": synced_to}


# ── source-level guards (run without a PHP runtime) ─────────────────────────────

def test_the_fold_precedes_the_insert():
    src = _source()
    body = src[src.index("function sync_log_write("):]
    insert = body.index('$sql = "INSERT INTO sync_changelog "')
    for guard in ("SELECT id, sync_version FROM sync_changelog",
                  'UPDATE sync_changelog SET'):
        assert body.index(guard) < insert, "%s must be decided before the INSERT" % guard


def test_the_fold_is_scoped_to_this_origin():
    """Another site's queued body is that site's write; folding it loses their change."""
    src = _source()
    select = src[src.index("SELECT id, sync_version FROM sync_changelog"):]
    select = select[:select.index(");")]
    assert "origin_site = '" in select and "$esc_origin" in select


def test_the_fold_never_touches_an_exported_entry():
    src = _source()
    select = src[src.index("SELECT id, sync_version FROM sync_changelog"):]
    select = select[:select.index(");")]
    assert "(synced_to IS NULL OR synced_to = '')" in select


def test_the_fold_refuses_a_lower_version():
    """A lower version would be skipped by apply, so folding it erases the queued write."""
    src = _source()
    assert "(int) $sv >= (int) $pending_row['sync_version']" in src


def test_every_field_merged_table_is_excluded():
    """Field-wise merge reads every body; a new AGGREGATE table must be excluded here too."""
    src = _source()
    start = src.index("$field_merged = array(")
    excluded = set(re.findall(r"'([a-z_0-9]+)'\s*=>\s*true",
                              src[start:src.index(");", start)]))

    conf = SYNC_CONFIG.read_text(encoding="utf-8", errors="replace")
    rules_at = conf.index("function sync_get_aggregate_rules()")
    aggregated = set(re.findall(r"'([a-z_0-9]+)'\s*=>\s*array",
                                conf[rules_at:conf.index("\n}", rules_at)]))

    assert aggregated, "sync_get_aggregate_rules() parse broke"
    assert excluded == aggregated, (
        "sync_log.php's field-merged exclusion is out of step with sync_get_aggregate_rules(): "
        "missing %s, extra %s" % (sorted(aggregated - excluded), sorted(excluded - aggregated))
    )


# ── executable behaviour (skips when no PHP runtime is available) ─────────────
# The gate workflow asserts `php --version` before running these, because a
# silent skip would leave the guards above unmeasured and the gate green.

requires_php = pytest.mark.skipif(PHP is None, reason="PHP CLI required")


@requires_php
def test_a_second_save_folds_into_one_row():
    rows, _ = _apply([_save(846, "v846"), _save(847, "v847")], seeded=[_unsynced(846)])

    assert len(rows) == 1, rows
    assert rows[0]["sync_version"] == 847
    assert json.loads(rows[0]["row_data"])["creators"] == "v847"


@requires_php
def test_neither_save_appends_a_second_body():
    rows, sql = _apply([_save(846, "v846"), _save(847, "v847")], seeded=[_unsynced(846)])

    assert not [s for s in sql if s.startswith("INSERT")], sql
    assert [r["sync_version"] for r in rows] == [847]


@requires_php
def test_an_exported_entry_is_not_folded():
    rows, _ = _apply([_save(847, "v847")], seeded=[_unsynced(846, synced_to='["torontoevent.net"]')])

    assert [(r["sync_version"], r["synced_to"]) for r in rows] == [
        (846, '["torontoevent.net"]'),
        (847, None),
    ]


@requires_php
def test_a_lower_version_does_not_fold_a_higher_one():
    rows, _ = _apply([_save(845, "v845")], seeded=[_unsynced(846)])

    assert sorted(r["sync_version"] for r in rows) == [845, 846]


@requires_php
def test_another_origins_entry_is_not_folded():
    # net writing its own copy of the row must not fold the .ca entry.
    rows, _ = _apply([_save(847, "v847")], origin="torontoevent.net", seeded=[_unsynced(846)])

    assert sorted(r["sync_version"] for r in rows) == [846, 847]


@requires_php
def test_a_field_merged_table_keeps_every_body():
    rows, sql = _apply([_save(1, "d1", table="user_visit_days"),
                        _save(2, "d2", table="user_visit_days")])

    assert [r["sync_version"] for r in rows] == [1, 2]
    assert not [s for s in sql if s.startswith("SELECT")], "no lookup at all for a field-merged table"


@requires_php
def test_a_union_del_table_folds_its_own_row_key():
    """user_saved_events is UNION_DEL: the row is identified by its key, so its own latest op wins."""
    rows, _ = _apply([_save(1, "e1", table="user_saved_events"),
                      _save(2, "e2", table="user_saved_events")],
                     seeded=[_unsynced(1, table="user_saved_events")])

    assert [(r["table_name"], r["sync_version"]) for r in rows] == [("user_saved_events", 2)]


@requires_php
def test_a_newer_delete_folds_over_a_pending_insert():
    """The fold rewrites the operation too: a delete must reach the destination, not be queued behind an insert."""
    pending = dict(_unsynced(846), operation="INSERT")
    rows, _ = _apply([{"table": "user_lists", "op": "DELETE",
                       "row": {"user_id": 2, "sync_version": 847}}], seeded=[pending])

    assert [(r["operation"], r["sync_version"]) for r in rows] == [("DELETE", 847)]
