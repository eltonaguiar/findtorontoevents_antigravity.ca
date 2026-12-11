# 2026-12-11 — analyst-tracker: stop exporting zeros from an empty DB

## What was broken

The hourly `validate-prices` job (`.github/workflows/analyst-tracker.yml`, cron `28 * * * *`)
publishes a red run every hour, and it had already zeroed the published exports on `main`:

| file | value on `main` (13:35Z) |
|------|--------------------------|
| `predictions/data/analyst_leaderboard.json` | `total_analysts: 0`, `total_predictions: 0` |
| `predictions/data/analyst_active_calls.json` | `total_active: 0` |
| `predictions/data/leaderboard.json` | `total_predictors: 0`, `total_predictions: 0` |
| `predictions/data/active_predictions.json` | `[]` |

Root cause: `predictions/data/predictions.db` matches the repo's `*.db` gitignore, so it is never
committed and the scheduled job checks out **no database**. Both export paths then wrote a
zero-row snapshot over the committed JSON:

1. `validation/price_validator.py` → `validate_all()`: with no active predictions it calls
   `_export_prediction_jsons(conn, [])` unconditionally.
2. The workflow's separate "Export analyst JSON" step re-ran the same exporters from the same
   empty DB.

`predictions/check_export_stubs.py` (added for issue #2119) then correctly failed on the five
zeroed files — that is the red you see every hour, and it is the guard working, not the bug.

## What changed

- `validate_all()` now counts rows in `predictions`. If the DB is empty (fresh runner) it logs
  that and returns `{"validated": 0, "closed": 0, "skipped": "empty_db"}` **without writing any
  export**. A real DB whose picks are all closed still exports normally, so genuine
  "no open calls" updates are unaffected.
- Removed the redundant "Export analyst JSON" workflow step: `validate_all()` already exports, and
  the extra step was the second zeroing path.
- `tests/test_price_validator_empty_db.py` pins both behaviours (empty DB → no write; 42 rows and
  no open picks → still writes `[]`).

## Verified

- `python -m pytest tests/test_price_validator_empty_db.py -q` → 2 passed.
- `python -c "import py_compile; py_compile.compile('predictions/validation/price_validator.py', doraise=True)"`.
- Workflow YAML re-parsed after removing the step (job still has the guard before the commit).

## Not fixed here (deliberate)

The hourly job cannot validate anything until the DB survives between runs. Persisting it means
either committing a binary `*.db` every 4 hours or moving the tracker to an external store —
a product decision, not a bug fix. The 4-hourly `scrape-analysts` job does persist state by
committing its JSON exports, so published data still refreshes on that cadence.

## Follow-up

After merge, dispatch `analyst-tracker` with `mode: scrape` to repopulate the zeroed exports,
then confirm the next hourly run is green with `check_export_stubs.py` reporting OK.
