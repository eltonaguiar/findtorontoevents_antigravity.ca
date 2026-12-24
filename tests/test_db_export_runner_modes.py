"""The export runner's table modes, and the client that consumes them (2026-12-24).

Why this file exists
--------------------
``db-sync-to-mirror`` asked every database for ``list_tables=1`` and then for one
``table=`` at a time, but ``scripts/db_export_runner.php`` implemented neither: it
ignored both parameters and answered every request with the whole gzipped,
base64-encoded database. So the "list" call *was* the dump, and one database had
to fit inside a single PHP response - which is what ``ejaguiar1_stocks`` cannot
do. Run 51578287291 (2026-12-24 11:46Z) exported 6 of 8 and lost ``_stocks`` and
``_tvmoviestrailers`` with ``HTTP Error 500`` on all three attempts.

The runner now answers three modes on the same URL:

  ``db=__ping__``                   health check (unchanged)
  ``db=<db>&list_tables=1``         ``dumps[<db>] = [{"name": <table>}, ...]``
  ``db=<db>&table=<table>``         ``dumps["<db>.<table>"] = base64(gzip(sql))``
  ``db=<db>``                       the whole database (legacy, unsupported by the
                                    client for anything but a 2 GB-capable host)

Two things these tests pin, because both failures are silent:

  * the runner really returns names for a list request and one table for a table
    request - a deployment that keeps answering the list with a whole database
    puts the sync straight back on the per-request ceiling;
  * the client never accepts a whole-database payload in answer to a table
    request. It used to fall back to ``dumps[dbname]``, which would write every
    table of the database under that one table's name and duplicate all of them
    on import.

The PHP is executed against a stubbed ``mysql_*`` extension - the host's own PHP
is 5.2 and the runner must stay compatible with it, so nothing here uses short
array syntax, closures or ``??``.
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import os
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

from tests.test_db_sync_export_budget import TABLES, _Resp, _dump_dir, _export_code

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNNER = REPO_ROOT / "scripts" / "db_export_runner.php"

# A minimal mysql_* stand-in. Two databases, one of them two tables wide, so a
# listing, a table dump and a "this table does not exist" error are all reachable.
STUB_HARNESS = r"""<?php
$__db = array(
    'ejaguiar1_deals' => array(
        'deals'  => array(array('id', 'title'), array(array('1', 'a'), array('2', 'b'))),
        'offers' => array(array('id'), array(array('9'))),
    ),
    'ejaguiar1_stocks' => array(
        'quotes' => array(array('id'), array(array('1'))),
    ),
);
class FakeResult { public $rows; public $cols; public $i = 0; }
function mysql_connect($host, $user, $pass) { return (object) array('db' => null); }
function mysql_select_db($db, $link) {
    global $__db;
    if (!isset($__db[$db])) { return false; }
    $link->db = $db;
    return true;
}
function mysql_error($link = null) { return 'stub error'; }
function mysql_close($link) { return true; }
function _mk($rows) { $r = new FakeResult(); $r->rows = $rows; $r->cols = array(); return $r; }
// A result with real column names, the way mysql_query reports them: MySQL puts the
// names in the result's metadata, not in a first data row, and the runner reads them
// with mysql_field_name. Returning them as data would make the runner read the header
// as if it were the table's own size row.
function _mkc($cols, $rows) { $r = _mk($rows); $r->cols = $cols; return $r; }
function mysql_query($sql, $link = null) {
    global $__db;
    $db = $link->db;
    if ($sql === 'SHOW TABLES') {
        $rows = array();
        foreach (array_keys($__db[$db]) as $t) { $rows[] = array($t); }
        return _mk($rows);
    }
    if (preg_match('/^SHOW CREATE TABLE `(.+)`$/', $sql, $m)) {
        if (!isset($__db[$db][$m[1]])) { return false; }
        return _mk(array(array($m[1], 'CREATE TABLE `' . $m[1] . '` (id int)')));
    }
    if (preg_match('/^SELECT \* FROM `(.+)`$/', $sql, $m)) {
        if (!isset($__db[$db][$m[1]])) { return false; }
        return _mk($__db[$db][$m[1]][1]);
    }
    // SHOW TABLE STATUS answers one row whose columns are located BY NAME by the
    // runner, so they are deliberately out of the order MySQL documents. `quotes` is
    // the oversized one: 76,123,456 estimated rows in 4,608 MB (3.5 GiB of data + 1 GiB
    // of index), the shape of at_local_picks on the live host. Its dump below still
    // works, because the point of the refusal is that the dump is never asked for.
    if (preg_match('#^SHOW TABLE STATUS LIKE \'(.+)\'$#', $sql, $m)) {
        if (!isset($__db[$db][$m[1]])) { return _mk(array()); }
        $huge = ($m[1] === 'quotes');
        return _mkc(
            array('Name', 'Rows', 'Index_length', 'Data_length', 'Engine'),
            array(array($m[1], $huge ? '76123456' : '2',
                        $huge ? '1073741824' : '0',
                        $huge ? '3758096384' : '1024',
                        'InnoDB')));
    }
    return false;
}
function mysql_unbuffered_query($sql, $link = null) { return mysql_query($sql, $link); }
function mysql_fetch_row($res) {
    if (!is_object($res)) { return false; }
    if ($res->i >= count($res->rows)) { return false; }
    return $res->rows[$res->i++];
}
function mysql_num_fields($res) {
    if ($res->cols) { return count($res->cols); }
    return isset($res->rows[0]) ? count($res->rows[0]) : 0;
}
function mysql_field_name($res, $i) { return $res->cols[$i]; }
function mysql_free_result($res) { return true; }
function mysql_real_escape_string($s, $link = null) { return addslashes($s); }

