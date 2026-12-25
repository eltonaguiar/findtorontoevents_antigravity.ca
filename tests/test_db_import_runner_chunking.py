"""Chunked, table-aligned import for ``scripts/db_import_runner.php`` and its workflow loop.

Why this exists
-----------------
Run 51754598012 (2026-12-25 08:22Z, the first live run after PR #2758 repaired the Import
step's IndentationError) exported 8/8 databases and imported 6 of 7:
``ejaguiar1_stocks`` (366 MB ``.b64gz`` -> 1.67 GB of SQL) outlived the 300 s per-request
timeout on all three attempts::

    Importing ***_stocks (366601.3 KB)...
      Attempt 1 for ***_stocks failed: The read operation timed out
      Attempt 2 for ***_stocks failed: The read operation timed out
      Attempt 3 for ***_stocks failed: HTTP Error 503: Service Unavailable

The same database imported in 90 s when its SQL was 385 MB (run 51650070462), so the dump
outgrew the request budget. The runner now accepts ``?offset=<byte offset in the SQL stream>``
and ``?chunk_bytes=<budget>`` in file mode: it streams to that offset, then writes WHOLE
tables until the budget is spent and stops on the next ``DROP TABLE IF EXISTS`` line, answering
``next_offset`` and ``done``. The workflow loops until ``done`` and only then counts the
database as imported.

These tests execute the real PHP runner (when a ``php`` binary is present) and the real
workflow heredoc against a scripted endpoint.
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import urllib.request
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
RUNNER = REPO_ROOT / "scripts" / "db_import_runner.php"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "db-sync-to-mirror.yml"
PHP = os.environ.get("PHP_BINARY") or shutil.which("php")
IMPORT_STEP = "Import databases into torontoevent.net"

HEADER = ("-- db_mirror_export of `db1`\n-- Generated: 2026-12-25\n\n"
          "SET FOREIGN_KEY_CHECKS=0;\n\n")
TABLE_A = ("DROP TABLE IF EXISTS `a`;\nCREATE TABLE `a` (`id` int);\n"
            "INSERT INTO `a` (`id`) VALUES\n(1),\n(2);\n\n")
TABLE_B = ("DROP TABLE IF EXISTS `b`;\nCREATE TABLE `b` (`id` int);\n"
            "INSERT INTO `b` (`id`) VALUES\n(3);\n\n")
TABLE_C = ("DROP TABLE IF EXISTS `c`;\nCREATE TABLE `c` (`id` int);\n"
            "INSERT INTO `c` (`id`) VALUES\n(4);\n\n")
FULL_SQL = HEADER + TABLE_A + TABLE_B + TABLE_C + "\nSET FOREIGN_KEY_CHECKS=1;\n"


def _step(workflow: dict, name: str) -> dict:
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            if step.get("name") == name:
                return step
    raise AssertionError(f"step {name!r} is missing from {WORKFLOW.name}")


def _import_heredoc() -> str:
    run = _step(yaml.safe_load(WORKFLOW.read_text(encoding="utf-8")), IMPORT_STEP)["run"]
    marker = "python3 - <<'PYEOF'"
    start = run.index(marker) + len(marker)
    end = run.index("PYEOF", start)
    return textwrap.dedent(run[start:end].strip("\n"))


# -- source contracts ---------------------------------------------------------

def test_the_runner_reads_offset_and_chunk_bytes_and_answers_them():
    src = RUNNER.read_text(encoding="utf-8")
    assert "isset($_GET['offset'])" in src
    assert "isset($_GET['chunk_bytes'])" in src
    assert "'next_offset'" in src and "'done'" in src
    # The chunk boundary must be a table boundary, never inside a table.
    assert "DROP TABLE IF EXISTS `" in src
    assert "$chunk_done = false;" in src


def test_the_workflow_loops_until_done_and_counts_the_database_only_then():
    body = _import_heredoc()
    assert "offset=" in body and "chunk_bytes=" in body
    assert "next_offset" in body and "done" in body
    assert "IMPORT_CHUNK_BYTES" in body
    # A failed chunk must not be recorded as success.
    assert "if result is None:" in body
    assert "if result.get('status') != 'ok':" in body


# -- runtime: the PHP runner itself --------------------------------------------

@pytest.fixture()
def deployed(tmp_path: Path):
    """A docroot with the token-substituted runner + a fake `mysql` CLI that captures SQL."""
    if PHP is None:
        pytest.skip("no php binary on PATH (set PHP_BINARY or run under WSL)")
    root = tmp_path / "site"
    (root / "_sync_dumps").mkdir(parents=True)
    (root / "bin").mkdir()
    captured = root / "captured"
    captured.mkdir()
    fake_mysql = root / "bin" / "mysql"
    fake_mysql.write_text(
        "#!/bin/bash\ncat > " + str(captured / "last.sql") + "\nexit 0\n",
        encoding="utf-8")
    fake_mysql.chmod(0o755)
    runner = root / "runner.php"
    text = RUNNER.read_text(encoding="utf-8").replace(
        "IMPORT_NONCE_PLACEHOLDER", "testtoken")
    runner.write_text(text, encoding="utf-8")
    body = root / "body.json"
    body.write_text('{"user":"u","pass":"p"}', encoding="utf-8")
    wrapper = root / "run.php"
    wrapper.write_text(
        "<?php\n"
        "$_GET = json_decode($argv[1], true);\n"
        "$_SERVER['REQUEST_METHOD'] = 'POST';\n"
        "$_SERVER['HTTP_X_DB_NONCE'] = 'testtoken';\n"
        "include " + repr(str(runner)).replace("'", "'") + ";\n",
        encoding="utf-8")
    # Feed the POST body from a file (the CLI has no php://input).
    runner.write_text(text.replace(
        "file_get_contents('php://input')", "file_get_contents('" + str(body) + "')"),
        encoding="utf-8")
    (root / "_sync_dumps" / "db1.b64gz").write_bytes(
        base64.b64encode(gzip.compress(FULL_SQL.encode())))

    def call(query: dict) -> tuple[int, dict, str]:
        env = dict(os.environ)
        env["PATH"] = str(root / "bin") + os.pathsep + env.get("PATH", "")
        proc = subprocess.run(
            [PHP, str(wrapper), json.dumps(query)],
            cwd=str(root), env=env, capture_output=True, text=True, timeout=60)
        captured_sql = ""
        last = captured / "last.sql"
        if last.exists():
            captured_sql = last.read_text(encoding="utf-8", errors="replace")
            last.unlink()
        return proc.returncode, json.loads(proc.stdout), captured_sql

    return root, call


def test_a_chunked_import_is_table_aligned_and_resumes_at_the_returned_offset(deployed):
    root, call = deployed
    chunks = []
    offset = 0
    while True:
        rc, result, sql = call({"db": "db1", "file": "1",
                                  "offset": str(offset), "chunk_bytes": "200"})
        assert rc == 0, result
        assert result["status"] == "ok", result
        chunks.append(sql)
        if result["done"]:
            break
        assert result["next_offset"] > offset, result
        offset = result["next_offset"]
        assert len(chunks) < 10, "chunk loop did not terminate"

    assert len(chunks) >= 2, "a 200-byte budget over 3 tables must split the dump"
    # Neither chunk splits a table: each DROP/CREATE/INSERT triple is whole in one chunk.
    for sql in chunks:
        for table in ("a", "b", "c"):
            assert (f"CREATE TABLE `{table}`" in sql) == (f"INSERT INTO `{table}`" in sql)
    # Every table lands exactly once across the chunks, in order.
    joined = "\n".join(chunks)
    for table in ("a", "b", "c"):
        assert joined.count(f"DROP TABLE IF EXISTS `{table}`;") == 1
    assert joined.index("CREATE TABLE `a`") < joined.index("CREATE TABLE `b`") < joined.index("CREATE TABLE `c`")
    # Offset 0, no budget: one request writes the whole dump and reports done.
    rc, result, sql = call({"db": "db1", "file": "1", "offset": "0", "chunk_bytes": "0"})
    assert rc == 0 and result["status"] == "ok" and result["done"] is True
    assert "CREATE TABLE `a`" in sql and "CREATE TABLE `c`" in sql
    assert result["next_offset"] == len(FULL_SQL)


def test_a_chunk_takes_at_least_one_table_even_when_the_budget_is_tiny(deployed):
    _root, call = deployed
    rc, result, sql = call({"db": "db1", "file": "1",
                              "offset": "0", "chunk_bytes": "1"})
    assert rc == 0 and result["status"] == "ok", result
    assert "CREATE TABLE `a`" in sql
    assert result["done"] is False
    assert result["next_offset"] > 0


# -- runtime: the workflow loop -----------------------------------------------

class _Resp:
    def __init__(self, body: bytes):
        self._body = body
        self.status = 200

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_the_workflow_loop_imports_a_database_in_several_requests(monkeypatch, tmp_path):
    dump_dir = tmp_path / "dumps"
    dump_dir.mkdir()
    (dump_dir / "ejaguiar1_stocks.b64gz").write_bytes(b"x" * 100)
    body = _import_heredoc().replace('Path("/tmp/db_sync")', f"Path({str(dump_dir)!r})")
    calls = []

    def fake_urlopen(req, timeout=None):
        url = req.full_url
        calls.append(url)
        if "__diag__" in url:
            return _Resp(json.dumps({"php_version": "8.3", "exec_available": True}).encode())
        if "offset=0" in url:
            return _Resp(json.dumps({"status": "ok", "method": "exec", "sql_bytes": 200,
                                      "errors": [], "next_offset": 200,
                                      "done": False}).encode())
        if "offset=200" in url:
            return _Resp(json.dumps({"status": "ok", "method": "exec", "sql_bytes": 50,
                                      "errors": [], "next_offset": 250,
                                      "done": True}).encode())
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    out = io.StringIO()
    old = sys.stdout
    sys.stdout = out
    try:
        try:
            exec(compile(body, "<import heredoc>", "exec"), {"__name__": "__main__"})
        except SystemExit as exc:
            assert exc.code == 0, out.getvalue()
    finally:
        sys.stdout = old
    text = out.getvalue()
    table_calls = [c for c in calls if "file=1" in c]
    assert len(table_calls) == 2, text
    assert "offset=0&chunk_bytes=" in table_calls[0]
    assert "offset=200&chunk_bytes=" in table_calls[1]
    assert "ejaguiar1_stocks  OK" in text
    assert "Synced: 1 databases" in text


def test_the_workflow_loop_does_not_count_a_failed_chunk_as_success(monkeypatch, tmp_path):
    dump_dir = tmp_path / "dumps"
    dump_dir.mkdir()
    (dump_dir / "ejaguiar1_stocks.b64gz").write_bytes(b"x" * 100)
    body = _import_heredoc().replace('Path("/tmp/db_sync")', f"Path({str(dump_dir)!r})")

    def fake_urlopen(req, timeout=None):
        url = req.full_url
        if "__diag__" in url:
            return _Resp(json.dumps({"php_version": "8.3", "exec_available": True}).encode())
        return _Resp(json.dumps({"status": "error", "errors": ["boom"],
                                  "offset": 0, "next_offset": 0,
                                  "done": False}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    out = io.StringIO()
    old = sys.stdout
    sys.stdout = out
    try:
        with pytest.raises(SystemExit) as exc:
            exec(compile(body, "<import heredoc>", "exec"), {"__name__": "__main__"})
        assert exc.value.code == 1
    finally:
        sys.stdout = old
    text = out.getvalue()
    assert "ejaguiar1_stocks" in text
    assert "Synced: 0 databases" in text
    assert "Failed (1)" in text
