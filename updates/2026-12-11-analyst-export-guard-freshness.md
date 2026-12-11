# 2026-12-11 — analyst-tracker export guard could never pass

## What was broken

After #2168 stopped the empty-DB export, the hourly `validate-prices` job still failed at
15:33Z:

```
##[error]analyst-tracker export guard failed:
##[error]  analyst_active_calls.json (key=total_active) is empty after export
##[error]  kol_leaderboard.json (key=total_kols) is empty after export
```

Two separate contract errors in `predictions/check_export_stubs.py`:

1. **`kol_leaderboard.json` is not this workflow's file.** It is written by the separate KOL
   scraper, its last write is `2026-04-03`, and it has no `total_kols` key at all (it uses
   `total_ranked`). Requiring it made the guard unpassable by construction.
2. **Zero is a legitimate value.** `analyst_active_calls.json` was freshly written at 15:27Z by
   the 15:12Z scrape with `total_active: 0` — true, because no analyst call is open right now.
   The guard treated `0` as "still a stub", so it failed a correct export.

## What changed

- `check_export_stubs.py` takes `--since <ISO>`: an empty export carrying an `updated_at` at or
  after that time was written by this run, so its zero is data, not a stub. Empty and stale (or
  an unparseable timestamp) still fails, which is the original #2118 protection. Without
  `--since` the guard stays strict.
- `kol_leaderboard.json` removed from `REQUIRED`, with a comment naming its real owner.
- The workflow records the run start in the `Run price validation` step, exports via a step that
  publishes the prediction row count (`n`), and runs the guard only when `n != 0` — nothing was
  exported, so there is nothing to verify.
- `tests/test_check_export_stubs.py`: 6 tests covering strict mode, fresh-vs-stale zero, the KOL
  file, populated exports and an unparseable timestamp.

## Verified

- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_check_export_stubs.py tests/test_price_validator_empty_db.py -q`
  → all passed.
- Workflow YAML re-parsed; `validate-prices` steps: checkout, setup, install, Run price
  validation, Export analyst JSON (skipped when the DB is empty), Guard, Commit.

## Remaining, unchanged

`predictions/data/predictions.db` is still not on `main` (HTTP 404), so the scheduled hourly job
still checks out no database and exports nothing. It is now green-instead-of-red for the right
reason, but it also does no work: the 4-hourly `scrape-analysts` run remains the job that
produces the data. Retiring the hourly cron is the follow-up decision recorded on COMS.
