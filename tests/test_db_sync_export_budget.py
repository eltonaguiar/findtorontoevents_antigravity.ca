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

They parse the workflow as text (no PyYAML dependency), run the step's real
shell preamble in bash, and execute the real embedded Python block against a
stubbed ``urllib.request.urlopen``.
"""
from __future__ import annotations

import base64
import collections
import gzip
import io
import json
import os
import re
import subprocess
import textwrap
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "db-sync-to-mirror.yml"
EXPORT_STEP = "Export databases from findtorontoevents.ca"
# How many table requests the fake host refuses before it starts serving (a window).
REFUSED_REQUESTS = 20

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


def _export_step() -> str:
    """The export step's shell script, dedented, up to the python heredoc."""
    text = _workflow_text()
    start = text.index(EXPORT_STEP)
    block = text[start:]
    m = re.search(r"run: \|\n(.*?)\n[ \t]*python3 - <<'PYEOF'", block, re.S)
    assert m, "the export step no longer runs a <<'PYEOF' python block"
    return textwrap.dedent(m.group(1))


def _bash() -> str:
    """A real POSIX bash for the export step's shell preamble.

    On Windows ``bash`` on PATH is usually ``C:\\Windows\\system32\\bash.exe`` (WSL), and a
    WSL bash hands an absolute ``C:/...`` path to the Linux ``mkdir`` inside its own
    filesystem: it exits 0 and creates nothing the Windows side can see, so every dump
    path in these tests would be missing. Prefer Git-for-Windows bash, which maps the
    drive letter back onto the same files, and fall back to plain ``bash`` everywhere
    else (CI is Linux).
    """
    if os.name == "nt":
        git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
        if git_bash.exists():
            return str(git_bash)
    return "bash"


