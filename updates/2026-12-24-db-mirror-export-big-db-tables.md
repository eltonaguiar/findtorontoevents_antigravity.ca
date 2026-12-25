# DB mirror export: carry #2690's BIG_DB_TABLES=120 one-lane rule into the Python exporter

Card: Home-136. Branch: `fix/db-mirror-export-big-db-tables`.

## What was broken

PR #2690 patched the old PHP/web export runner (`scripts/db_export_runner.php` plus an
inline Python block in `db-sync-to-mirror.yml`) so that a database with at least
`BIG_DB_TABLES = 120` tables exported on ONE lane regardless of `EXPORT_MAX_WORKERS`.
It was a table COUNT, not a name list: `ejaguiar1_stocks` (477 tables) is where the
shared host's FastCGI pool died under concurrent requests, while the smaller databases
(60/58/50/2 tables) kept their parallelism.

PR #2709 replaced that whole path with `tools/db_mirror_export.py`, running on the
self-hosted runner, and deleted `scripts/db_export_runner.php`. The Python exporter
exported tables strictly serially (`for table, size in plan` at line 334, inside
`for db in args.databases` at line 505): it had no parallel lanes at all, and no
`BIG_DB_TABLES` constant or big-DB test. #2690's rule was therefore never carried
over to the code that now does the export.

## What changed

- **`tools/db_mirror_export.py`**
  - `MAX_WORKERS = int(os.environ.get("EXPORT_MAX_WORKERS", "2"))` and
    `BIG_DB_TABLES = int(os.environ.get("EXPORT_BIG_DB_TABLES", "120"))` — the same
    names and defaults as #2690's workflow constants.
  - `database_workers(table_count, max_workers=MAX_WORKERS, big_db_tables=BIG_DB_TABLES)`:
    returns `1` when `table_count >= big_db_tables`, else `max(1, max_workers)`.
    This is exactly #2690's `db_workers = 1 if len(tables) >= BIG_DB_TABLES else MAX_WORKERS`.
  - `export_database(..., workers=1, connect_fn=None, big_db_tables=BIG_DB_TABLES)`:
    after `table_plan`, it computes the lane count; a big database is pinned to one
    lane and the run prints #2690's line verbatim:
    `   <db>: <N> tables >= 120; one lane for this database`.
    Small databases can use up to `workers` lanes from a `ThreadPoolExecutor`; every
    lane has its own MySQL connection (mysql-connector's pure-Python protocol is not
    thread-safe), obtained via `connect_fn` and closed on exit. Results are still
    consumed and written in plan order, so the dump's table order stays deterministic.
    Single-lane mode is byte-for-byte the old serial path on the connection passed in.
  - `main` passes `workers=MAX_WORKERS` and a `_connect_one` closure, and `connect`
    now takes `read_timeout` (set to `--table-timeout-s`), because `signal.setitimer`
    (the per-table hard timeout) only exists on the main thread.
  - `_alarm` now checks `signal.ITIMER_REAL` exists as well as `setitimer` and
    main-thread, so parallel lanes do not crash on a signal-less environment.
- **`tests/test_db_mirror_export.py`** — #2690's two big-DB tests retargeted at
  `export_database`, plus the lane-helper tests:
  - `test_database_workers_pins_a_big_database_to_one_lane` (120/130/477 -> 1;
    119/50/0 keep the ceiling; `BIG_DB_TABLES == 120`),
  - `test_a_large_database_is_exported_one_table_at_a_time` (130 tables, workers=4:
    peak concurrency 1, `130 tables >= 120; one lane for this database` printed,
    all 130 tables exported),
  - `test_a_production_sized_database_keeps_the_parallel_lane_rule` (50 tables,
    workers=2: peak concurrency > 1, no one-lane message),
  - `test_parallel_lanes_open_their_own_connection_and_close_it`,
  - `test_a_small_database_without_connect_fn_stays_on_the_given_connection`,
  - `test_a_big_database_with_workers_above_one_still_opens_no_extra_connections`,
  - `test_table_timeout_alarm_only_arms_on_the_main_thread`,
  - `test_connect_only_passes_read_timeout_when_asked`.
- `scripts/db_export_runner.php` is NOT reintroduced.

## Verified

- `python -m pytest tests/test_db_sync_export_budget.py tests/test_db_mirror_export.py tests/test_db_sync_tmp_reaper.py -q`
  -> **44 passed** (36 on main before this change + 8 new).
- `python -m pytest tests/test_db_sync_*.py tests/test_db_mirror_export.py tests/test_db_import_runner_nonce.py -q`
  -> **102 passed**.
- `ruff check tools/db_mirror_export.py tests/test_db_mirror_export.py` -> rc 0.
- `actionlint -shellcheck= .github/workflows/db-sync-to-mirror.yml .github/workflows/db-sync-tmp-reaper.yml`
  -> rc 0 (no workflow was changed).
- `python -m py_compile tools/db_mirror_export.py tests/test_db_mirror_export.py` -> ok.
