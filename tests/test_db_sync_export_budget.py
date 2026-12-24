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
import gzip
import io
import json
import re
import subprocess
import textwrap
import time
import urllib.error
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


def _export_step() -> str:
    """The export step's shell script, dedented, up to the python heredoc."""
    text = _workflow_text()
    start = text.index(EXPORT_STEP)
    block = text[start:]
    m = re.search(r"run: \|\n(.*?)\n[ \t]*python3 - <<'PYEOF'", block, re.S)
    assert m, "the export step no longer runs a <<'PYEOF' python block"
    return textwrap.dedent(m.group(1))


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
                stale_dumps=(), dead_tables=(), refuse_after=None, refuse_for=0.0):
    """Execute the workflow's real export block against a fake export endpoint.

    ``whole_dump=True`` makes the endpoint behave like the real
    ``scripts/db_export_runner.php``: it accepts no ``table=`` parameter and
    always answers with the whole database under ``dumps[dbname]``.

    ``stale_dumps`` plants files where an earlier run on the same (reused,
    self-hosted) runner would have left them, before the step's own shell
    preamble runs.

    ``dead_tables`` makes the endpoint answer HTTP 500 for those tables on every
    attempt, which is what ``at_local_picks`` does on the live host.

    ``refuse_after`` / ``refuse_for`` model a refusal WINDOW: once that many tables
    have been served, everything answers HTTP 500 for ``refuse_for`` seconds of the
    caller's (normally virtual) clock, then the host serves again. The tables differ
    from ``dead_tables`` in exactly the way the live host's do - they work again
    later - which is why only the wait can tell them apart.
    """
    calls: list[tuple[str, str]] = []
    timeouts: list[object] = []
    served_tables = 0
    window_close: list[float | None] = [None]

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        db = q["db"][0]
        table = q.get("table", ["<list>"])[0]
        nonlocal served_tables
        calls.append((db, table))
        timeouts.append(timeout)
        if table in dead_tables:
            raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
        # The window opens only once the host has proved it can serve, which is what
        # run 51635681658 looked like: a healthy start, then 500 on everything.
        if table != "<list>":
            if window_close[0] is None and refuse_after is not None \
                    and served_tables >= refuse_after:
                window_close[0] = time.time() + refuse_for
            if window_close[0] is not None and time.time() < window_close[0]:
                raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
            served_tables += 1
        if whole_dump:
            body = b"".join(f"INSERT INTO {t} VALUES (1);\n".encode() for t in TABLES[db])
            payload = {
                "status": "ok",
                "exported": [db],
                "errors": [],
                "dumps": {db: base64.b64encode(gzip.compress(body)).decode()},
            }
            return _Resp(json.dumps(payload).encode())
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
    preamble = _export_step().replace("/tmp/db_sync", str(tmp_path / "db_sync"))
    subprocess.run(["bash", "-euo", "pipefail", "-c", preamble], check=True,
                   cwd=tmp_path, capture_output=True, text=True)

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


def test_a_500_refusal_window_is_waited_out_not_abandoned(tmp_path, monkeypatch):
    """Run 51635681658 exported 79 of 477 stocks tables and left 3168s unspent.

    The host did not say 503. It answered 500 to every request for 7m25s - its own
    way of saying "everything is refused right now" - and came back to serve 15 of
    15 ``tvmoviestrailers`` tables three seconds after the stocks pass gave up. The
    ladder's cap is chosen from the status code (``>= 503`` means a whole-host
    window, anything else a per-table failure), so a 500 window spent at most
    ``MAX_WAIT_500_S`` = 300 s and then abandoned a database that was 83 % done
    while its own budget still had 53 minutes in it.

    The cap cannot simply be raised: a table that is permanently dead, on a host
    that is demonstrably serving, must still cost seconds, not the whole budget -
    which is what ``test_a_permanently_dead_table_does_not_cost_the_rest_of_its_database``
    and the short-cap case below pin. The cap has to be selected on EVIDENCE, so a
    probe of a table this pass never sent is what decides: refused means a window,
    served means the table was the problem.

    Virtual clock: the window is 400 s of waiting, which costs milliseconds here.
    """
    clock = [1_000.0]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    monkeypatch.setattr(time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    text, calls, exit_code, _ = _run_export(
        tmp_path, monkeypatch, workers=1,
        refuse_after=2, refuse_for=400.0)
    assert exit_code == 0, text
    # Every database still lands, and the window is reported as a wait, not as a
    # pile of broken tables.
    assert "8/8" in text, text
    assert "still failing on 5xx" not in text, (
        "the export abandoned the database while its own budget still had room: " + text
    )
    # The point of the test: the healthy tables deferred by the window are exported.
    sql = gzip.decompress(
        base64.b64decode((tmp_path / "db_sync" / "ejaguiar1_stocks.b64gz").read_text())
    ).decode()
    for healthy in ("h1", "h2", "h3", "h4", "h5"):
        assert f"INSERT INTO {healthy} " in sql, (
            f"{healthy} was dropped by the window and never retried: {text}"
        )
    # The window has to be reported as a wait that was served, not as a cap that ran
    # out: `cap 300s` is the line run 51635681658 printed while abandoning 397 tables.
    assert "retrying" in text, text
    assert "cap 300s" not in text, (
        "the ladder still applied the per-table cap to a whole-host window: " + text
    )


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
    code = _export_code().replace("/tmp/db_sync", str(tmp_path / "db_sync"))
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