def _dump_dir(root: Path) -> str:
    """``<root>/db_sync`` in forward slashes, which the export block is text-substituted into.

    The workflow hard-codes ``/tmp/db_sync`` inside python string literals. On Windows
    ``str(Path(...))`` is backslashed, so inserting it verbatim produces
    ``f"C:\\Users\\...\\{dbname}.b64gz"`` and the compile dies on the ``\\U`` escape.
    """
    return (root / "db_sync").as_posix()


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
                budget_s=None, workers=4, whole_dump=False, table_timeout_s=None,
                stale_dumps=(), dead_tables=(), refuse_first_requests=0,
                refuse_window_db=None, refuse_after=None, refuse_for=0.0,
                inflight=None, stock_tables=None,
                waf_at=None, waf_requests=0,
                waf403_at=None, waf403_requests=0,
                waf403_body='<!DOCTYPE html><p>denied by modsecurity</p>'):
    """Execute the workflow's real export block against a fake export endpoint.

    ``whole_dump=True`` makes the endpoint behave like the real
    ``scripts/db_export_runner.php``: it accepts no ``table=`` parameter and
    always answers with the whole database under ``dumps[dbname]``.

    ``stale_dumps`` plants files where an earlier run on the same (reused,
    self-hosted) runner would have left them, before the step's own shell
    preamble runs.

    ``dead_tables`` makes the endpoint answer HTTP 500 for those tables on every
    attempt, which is what ``at_local_picks`` does on the live host.

    ``refuse_first_requests`` refuses the first N table requests to
    ``refuse_window_db`` and serves them afterwards: a refusal WINDOW that closes,
    which is what 2026-12-24's host met for ~7 minutes. Counting requests rather
    than seconds is what makes it testable - the ladder's own pauses are
    neutralized above, so a wall clock would never advance.

    ``refuse_after`` / ``refuse_for`` model the same window opening LATE: once
    ``refuse_after`` tables have been served, everything answers HTTP 500 for
    ``refuse_for`` seconds of the caller's (normally virtual) clock, then the host
    serves again. This is the shape a count cannot see - the tables left are too
    few to be a wave - so only the probe can tell it from a batch of dead tables.

    ``inflight`` is a dict the caller passes in to have the peak number of
    simultaneously open table requests recorded per database under ``"max"``. It is
    how the one-lane rule for a large database is observable from outside.

    ``stock_tables`` replaces the table list of ``ejaguiar1_stocks`` for one test,
    which is the only way to cross a table-count threshold without 120 tables.

    ``waf_at`` / ``waf_requests`` model a Web Application Firewall: when the request
    ``(db, table)`` is reached, the next ``waf_requests`` requests to this endpoint -
    list or table, any database - answer HTTP 412 ``denied by modsecurity``, then the
    host serves again. That is run 51657091584 exactly: the block opened on stocks'
    table LIST after ~180 requests in 25 s and lifted by itself minutes later.

    ``waf403_at`` / ``waf403_requests`` / ``waf403_body`` model the OTHER shape the
    same firewall uses: HTTP 403 with an HTML body. 403 is also what the export
    script's own token check answers, so the body is the only thing that separates a
    rate block (wait it out) from a credential mismatch (fatal, no wait).
    """
    tables = dict(TABLES)
    if stock_tables is not None:
        tables["ejaguiar1_stocks"] = list(stock_tables)
    lock = threading.Lock()
    open_now: dict[str, int] = {}

    def _enter(db):
        if inflight is None:
            return
        with lock:
            open_now[db] = open_now.get(db, 0) + 1
            peak = inflight.setdefault("max", {})
            peak[db] = max(peak.get(db, 0), open_now[db])

    def _exit(db):
        if inflight is None:
            return
        with lock:
            open_now[db] = open_now.get(db, 0) - 1

    calls: list[tuple[str, str]] = []
    timeouts: list[object] = []
    refused_so_far: dict[str, int] = {}
    served_tables = 0
    window_close: list[float | None] = [None]
    waf = {'open': False, 'left': 0}
    waf403 = {'open': False, 'left': 0}

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        db = q["db"][0]
        table = q.get("table", ["<list>"])[0]
        nonlocal served_tables
        calls.append((db, table))
        timeouts.append(timeout)
        if table != "<list>":
            _enter(db)
        try:
            return _serve(db, table, url, q)
        finally:
            if table != "<list>":
                _exit(db)

    def _serve(db, table, url, q):
        nonlocal served_tables
        if waf_at is not None and not waf['open'] and (db, table) == tuple(waf_at):
            # One window, opened once: a block that re-armed on every later request to
            # the same table would never lift, which is not what a rate block does.
            waf['open'] = True
            waf['left'] = waf_requests
        if waf['left'] > 0:
            waf['left'] -= 1
            raise urllib.error.HTTPError(url, 412, "Precondition Failed", {}, None)
        if waf403_at is not None and not waf403['open'] and (db, table) == tuple(waf403_at):
            waf403['open'] = True
            waf403['left'] = waf403_requests
        if waf403['left'] > 0:
            waf403['left'] -= 1
            raise urllib.error.HTTPError(url, 403, "Forbidden", {},
                                         io.BytesIO(waf403_body.encode()))
        if inflight is not None and table != "<list>":
            # Without a pause the fake endpoint answers in microseconds, so two threads
            # of the same wave never actually overlap and a concurrency reading of 1
            # would prove nothing. 20 ms is invisible in the total runtime.
            # threading.Event, not time.sleep: the tests neutralize time.sleep to skip
            # the ladder's multi-minute pauses, which would also erase this overlap.
            threading.Event().wait(0.02)
        if table in dead_tables:
            raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
        if table != "<list>":
            # The window opens only once the host has proved it can serve, which is
            # what run 51635681658 looked like: a healthy start, then 500 on all.
            if window_close[0] is None and refuse_after is not None \
                    and served_tables >= refuse_after:
                window_close[0] = time.time() + refuse_for
            if window_close[0] is not None and time.time() < window_close[0]:
                raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
            served_tables += 1
        if db == refuse_window_db and table != "<list>":
            seen = refused_so_far.get(db, 0)
            if seen < refuse_first_requests:
                refused_so_far[db] = seen + 1
                raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
        if whole_dump:
            body = b"".join(f"INSERT INTO {t} VALUES (1);\n".encode() for t in tables[db])
            payload = {
                "status": "ok",
                "exported": [db],
                "errors": [],
                "dumps": {db: base64.b64encode(gzip.compress(body)).decode()},
            }
            return _Resp(json.dumps(payload).encode())
        if "list_tables" in q:
            payload = {"dumps": {db: [{"name": t} for t in tables[db]]}, "errors": []}
        else:
            assert table in tables[db], f"asked for unknown table {table}"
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
    if table_timeout_s is not None:
        monkeypatch.setenv("EXPORT_TABLE_TIMEOUT_S", str(table_timeout_s))
    else:
        monkeypatch.delenv("EXPORT_TABLE_TIMEOUT_S", raising=False)
    # The workflow's shell does `rm -rf /tmp/db_sync` then `mkdir -p`; redirect it
    # into tmp_path so the test never touches a shared path.
    monkeypatch.chdir(tmp_path)
    if stale_dumps:
        (tmp_path / "db_sync").mkdir()
        for name in stale_dumps:
            (tmp_path / "db_sync" / name).write_text("STALE")

    # Run the step's real shell preamble rather than a paraphrase of it: the purge
    # of everything an earlier run left in the dump directory lives there.
    preamble = _export_step().replace("/tmp/db_sync", _dump_dir(tmp_path))
    subprocess.run([_bash(), "-euo", "pipefail", "-c", preamble], check=True,
                   cwd=tmp_path, capture_output=True, text=True)

    code = _export_code().replace("/tmp/db_sync", _dump_dir(tmp_path))
    out = io.StringIO()
    started = time.time()
    exit_code = 0
    try:
        import contextlib
        with contextlib.redirect_stdout(out):
            exec(compile(code, "export_step", "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        exit_code = exc.code
    _run_export.last_timeouts = timeouts  # type: ignore[attr-defined]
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


def test_a_permanently_dead_table_does_not_cost_the_rest_of_its_database(tmp_path, monkeypatch):
    """Run 51603216130 exported 79 of 477 stocks tables and blamed the host.

    ``at_local_picks`` answers HTTP 500 on every attempt. It arrived in a wave with
    ``at_local_pnl_backfill_log``, which answers 500 too, so the pass took that pair
    as a refusal window, dropped to one lane, then read the next lone refusal as the
    same window and stepped aside - deferring 394 healthy tables it never sent. The
    step now asks for one table it has not sent yet: when that lands, the refusal is
    the table's own and the pass keeps going.

    ``time.sleep`` is neutralized: the ladder's pauses are minutes long and the
    behaviour under test is which branches run, not how long they nap for.
    """
    slept: list[float] = []
    monkeypatch.setattr(time, "sleep", slept.append)
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1, dead_tables=("h2", "h3"))
    # A partial export is never reported as a clean one - the two dead tables are
    # still named, and the three healthy tables of the same database are on disk.
    assert exit_code == 0, text
    assert "7/8" in text, text
    assert "::warning title=db-sync partial::" in text, text
    assert "ejaguiar1_stocks: partial, 2 table(s) failed" in text, text
    sql = gzip.decompress(
        base64.b64decode((tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").read_text())
    ).decode()
    for healthy in ("h1", "h4", "h5"):
        assert f"INSERT INTO {healthy} " in sql, f"{healthy} was never exported: {text}"
    # The second dead table is the one that used to end the pass: the first is caught
    # by the lone-500 path, the second only by asking a different table.
    assert "per-table failure, continuing" in text, text


def test_a_waf_block_on_the_table_list_is_waited_out_not_abandoned(tmp_path, monkeypatch):
    """Run 51657091584: a 412 on the list call dropped two databases with no wait.

    ``_server_code`` answers "which 5xx", so a 412 read as 0 - "not the host" - and the
    list ladder broke on its first rung: stocks and tvmoviestrailers were recorded as
    ``table list failed: HTTP Error 412`` and never exported, ending the run 6/8. The
    block is mod_security refusing on request RATE, opens by itself and clears by
    itself, so it is the same fact as a 500 here and must be waited out.
    """
    monkeypatch.setattr(time, "sleep", lambda s: None)
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1,
        waf_at=("ejaguiar1_stocks", "<list>"), waf_requests=3)
    assert "table list failed" not in text, text
    assert "::error title=db-sync::" not in text, text
    assert "8/8" in text, text
    assert exit_code == 0, text
    # It waited rather than stepping to the next database: a rung of the list ladder
    # re-asks the list, and the one that lands is what lets the database export.
    asks = [t for db, t in calls if db == "ejaguiar1_stocks" and t == "<list>"]
    assert len(asks) >= 2, calls
    assert (tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").exists(), text
    assert (tmp_path / "db_sync" / "ejaguiar1_tvmoviestrailers.b64gz").exists(), text
    for healthy in TABLES["ejaguiar1_stocks"]:
        assert f"INSERT INTO {healthy} " in gzip.decompress(
            base64.b64decode((tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").read_text())
        ).decode(), f"{healthy} was never exported: {text}"


def test_a_waf_block_on_a_table_is_retried_not_recorded_as_a_dead_table(tmp_path, monkeypatch):
    """A 412 on a table request is the host refusing, never that table's own fault.

    ``_server_code`` returned 0 for it, so the table was dropped from ``retryable`` and
    the database ended ``partial`` for a block that lifted seconds later.
    """
    monkeypatch.setattr(time, "sleep", lambda s: None)
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1,
        waf_at=("ejaguiar1_stocks", "h3"), waf_requests=2)
    assert "partial" not in text, text
    assert "8/8" in text, text
    assert exit_code == 0, text
    sql = gzip.decompress(
        base64.b64decode((tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").read_text())
    ).decode()
    for name in TABLES["ejaguiar1_stocks"]:
        assert f"INSERT INTO {name} " in sql, f"{name} was never exported: {text}"


def test_a_firewall_403_is_waited_out_like_a_412(tmp_path, monkeypatch):
    """The same firewall also says 403, and only the BODY separates it from the token check.

    ``scripts/db_export_runner.php`` answers a wrong token with HTTP 403 plus JSON
    ``{"error":"Forbidden"}``. mod_security answers a refused request with HTTP 403
    plus an HTML page saying ``denied by modsecurity`` - measured 2026-12-24T20:32:48Z
    on a one-database probe, while the workflow's own requests were served. Reading
    every 403 as a credential mismatch abandons a database (and, in the Verify step,
    the whole run) for a block that lifts by itself. This pins the firewall body.
    """
    pauses: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda s: pauses.append(s))
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1,
        waf403_at=("ejaguiar1_stocks", "<list>"), waf403_requests=3)
    assert "table list failed" not in text, text
    assert "8/8" in text, text
    assert exit_code == 0, text
    asks = [t for db, t in calls if db == "ejaguiar1_stocks" and t == "<list>"]
    assert len(asks) >= 2, calls
    assert pauses, "the firewall 403 was not waited out at all"
    assert (tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").exists(), text


def test_a_firewall_403_on_a_table_is_retried_not_read_as_a_dead_table(tmp_path, monkeypatch):
    """The table path needs the same body check: a firewall 403 is not that table's fault.

    ``_refusal_code`` answering 0 put the table outside ``retryable``, so the database
    ended ``partial`` for a block that lifted seconds later - the same shape as the 412
    case, only with the code the token check also uses.
    """
    monkeypatch.setattr(time, "sleep", lambda s: None)
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1,
        waf403_at=("ejaguiar1_stocks", "h3"), waf403_requests=2)
    assert "partial" not in text, text
    assert "8/8" in text, text
    assert exit_code == 0, text
    sql = gzip.decompress(
        base64.b64decode((tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").read_text())
    ).decode()
    for name in TABLES["ejaguiar1_stocks"]:
        assert f"INSERT INTO {name} " in sql, f"{name} was never exported: {text}"


def test_a_token_403_is_still_fatal_and_costs_no_wait(tmp_path, monkeypatch):
    """A 403 whose body is the script's own refusal is a credential fault, not a block.

    Waiting cannot fix a wrong secret, so the same code must NOT retry this one: the
    list ladder breaks on its first rung and the database is reported, exactly as
    before. Without this pair of tests the body check could silently become "never
    fatal", which would burn the ladder on every run with a bad token.
    """
    pauses: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda s: pauses.append(s))
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1,
        waf403_at=("ejaguiar1_stocks", "<list>"), waf403_requests=3,
        waf403_body='{"error":"Forbidden"}')
    assert "table list failed: HTTP Error 403" in text, text
    assert "7/8" in text, text
    assert exit_code == 0, text
    # No ladder rung is spent on it: waiting cannot fix a wrong secret. (The second
    # list call is the deferred re-run every failed database gets, not a retry.)
    assert sum(pauses) == 0, f"a token 403 was waited out: {pauses}"
    assert not (tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").exists(), text


def test_a_real_refusal_window_is_still_waited_out(tmp_path, monkeypatch):
    """The probe must not turn a refusing host into a pile of per-table failures.

    Every table answers 500 here, so the one-table probe answers 500 too and the
    pass has to keep the old read: step aside, wait the ladder out, report the
    tables as still failing. If the probe ever ignored its own refusal, a 13-minute
    window would be recorded as 400 broken tables and the ladder would be skipped.
    """
    monkeypatch.setattr(time, "sleep", lambda s: None)
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1, dead_tables=TABLES["ejaguiar1_stocks"])
    assert "per-table failure, continuing" not in text, text
    assert "retrying" in text and "still failing on 5xx" in text, text
    assert "nothing exported" in text, text
    assert "::warning title=db-sync incomplete::" in text, text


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


def test_whole_database_payload_is_not_iterated_like_a_table_list(tmp_path, monkeypatch):
    """The real runner has no ``table=`` mode: it answers with the whole DB.

    ``scripts/db_export_runner.php`` reads only ``$_GET['token']`` and
    ``$_GET['db']`` and returns the whole gzipped, base64-encoded database under
    ``dumps[dbname]``. The step used to treat that base64 *string* as a list of
    tables, and a str iterates its characters: run 51532448291 (2026-12-24
    07:05Z) made 3,496 requests for 8 databases, burned 45m05s, wrote no dump at
    all, and the job was recorded ``cancelled`` with Upload and Import skipped -
    so no alert fired either. One request per database, one dump per database.
    """
    text, calls, exit_code, _ = _run_export(tmp_path, monkeypatch, whole_dump=True)
    assert exit_code == 0, text
    files = sorted(p.name for p in (tmp_path / "db_sync").glob("*.b64gz"))
    assert files == sorted(f"{db}.b64gz" for db in TABLES), text
    assert len(calls) == len(TABLES), f"{len(calls)} requests for {len(TABLES)} databases: {calls[:6]}"
    assert "8/8" in text, text
    for db, tables in TABLES.items():
        sql = gzip.decompress(base64.b64decode((tmp_path / "db_sync" / f"{db}.b64gz").read_text()))
        for t in tables:
            assert f"INSERT INTO {t}".encode() in sql, (db, t)


def test_whole_database_payload_that_does_not_decode_is_reported(tmp_path, monkeypatch):
    """A corrupt payload is a warning on the run, not a silent empty mirror."""
    def fake_urlopen(req, timeout=None):
        db = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)["db"][0]
        return _Resp(json.dumps({"dumps": {db: "!!not base64 gzip!!"}, "errors": []}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "fake-token")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "db_sync").mkdir()
    code = _export_code().replace("/tmp/db_sync", _dump_dir(tmp_path))
    out = io.StringIO()
    exit_code = 0
    try:
        import contextlib
        with contextlib.redirect_stdout(out):
            exec(compile(code, "export_step", "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        exit_code = exc.code
    text = out.getvalue()
    assert exit_code == 1, text
    assert "did not decode" in text, text
    assert not list((tmp_path / "db_sync").glob("*.b64gz")), text


def test_export_step_starts_from_an_empty_dump_directory(tmp_path, monkeypatch):
    """A self-hosted runner is reused, so an earlier run's dump must not be re-imported.

    Run 51578287291 (2026-12-24 11:46Z) on runner ``gx10-arm64-linux-3`` uploaded
    seven dumps and printed ``Synced: 7 databases`` even though ``_stocks`` and
    ``_tvmoviestrailers`` had just failed to export (HTTP 500 on all three
    attempts): a 118-byte ``_stocks`` dump from a 2026-12-22 run was still in
    ``/tmp/db_sync``. That stale file was uploaded, imported and counted as a
    synced database - and because a dump carries ``DROP TABLE IF EXISTS`` +
    ``CREATE TABLE``, replaying it also rewrites the mirror's schema.
    """
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, stale_dumps=("ejaguiar1_stocks.b64gz", "ejaguiar1_ghost.b64gz"))
    directory = tmp_path / "db_sync"
    assert not (directory / "ejaguiar1_ghost.b64gz").exists(), (
        "a dump for a database that is not in the export list survived the run and "
        "would be uploaded and imported as fresh: " + text
    )
    assert "STALE" not in (directory / "ejaguiar1_stocks.b64gz").read_text(), (
        "the stale stocks dump was not replaced before the new one was written: " + text
    )
    assert exit_code == 0, text


def test_list_call_timeout_outlives_the_server_export_limit(tmp_path, monkeypatch):
    """The list call IS the dump with this runner, so it needs the full window."""
    _run_export(tmp_path, monkeypatch, whole_dump=True, table_timeout_s=620)
    timeouts = _run_export.last_timeouts
    assert timeouts, "no request was made"
    assert all(t == 620 for t in timeouts), (
        f"a request was capped below EXPORT_TABLE_TIMEOUT_S: {sorted(set(timeouts))}"
    )


def test_export_step_starts_from_an_empty_dump_directory(tmp_path, monkeypatch):
    """A self-hosted runner is reused, so yesterday's dump must not be re-imported.

    Run 51578287291 (2026-12-24 11:46Z) on runner ``gx10-arm64-linux-3`` uploaded
    seven dumps and printed ``Synced: 7 databases`` even though ``_stocks`` and
    ``_tvmoviestrailers`` had just failed to export (HTTP 500 on all three
    attempts): a 118-byte ``_stocks`` dump from a 2026-12-22 run was still in
    ``/tmp/db_sync``, because the step only ever ran ``mkdir -p`` there. That
    stale file was uploaded, imported and counted as a synced database - and
    because a dump carries ``DROP TABLE IF EXISTS`` + ``CREATE TABLE``, replaying
    it also rewrites the mirror's schema.
    """
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, stale_dumps=("ejaguiar1_stocks.b64gz", "ejaguiar1_ghost.b64gz"))
    directory = tmp_path / "db_sync"
    assert not (directory / "ejaguiar1_ghost.b64gz").exists(), (
        "a dump for a database that is not in the export list survived the run and "
        "would be uploaded and imported as fresh: " + text
    )
    assert "STALE" not in (directory / "ejaguiar1_stocks.b64gz").read_text(), (
        "the stale stocks dump was not replaced before the new one was written"
    )
    assert exit_code == 0, text


def test_a_500_wave_over_the_whole_database_is_read_as_a_host_window(tmp_path, monkeypatch):
    """Run 51635681658 spent 51 of its 90 minutes unspent on 397 abandoned tables.

    The host answered 500 - never 503 - from 17:36:55 onward. ``host_wide`` only
    looked at the status code, so the ladder capped at 300 s, gave up after 210 s,
    and left the 397 tables it had never sent for "the next run". Two things show
    that answer was the host's and not the tables': the refusal covered tables
    spread across the list, and the NEXT database (``tvmoviestrailers``) was
    refused by the same host at 17:42:58 and served 15/15 once it waited 90 s.

    Twelve unsent tables is more than any handful of dead ones can explain, so the
    ladder must run to the full window instead of the short 500 cap.

    Every database refuses here: the cross-database probe added for run 51641287262
    would otherwise land a table of the NEXT database on its first try and correctly
    read this as a stocks-only refusal. A real host window is the case where nothing
    answers, and that is what keeps the long ladder.
    """
    monkeypatch.setitem(TABLES, "ejaguiar1_stocks", [f"h{i}" for i in range(1, 13)])
    monkeypatch.setattr(time, "sleep", lambda s: None)
    every_table = tuple(t for n in TABLES.values() for t in n)
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1, dead_tables=every_table)
    cap = re.search(r"cap (\d+)s", text)
    assert cap and int(cap.group(1)) >= 1800, text
    assert "cap 300s" not in text, text
    assert "while other databases were being served" not in text, text
    # And the run still says so plainly instead of looking clean.
    assert "still failing on 5xx" in text and "nothing exported" in text, text


def test_a_host_window_that_closes_is_waited_out(tmp_path, monkeypatch):
    """The other half: a window that closes must not cost 400 tables.

    Every stocks table answers 500 to the first requests of a run and serves after
    that - a refusal window, not a batch of dead tables. The old cap abandoned the
    database at 210 s of waiting; the count of unproven tables now keeps the ladder
    running, so the export is complete instead of 79/477.
    """
    monkeypatch.setitem(TABLES, "ejaguiar1_stocks", [f"h{i}" for i in range(1, 17)])
    monkeypatch.setattr(time, "sleep", lambda s: None)
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=2, refuse_window_db="ejaguiar1_stocks",
        refuse_first_requests=REFUSED_REQUESTS)
    assert exit_code == 0, text
    assert "8/8" in text, text
    sql = gzip.decompress(
        base64.b64decode((tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").read_text())
    ).decode()
    for table in TABLES["ejaguiar1_stocks"]:
        assert f"INSERT INTO {table} " in sql, f"{table} was never exported: {text}"



def test_a_late_500_window_too_small_to_count_is_proved_by_a_probe(tmp_path, monkeypatch):
    """The count cannot see a window that opens once most of the database landed.

    #2646 reads a 500 wave as the host when the number of tables nothing has been
    learned about exceeds ``WINDOW_TABLES`` (8). That is right for run 51635681658,
    where 397 of 477 tables were still unsent, but it is blind to the same window
    opening late: 40 tables, 35 served, then the host answers 500 to everything for
    400 s. Five tables is not a wave by count, is not a majority of the database, and
    carries no 503 - so the count rule picks the 300 s per-table cap and abandons five
    healthy tables that the host will serve once it comes back.

    Only the probe distinguishes this from five dead tables: it asks tables this pass
    NEVER sent (here ``h36..h40``). All of them refused means the host, whatever code
    it chose; any of them served means the tables. Virtual clock: 400 s of waiting.
    """
    clock = [1_000.0]
    monkeypatch.setitem(TABLES, "ejaguiar1_stocks", [f"h{i}" for i in range(1, 41)])
    monkeypatch.setattr(time, "time", lambda: clock[0])
    monkeypatch.setattr(time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1, refuse_after=35, refuse_for=400.0)
    assert exit_code == 0, text
    # Nothing is abandoned: the five tables the window caught are exported after it.
    assert "8/8" in text, text
    assert "cap 300s" not in text, (
        "the count rule saw only five tables and applied the per-table cap to a "
        "host window; the probe was ignored: " + text
    )
    sql = gzip.decompress(
        base64.b64decode((tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").read_text())
    ).decode()
    for table in TABLES["ejaguiar1_stocks"]:
        assert f"INSERT INTO {table} " in sql, f"{table} was never exported: {text}"
    # The stale per-table excuse the window handed a HEALTHY table is withdrawn.
    assert "excused as per-table are re-tried" in text, (
        "a table excused as per-table inside the window was never re-tried: " + text
    )


def test_a_pass_that_steps_aside_resumes_at_a_table_it_never_sent(tmp_path, monkeypatch):
    """Every retry pass used to reopen on the table that had just refused.

    Run 51641287262 asked ``at_local_picks`` first in all seven passes: the pass steps
    aside, records the tables behind it as ``not attempted``, and the next pass rebuilt
    the queue in the same SHOW TABLES order - so the same table refused again and the
    tables behind it were never sent at all. A retry pass now charges only the tables it
    actually sends, and rotates ``todo`` so each pass spends its wave on a table nothing
    has been learnt about.

    Every one of the 40 tables here is dead, which is worse than the live database: nine
    rungs cannot reach all 40 either way. What they must not do is spend rungs re-asking
    the table they already opened on. Measured: ``origin/main`` sends 144 requests to
    these tables, reaches 7 of the 40, and asks one of them 48 times; with the rotation
    the same nine rungs reach 22 of the 40 and never ask any table more than 18 times.
    """
    monkeypatch.setattr(time, "sleep", lambda s: None)
    names = [f"s{i:02d}" for i in range(40)]
    monkeypatch.setitem(TABLES, "ejaguiar1_stocks", names)
    # Every table of every database is dead, so the cross-database probe cannot cut the
    # ladder short - the rungs are what this test measures.
    every_table = tuple(t for n in TABLES.values() for t in n)
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1, dead_tables=every_table)
    asks = collections.Counter(t for db, t in calls if db.endswith("stocks") and t in names)
    assert sum(asks.values()) > 40, text
    assert len(asks) > max(asks.values()), (
        f"the ladder sent {sum(asks.values())} requests but reached only {len(asks)} of the "
        f"{len(names)} dead tables, re-asking one of them {max(asks.values())} times: every "
        f"rung reopened on the table that had just refused\n{text}")
    assert "ejaguiar1_stocks: no tables exported" in text, text


def test_a_database_only_refusal_is_not_waited_out_as_a_host_window(tmp_path, monkeypatch):
    """A database refusing its own tables is not a host window, and must not be slept on.

    Run 51641287262: stocks exported 79 of 477 tables, then every stocks table answered
    500 while the NEXT database exported normally 430 s later. Every probe candidate was
    a stocks table, so the ladder spent 1710 s of its 1800 s cap waiting for a host that
    was serving - ``retrying 12 table(s) ... after a 480s pause`` and then
    ``still failing on 5xx after 1710s of waiting (cap 1800s)``. Asking ONE table of
    another database settles it in two cheap requests instead.
    """
    monkeypatch.setattr(time, "sleep", lambda s: None)
    monkeypatch.setitem(TABLES, "ejaguiar1_stocks", [f"h{i}" for i in range(1, 13)])
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1, dead_tables=tuple(TABLES["ejaguiar1_stocks"]))
    assert "is being served right now" in text, text
    assert "this database's own tables are refusing, not the host" in text, text
    # The probe really asked a different database and it landed - cheaply. A probe that
    # spends a real export's 620 s asking one table is the budget loss it exists to stop,
    # so every sub-620 request in the run belongs to one: a 60 s list, then a 120 s table,
    # once per attempt at this database (its deferred re-run probes again).
    probe_to = [to for to in _run_export.last_timeouts if to < 620]
    assert probe_to and probe_to == [60, 120] * (len(probe_to) // 2), (
        f"the cross-database probe did not stay within its own budget: {probe_to}")
    assert any(db != "ejaguiar1_stocks" and t != "<list>" for (db, t) in calls), calls
    # The ladder kept the SHORT cap and stopped there, instead of sleeping 480 s twice
    # for a host that was serving the whole time. Run 51641287262's give-up line was
    # `still failing on 5xx after 1710s of waiting (cap 1800s)`; this one must name the
    # 300 s cap and must have stopped within the first three rungs.
    gave_up = re.search(r"still failing on 5xx after (\d+)s of waiting "
                        r"\(cap (\d+)s, while other databases were being served\)", text)
    assert gave_up, text
    assert int(gave_up.group(2)) == 300, (
        f"a database-scoped refusal kept the long ladder: cap {gave_up.group(2)}s")
    assert int(gave_up.group(1)) < 400, (
        f"the ladder waited {gave_up.group(1)}s on a database whose own tables refuse")
    assert "after a 480s pause" not in text, text
    # The rest of the export is untouched, and the run says what it lost.
    assert "ejaguiar1_stocks: no tables exported" in text, text
    assert "ejaguiar1_deals: 2/2 tables" in text, text
    assert exit_code == 0, text


def test_a_large_database_is_exported_one_table_at_a_time(tmp_path, monkeypatch):
    """Run 51656031176 (2026-12-24): two lanes on `ejaguiar1_stocks` killed the vhost.

    The first wave of the 477-table stocks database was dispatched at 19:50:15 and
    `at_local_picks` answered HTTP 500 at 19:51:00 - 44.7 s later, with Apache's
    "mod_fcgid: error reading data from FastCGI server", which is a killed child and
    not a PHP error. /fc/api/ping.php then answered 500 until 19:59:10, while
    tdotevent.ca on the same server stayed 200. The health probe added earlier held
    for 9 consecutive probes - it correctly refused to push into a dead site, but it
    cannot revive a dead FastCGI pool, so the load that kills it has to go.

    A database at or above BIG_DB_TABLES therefore exports on ONE lane regardless of
    EXPORT_MAX_WORKERS, and the run says so instead of doing it silently.
    """
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    peak: dict = {}
    stock = [f"t{i}" for i in range(130)]
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=4, inflight=peak, stock_tables=stock)
    assert exit_code == 0, text
    assert "8/8" in text, text
    assert peak["max"]["ejaguiar1_stocks"] == 1, (
        f"a {len(stock)}-table database ran {peak['max']['ejaguiar1_stocks']} lanes")
    assert "130 tables >= 120; one lane for this database" in text, text
    # Concurrency still applies where it is safe: a small database is not serialised
    # by the rule, so the export does not lose the speed the 45-minute cap needs.
    assert peak["max"]["ejaguiar1_deals"] > 1, peak


def test_a_production_sized_database_keeps_the_parallel_lane_rule(tmp_path, monkeypatch):
    """The threshold is a table COUNT, not a database name.

    `ejaguiar1_sportsbet` has 50 tables and exports cleanly in 24 s with 2 lanes;
    `ejaguiar1_stocks` has 477 and kills the pool. Pinning the limit to the count keeps
    a renamed or newly-large database safe without a list of names to maintain.
    """
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    peak: dict = {}
    text, calls, exit_code, _ = _run_export(tmp_path, monkeypatch, workers=2, inflight=peak)
    assert exit_code == 0, text
    # The fixture's stocks database has 5 tables - under the threshold, so parallel.
    assert peak["max"]["ejaguiar1_stocks"] > 1, peak
    assert "one lane for this database" not in text, text
