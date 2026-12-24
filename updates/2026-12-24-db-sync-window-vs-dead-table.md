# db-sync: a 500 wave over a whole database is a host window, not a dead table

**Date:** 2026-12-24
**Workflow:** `.github/workflows/db-sync-to-mirror.yml` (export step)
**Failing run:** [51635681658](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/51635681658) — `failure`, 17:35:31Z → 17:47:00Z

## What was broken

The run exported **7/8 databases** and left `ejaguiar1_stocks` at **79 of 477 tables**, with 398 tables
reported as failed — then gave up with **51 of its 90 minutes of export budget unspent**.

The step already knew that a `503` means "the host is refusing everything, wait it out" and that a `500`
means "one request the host gave up on, cap the wait". It decided between them with the status code
alone:

```python
host_wide = any(last_code.get(t, 0) >= 503 for t in todo)
...
cap = MAX_WAIT_S if host_wide else MAX_WAIT_500_S   # 1800 s vs 300 s
```

This host answered **`500` for every request for ~7 minutes and never once sent `503`**, so every
refusal was read as the table's own and the ladder capped at 300 s.

The step's own log shows the window is the host's, in three independent ways:

| Time | Evidence |
|---|---|
| 17:37:04 | `1/2 answered 5xx, 1 lane(s), idling 10s` — the whole first wave refused |
| 17:37:15 | probes at 1/4, 1/2 and 3/4 of the 477 unsent tables (`fx_algorithms`, `lm_smart_consensus`, `portfolio_comparisons`) **all** answered 500 |
| 17:42:58 | the **next database**, `ejaguiar1_tvmoviestrailers`, was refused by the same host; it idled 30 s + 60 s and then exported **15/15** at 17:44:29 |

The last row is decisive: a different database's request was refused minutes after stocks was declared
dead, and that same host served it in full once the window closed. Nothing about those 397 stocks tables
was ever learned.

The arithmetic that ended the export:

```
rungs waited:  30 + 60 + 120 = 210 s
next rung:     240 s
210 + 240 > 300 (MAX_WAIT_500_S)  ->  give up at 432 s of a 3600 s budget
```

## What changed

`WINDOW_TABLES` (default 8, overridable with `EXPORT_WINDOW_TABLES`) plus a count of the tables **nothing
has been learned about** — the ones that are still retryable and not already classified as per-table 500s:

```python
WINDOW_TABLES = int(os.environ.get('EXPORT_WINDOW_TABLES', '8'))
...
window = len([t for t in todo if t not in per_table_500]) > WINDOW_TABLES
cap = MAX_WAIT_S if (host_wide or window) else MAX_WAIT_500_S
```

The signal is the **size of the unproven set**, not the status code. A handful of 500s is a few tables
misbehaving and keeps the short cap (which is what `at_local_picks` deserves — it answers 500 on every
attempt of every run); several hundred is the host, and the long window is the only cure. Tables already
proven to fail on their own are excluded from the count, so a database with 400 healthy tables and 3 dead
ones still gets the short cap on those 3.

The give-up line now reports `answered 500 not 503` only when neither condition held, so a run that waited
a 500-shaped window is not logged as if it had abandoned one.

## Verification

`tests/test_db_sync_export_budget.py` (14 tests, was 12):

- `test_a_500_wave_over_the_whole_database_is_read_as_a_host_window` — 12 stocks tables all answering 500
  must show `cap 1800s` and must **not** show `cap 300s`. **Fails on the pre-change workflow** (`cap 300s`
  is printed and the run ends `still failing on 5xx`); passes after.
- `test_a_host_window_that_closes_is_waited_out` — the same 12 tables refuse the first 20 requests of the
  run and then serve. Pre-change: `7/8`, stocks partial. After: `8/8` and every table present in the dump.
- `test_a_permanently_dead_table_does_not_cost_the_rest_of_its_database` and
  `test_a_real_refusal_window_is_still_waited_out` still pass unchanged, so the per-table path and the
  all-dead path were not disturbed.

```
python -m pytest tests/test_db_sync_export_budget.py -q
14 passed

python -m pytest tests/test_db_sync_export_budget.py tests/test_db_sync_import_failfast.py \
    tests/test_db_sync_verify_retry.py tests/test_db_export_runner_modes.py \
    tests/test_db_sync_ftp_credential_pairing.py -q
33 passed, 6 skipped (no php binary on this runner)
```

## Windows test-harness fixes made alongside

Running this suite on a Windows checkout turned up two harness defects that made 8 of 12 tests fail for
reasons unrelated to the workflow:

1. Substituting `str(tmp_path / "db_sync")` into the Python heredoc produced
   `f"C:\Users\...\{dbname}.b64gz"` → `SyntaxError: (unicode error) ... truncated \UXXXXXXXX escape`.
   Now `_dump_dir()` returns `.as_posix()`, which is also what bash needs for the shell preamble.
2. The shell preamble ran under whatever `bash` is on PATH — on Windows that is usually WSL's, which maps
   `C:/...` into its own filesystem, exits 0, and creates nothing the tests can read. `_bash()` prefers
   Git-for-Windows bash on Windows and plain `bash` elsewhere (CI is Linux).

`tests/test_db_export_runner_modes.py` imports `_dump_dir` for the same substitution.

## Not fixed here

The export is only complete when it is *complete*: `at_local_picks`, `at_local_pnl_backfill_log` and
`at_permutation_picks` still answer 500 on every attempt, so even a closed window leaves
`ejaguiar1_stocks` partial unless those three tables are repaired or dropped on the source host. They sit
first in `SHOW TABLES` order, which is why the pass opens on them.
