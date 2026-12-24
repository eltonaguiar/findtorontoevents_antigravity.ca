"""Regression tests for the db-sync-to-mirror export step (2026-12-24).

Why this file exists
--------------------
Runs 252 (2026-12-23) and 253 (2026-12-24) of ``db-sync-to-mirror`` were both
killed at exactly ``45m0s`` inside the step "Export databases from
findtorontoevents.ca". Upload and Import were skipped, so nothing was mirrored
for two straight days - and because a job that hits its own ``timeout-minutes``
is recorded as ``cancelled`` rather than ``failure``, no alert ever fired.

The step used to fetch every table of every database strictly one at a time,
and one table may burn ``3 attempts x 300 s timeout + 2 x 10 s backoff``
(~15 min) before it gives up. With eight databases that is unbounded, so the
job cap decided when the step ended.

These tests pin the two fixes:
  * the job timeout leaves room for the whole sync (>= 90 minutes), and
  * the export step fetches tables concurrently, stops starting new ones once
    its own time budget is spent, and still writes a dump for every database it
    got part of - so Upload/Import run instead of the job being cancelled.

They parse the workflow as text (no PyYAML dependency) and execute the real
embedded Python block against a stubbed ``urllib.request.urlopen``.
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import re
import textwrap
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "db-sync-to-mirror.yml"
EXPORT_STEP = "Export databases from findtorontoevents.ca"

TABLES = {
    "ejaguiar1_deals": ["a", "b"],
    "ejaguiar1_events": ["c"],
    "ejaguiar1_favcreators": ["d"],
    "ejaguiar1_memecoin": ["e"],
    "ejaguiar1_news": ["f"],
    "ejaguiar1_sportsbet": ["g"],
    "ejaguiar1_stocks": ["h1", "h2", "h3", "h4", "h5"],
    "ejaguiar1_tvmoviestrailers": ["i"],
}


def _workflow_text() -> str:
    assert WORKFLOW.exists(), f"missing {WORKFLOW}"
    return WORKFLOW.read_text(encoding="utf-8")


def _export_code() -> str:
    """The python heredoc of the export step, as it will run in CI."""
    text = _workflow_text()
    start = text.index(EXPORT_STEP)
    block = text[start:]
    m = re.search(r"<<'PYEOF'\n(.*?)\n[ \t]*PYEOF", block, re.S)
    assert m, "the export step no longer contains a <<'PYEOF' python block"
    return textwrap.dedent(m.group(1))


def test_job_timeout_leaves_room_for_the_whole_sync():
    """45 minutes was the cap that killed runs 252 and 253 mid-export."""
    m = re.search(r"^\s+timeout-minutes:\s*(\d+)\s*$", _workflow_text(), re.M)
    assert m, "sync-databases no longer declares timeout-minutes"
    assert int(m.group(1)) >= 90, (
        f"job timeout is {m.group(1)}m; two runs died at 45m inside the export step, "
        "which skips Upload and Import and is recorded as `cancelled`, not `failure`"
    )


def test_export_step_has_a_time_budget_and_parallel_fetch():
    code = _export_code()
    assert "EXPORT_BUDGET_S" in code, "export step has no self-imposed time budget"
    assert "ThreadPoolExecutor" in code, "export step still fetches tables serially"
    budget = int(re.search(r"EXPORT_BUDGET_S',\s*str\((\d+)\s*\*\s*60\)", code).group(1))
    assert 30 <= budget < 90, (
        f"budget {budget}m must stay under the job timeout so Upload and Import still run"
    )


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _run_export(tmp_path, monkeypatch, *, slow_tables=(), slow_seconds=0.0,
                budget_s=None, workers=4):
    """Execute the workflow's real export block against a fake export endpoint."""
    calls: list[tuple[str, str]] = []

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        db = q["db"][0]
        table = q.get("table", ["<list>"])[0]
        calls.append((db, table))
        if "list_tables" in q:
            payload = {"dumps": {db: [{"name": t} for t in TABLES[db]]}, "errors": []}
        else:
            assert table in TABLES[db], f"asked for unknown table {table}"
            if table in slow_tables:
                time.sleep(slow_seconds)
            body = f"INSERT INTO {table} VALUES (1);\n".encode()
            payload = {"dumps": {db + "." + table: base64.b64encode(gzip.compress(body)).decode()}}
        return _Resp(json.dumps(payload).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "fake-token")
    monkeypatch.setenv("EXPORT_MAX_WORKERS", str(workers))
    if budget_s is None:
        monkeypatch.delenv("EXPORT_BUDGET_S", raising=False)
    else:
        monkeypatch.setenv("EXPORT_BUDGET_S", str(budget_s))
    # The workflow's shell does `mkdir -p /tmp/db_sync`; redirect it into tmp_path
    # so the test never touches a shared path.
    monkeypatch.chdir(tmp_path)
    (tmp_path / "db_sync").mkdir()

    code = _export_code().replace("/tmp/db_sync", str(tmp_path / "db_sync"))
    out = io.StringIO()
    started = time.time()
    exit_code = 0
    try:
        import contextlib
        with contextlib.redirect_stdout(out):
            exec(compile(code, "export_step", "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        exit_code = exc.code
    return out.getvalue(), calls, exit_code, time.time() - started


def test_full_export_writes_every_database_and_keeps_table_order(tmp_path, monkeypatch):
    text, calls, exit_code, _ = _run_export(tmp_path, monkeypatch)
    files = sorted(p.name for p in (tmp_path / "db_sync").glob("*.b64gz"))
    assert files == sorted(f"{db}.b64gz" for db in TABLES), text
    assert exit_code == 0, text
    assert "8/8" in text, text
    stocks = gzip.decompress(
        base64.b64decode((tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").read_text())
    )
    positions = [stocks.index(f"INSERT INTO {t}".encode()) for t in TABLES["ejaguiar1_stocks"]]
    assert positions == sorted(positions), "table order in the dump is no longer stable"
    # one list_tables call per database, then one request per table
    assert len(calls) == len(TABLES) + sum(len(v) for v in TABLES.values()), calls


def test_slow_table_is_skipped_by_budget_and_the_export_still_finishes(tmp_path, monkeypatch):
    """A stalled table must not eat the job: the step stops starting new tables."""
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, slow_tables=("h1",), slow_seconds=3.0,
        budget_s=2, workers=1)
    assert exit_code == 0, text
    assert "budget" in text and "skipped" in text, text
    # Everything that was fetched before the budget ran out is still on disk.
    assert (tmp_path / "db_sync" / "ejaguiar1_deals.b64gz").exists(), text
    # And the incompleteness is visible on the run instead of looking clean.
    assert "::warning title=db-sync incomplete::" in text, text
    assert "::warning title=db-sync partial::" in text, text


def test_export_python_is_unbuffered():
    """A complete 8-DB export emits ~1.4 KB, under python's 8 KB block buffer.

    Without PYTHONUNBUFFERED the log of a healthy run is empty until exit, so
    the 45 silent minutes of runs 252/253 could not be read as slow-or-hung.
    """
    text = _workflow_text()
    head = text.split("steps:")[0]  # job-level env, before any step
    assert re.search(r"^\s+PYTHONUNBUFFERED:\s*[\"']?1[\"']?\s*$", head, re.M), (
        "python3 stdout stays block-buffered: a successful export prints nothing"
    )


def test_client_timeout_outlives_the_server_export_limit():
    """The runner does set_time_limit(600); the client must not give up first."""
    code = _export_code()
    server = int(re.search(r"EXPORT_SERVER_LIMIT_S',\s*'(\d+)'", code).group(1))
    table = re.search(r"EXPORT_TABLE_TIMEOUT_S',\s*str\(SERVER_LIMIT_S \+ (\d+)\)", code)
    assert table, "per-table timeout is no longer derived from the server limit"
    assert server >= 600, f"server limit {server}s is below the PHP runner's set_time_limit(600)"
    assert "attempts=1, timeout=TABLE_TIMEOUT_S" in code, (
        "per-table fetch still retries from scratch inside the server's own window"
    )


# --- the payload the runner actually sends ------------------------------------
# scripts/db_export_runner.php implements neither list_tables=1 nor table=: it
# ignores both and answers a whole database, already gzipped+base64, under
# dumps[dbname]. Run 51532448291 (2026-12-24) shows what that produced: the
# string was iterated as if it were a table list, so one whole-database dump was
# requested per base64 character - 45m05s of empty log, nothing exported, and
# Upload/Import skipped.

def _run_export_against_whole_dump_runner(tmp_path, monkeypatch):
    calls: list[tuple[str, str]] = []
    expected = {}
    for db, tables in TABLES.items():
        body = "".join(f"INSERT INTO {t} VALUES (1);\n" for t in tables).encode()
        expected[db] = body

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        db = q["db"][0]
        calls.append((db, q.get("table", ["<list>"])[0]))
        # Exactly what the deployed runner returns, for list_tables or table alike.
        payload = {
            "status": "ok",
            "exported": [db],
            "errors": [],
            "dumps": {db: base64.b64encode(gzip.compress(expected[db])).decode()},
        }
        return _Resp(json.dumps(payload).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "fake-token")
    monkeypatch.setenv("EXPORT_MAX_WORKERS", "4")
    monkeypatch.delenv("EXPORT_BUDGET_S", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "db_sync").mkdir()

    code = _export_code().replace("/tmp/db_sync", (tmp_path / "db_sync").as_posix())
    out = io.StringIO()
    exit_code = 0
    try:
        import contextlib
        with contextlib.redirect_stdout(out):
            exec(compile(code, "export_step", "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        exit_code = exc.code
    return out.getvalue(), calls, exit_code, expected


def test_whole_database_payload_is_not_mistaken_for_a_table_list(tmp_path, monkeypatch):
    """A base64 blob is one database, not N tables named after its characters."""
    text, calls, exit_code, expected = _run_export_against_whole_dump_runner(
        tmp_path, monkeypatch)

    # One request per database; a string payload must never be iterated.
    assert len(calls) == len(TABLES), (
        f"the export issued {len(calls)} requests for {len(TABLES)} databases - "
        f"a whole-dump payload is being iterated character by character: {calls[:12]}"
    )
    assert exit_code == 0, text
    assert "8/8" in text, text

    for db, body in expected.items():
        path = tmp_path / "db_sync" / f"{db}.b64gz"
        assert path.exists(), f"{db} was not written; log:\n{text}"
        assert gzip.decompress(base64.b64decode(path.read_text())) == body, db


def test_whole_dump_export_never_multiplies_requests_on_a_large_payload(tmp_path, monkeypatch):
    """Regression shape of run 51532448291: a 100 KB blob must stay one request."""
    big_calls: list[tuple[str, str]] = []
    blob = base64.b64encode(gzip.compress(b"x" * 300_000)).decode()

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        db = q["db"][0]
        big_calls.append((db, q.get("table", ["<list>"])[0]))
        return _Resp(json.dumps({"dumps": {db: blob}, "errors": []}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "fake-token")
    monkeypatch.delenv("EXPORT_BUDGET_S", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "db_sync").mkdir()

    code = _export_code().replace("/tmp/db_sync", (tmp_path / "db_sync").as_posix())
    out = io.StringIO()
    import contextlib
    with contextlib.redirect_stdout(out):
        exec(compile(code, "export_step", "exec"), {"__name__": "__main__"})

    assert len(big_calls) == len(TABLES), f"{len(big_calls)} requests, expected 8"
    for db in TABLES:
        assert (tmp_path / "db_sync" / f"{db}.b64gz").read_text() == blob, db