parse_str($argv[1], $_GET);
$src = file_get_contents(getenv('RUNNER'));
$src = str_replace('EXPORT_TOKEN_PLACEHOLDER', 'test-token', $src);
$tmp = tempnam(sys_get_temp_dir(), 'runner_') . '.php';
file_put_contents($tmp, $src);
include $tmp;
unlink($tmp);
"""


def _run_runner(query: str) -> dict:
    """Execute the real runner for one query string and return its JSON body."""
    php = shutil.which("php")
    if php is None:
        pytest.skip("no php binary on this runner")
    fd, harness = tempfile.mkstemp(suffix=".php")
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(STUB_HARNESS)
        proc = subprocess.run(
            [php, harness, query],
            capture_output=True,
            text=True,
            env={"RUNNER": str(RUNNER), "PATH": os.environ.get("PATH", "/usr/bin:/bin")},
            cwd=str(RUNNER.parent.parent),
            timeout=60,
        )
    finally:
        os.unlink(harness)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    body = proc.stdout.strip()
    assert body.startswith("{"), body
    return json.loads(body)


def test_list_mode_returns_names_and_no_payload():
    """A list request must be a listing: names only, no base64 in the body."""
    body = _run_runner("token=test-token&db=ejaguiar1_deals&list_tables=1")
    assert body["errors"] == [], body
    entries = body["dumps"]["ejaguiar1_deals"]
    assert [e["name"] for e in entries] == ["deals", "offers"], entries
    assert all(isinstance(e, dict) for e in entries), entries


def test_table_mode_dumps_one_table_under_a_dotted_key():
    """One table per response, keyed ``<db>.<table>`` - the client's reassembly key."""
    body = _run_runner("token=test-token&db=ejaguiar1_deals&table=offers")
    assert body["errors"] == [], body
    assert list(body["dumps"]) == ["ejaguiar1_deals.offers"], body["dumps"]
    sql = gzip.decompress(base64.b64decode(body["dumps"]["ejaguiar1_deals.offers"]))
    assert b"CREATE TABLE `offers`" in sql, sql
    assert b"CREATE TABLE `deals`" not in sql, "a table request returned the whole database"


def test_table_mode_reports_a_missing_table_instead_of_an_empty_dump():
    """An empty dump would be imported and rewrite the mirror's schema."""
    body = _run_runner("token=test-token&db=ejaguiar1_deals&table=nosuch")
    assert body["dumps"] == {}, body
    assert any("nosuch" in e for e in body["errors"]), body


def test_list_mode_exposes_the_second_database():
    body = _run_runner("token=test-token&db=ejaguiar1_stocks&list_tables=1")
    assert [e["name"] for e in body["dumps"]["ejaguiar1_stocks"]] == ["quotes"], body


def test_an_oversized_table_is_refused_before_any_dump():
    """A table whose dump cannot fit one request must not be dumped at all.

    Run 51650070462: `at_local_picks` held a PHP child past the host's FastCGI timeout,
    the vhost answered 500 to every PHP request for seven minutes, and the client
    re-sent the same table in each retry pass. The size is read from the catalogue and
    the table is refused, so the refusal costs one cheap query instead of the stall.
    """
    body = _run_runner("token=test-token&db=ejaguiar1_stocks&table=quotes")
    assert body["dumps"] == {}, body
    assert len(body["errors"]) == 1, body
    assert "too large for one request" in body["errors"][0], body
    assert "4608 MB" in body["errors"][0], body
    assert "76123456 rows" in body["errors"][0], body
    assert "ejaguiar1_stocks.quotes" in body["errors"][0], body


def test_a_table_under_the_limit_is_still_dumped():
    """The guard must not refuse the ordinary case: 1 KB of data is served as before."""
    body = _run_runner("token=test-token&db=ejaguiar1_deals&table=deals")
    assert body["errors"] == [], body
    sql = gzip.decompress(base64.b64decode(body["dumps"]["ejaguiar1_deals.deals"]))
    assert b"CREATE TABLE `deals`" in sql, sql


