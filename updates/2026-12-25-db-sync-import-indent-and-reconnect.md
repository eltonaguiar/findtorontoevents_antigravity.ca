# db-sync first scheduled run: import step IndentationError + export reconnect

Date: 2026-12-25
Run: 51744465525 (`DB Sync: findtorontoevents.ca  torontoevent.net`, schedule, main `9b6c1c2e`, 07:05:10Z -> 07:11:03Z, failure)

## What happened

The first scheduled run after #2747 (the BIG_DB_TABLES one-lane rule in the on-runner
exporter) and #2754/#2756 got through checkout, deploy of the import runner, preflight,
export and upload, and then failed in two independent places.

### 1. Import databases into torontoevent.net: IndentationError (blocking, every run)

```
Importing databases into torontoevent.net (file mode)...
  File "<stdin>", line 62
    result = json.loads(raw)
IndentationError: unexpected indent
```

In `.github/workflows/db-sync-to-mirror.yml` the Import step's `python3 - <<'PYEOF'`
block has three lines indented four spaces deeper than their neighbours (lines 459-461 on
main):

```
                      status, raw = call(url, timeout=300)
                      print(f"  HTTP {status}, {len(raw)} bytes")
                          result = json.loads(raw)
                          # Print full response for debugging
                          print(f"  Response: {json.dumps(result)}")
                      break
```

Introduced by #2709 (`fa56df4d20a97`, 2026-12-24 23:38:31Z) when the old
`with urllib.request.urlopen(...) as resp:` block was replaced by `call(...)`: the new
`status, raw` / `print` lines were put at the right depth but the four body lines kept the
deeper indentation. The export step had already written `/tmp/db_sync/*.b64gz`, so the
Import step never ran a single import: the mirror was not updated by this run.

Fix: dedent those three lines by four spaces. No behaviour change.

### 2. Export: one dropped MySQL session failed the rest of the database (306 tables)

The export log shows `ejaguiar1_stocks` exported 101 tables (including the 2.35M-row
`crypto_ohlcv`), and then every remaining table failed with:

```
ejaguiar1_stocks: partial - ejaguiar1_stocks.crypto_patterns: OperationalError: MySQL Connection not available; ...
##[warning]ejaguiar1_stocks: 306 table(s) failed (...)
```

`tools/db_mirror_export.py`'s `export_database()` uses one connection per lane and never
replaces it: once the 50webs session is dropped (server-side idle/timeout), every
subsequent table on that lane fails with `OperationalError("MySQL Connection not
available")`. The same run exported `ejaguiar1_tvmoviestrailers` normally right after on
a fresh connection, so the host was reachable - the session, not the host, was dead.

Fix in `tools/db_mirror_export.py`:
- `_is_connection_error(exc)` classifies dropped-socket errors
  (`OperationalError`/`InterfaceError`, `ConnectionError`, `TimeoutError`,
  `ReadTimeoutError`, `WriteTimeoutError`) and excludes MySQL auth/privilege errors
  (errno 1044, 1045, 1049) which a reconnect cannot fix.
- `_fetch_one()` retries a table once after a connection error: the lane connection is
  closed and dropped (`_drop_lane_conn()`), a fresh one is opened via `connect_fn`
  (single-lane mode now also uses `connect_fn` for that reconnect), and the table is
  retried. The report carries a `reconnects` counter, printed by `_summarise()`.
- A table that fails twice is still reported in `errors`, so a truly dead host is not
  hidden.

## Tests

`tests/test_db_mirror_export.py` (+5):
- `test_a_dropped_connection_is_reopened_and_the_table_retried`
- `test_a_dead_connection_that_stays_dead_is_reported_once`
- `test_a_non_connection_error_is_not_retried`
- `test_an_auth_error_is_not_retried`
- `test_a_big_database_reconnects_on_its_single_lane` (130 tables, lanes forced to 1)

`tests/test_db_sync_workflow_python_syntax.py` (new, 5 tests): compiles every
`python3 - <<'PYEOF'` block in `.github/workflows/db-sync-to-mirror.yml`; fails on main
today with `'Import databases into torontoevent.net' heredoc (run line 3) does not
compile: IndentationError: unexpected indent at heredoc line 62`, passes with the fix.

Verified: `tests/test_db_mirror_export.py` 24 passed (4 new tests fail on origin/main);
all db-sync suites 98 passed; actionlint output identical to main (only pre-existing
shellcheck info notes).