def test_a_bad_token_is_403_and_leaks_nothing():
    body = _run_runner("token=wrong&db=ejaguiar1_deals&list_tables=1")
    assert body == {"error": "Forbidden"}, body


def test_ping_still_answers_before_any_database_work():
    body = _run_runner("token=test-token&db=__ping__")
    assert body.get("ping") is True, body


def test_client_never_accepts_a_whole_database_in_answer_to_a_table_request(tmp_path, monkeypatch):
    """``dumps[dbname]`` is not an answer to ``table=``: using it duplicates the database."""
    calls: list[str] = []

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        db = q["db"][0]
        table = q.get("table", ["<list>"])[0]
        calls.append(table)
        if table == "<list>":
            payload = {"dumps": {db: [{"name": t} for t in TABLES[db]]}, "errors": []}
        else:
            # The 2026-12-22 runner's answer to any request: the whole database.
            whole = b"".join(f"INSERT INTO {t} VALUES (1);\n".encode() for t in TABLES[db])
            payload = {"dumps": {db: base64.b64encode(gzip.compress(whole)).decode()}}
        return _Resp(json.dumps(payload).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "fake-token")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "db_sync").mkdir()
    code = _export_code().replace("/tmp/db_sync", _dump_dir(tmp_path))
    out = io.StringIO()
    exit_code = 0
    import contextlib
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(code, "export_step", "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        exit_code = exc.code
    text = out.getvalue()
    assert exit_code == 1, text
    assert "not in response" in text, text
    assert not list((tmp_path / "db_sync").glob("*.b64gz")), (
        "a whole-database payload was written under a table's name: " + str(sorted(p.name for p in (tmp_path / "db_sync").glob("*")))
    )
    assert "ejaguiar1_deals" in text, text


def test_the_client_reports_a_runner_refusal_instead_of_retrying_it(tmp_path, monkeypatch):
    """A 200 with `errors` and no dump is a refusal, not a transport fault.

    The runner says why in `errors`; without surfacing that, the client reported a bare
    "not in response", re-sent the same oversized table in every pass, and every attempt
    re-armed the FastCGI stall (run 51650070462: nine attempts at one 4.5 GB table while
    the vhost answered 500 to every PHP request). So the refusal must be reported once,
    never retried, and must not fail the run either: the table is a declared limit, not a
    defect the next run could fix.
    """
    calls: list[str] = []
    oversized = TABLES["ejaguiar1_stocks"][0]

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if "db" not in q:
            # The site-health probe: this fake host is up.
            return _Resp(b"true")
        db = q["db"][0]
        table = q.get("table", ["<list>"])[0]
        calls.append(table)
        if table == "<list>":
            payload = {"dumps": {db: [{"name": t} for t in TABLES[db]]}, "errors": []}
        elif table == oversized:
            payload = {"status": "partial", "exported": [], "dumps": {}, "errors": [
                f"{db}.{table}: table too large for one request: 4608 MB (~76123456 rows) "
                f"against the 256 MB per-request limit (EXPORT_MAX_TABLE_BYTES)"]}
        else:
            body = f"INSERT INTO {table} VALUES (1);\n".encode()
            payload = {"dumps": {db + "." + table: base64.b64encode(gzip.compress(body)).decode()}}
        return _Resp(json.dumps(payload).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "fake-token")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "db_sync").mkdir()
    out = io.StringIO()
    import contextlib
    with contextlib.redirect_stdout(out):
        try:
            exec(compile(_export_code().replace("/tmp/db_sync", _dump_dir(tmp_path)),
                         "export_step", "exec"), {"__name__": "__main__"})
        except SystemExit as exc:
            assert exc.code == 0, out.getvalue()
    text = out.getvalue()
    assert "runner refused" in text, text
    assert "too large for one request" in text, text
    assert "declined by the runner" in text, text
    assert calls.count(oversized) == 1, (
        "an oversized table was re-sent: a runner refusal must be final, not retryable: "
        + str(calls))
    # The refused table must not cost the run its verdict: it is a declared limit, so the
    # status step must see every database exported and the table listed as declined.
    status = json.loads((tmp_path / "db_sync_status.json").read_text())
    assert status["exported"] == status["total"], status
    assert status["errors"] == [], status
    assert any(oversized in d for d in status["declined"]), status


def test_the_deployed_runner_is_the_one_the_tests_exercise():
    """A workflow pointing at a different file would test nothing."""
    workflow = (REPO_ROOT / ".github" / "workflows" / "db-sync-to-mirror.yml").read_text(encoding="utf-8")
    assert "scripts/db_export_runner.php" in workflow
    assert RUNNER.exists()
    source = RUNNER.read_text(encoding="utf-8")
    for param in ("list_tables", "table"):
        assert f"$_GET['{param}']" in source or f"$_GET[\"{param}\"]" in source, param
    assert "_export_one_table" in source and "_export_table_names" in source
