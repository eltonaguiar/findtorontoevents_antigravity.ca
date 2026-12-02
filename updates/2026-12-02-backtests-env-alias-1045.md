# backtest-trades-import: 1045 because the importer's env names were never exported

**Date:** 2026-12-02
**File:** `.github/workflows/backtest-trades-import.yml`
**Run:** `46801086151` (dry-run dispatch after the marker fix)

## Symptom

```
INFO:   Total trades: 4781
Connecting to MySQL...
ERROR:   MySQL connection failed: (1045, "Access denied for user 'ejaguiar1_stocks'@'130.131.207.200' (using password: YES)")
ERROR:   Check AUDIT_DB_HOST/AUDIT_DB_USER/AUDIT_DB_PASS/AUDIT_DB_NAME env vars
```

## Cause

`audit_trail/import_backtest_trades.py` resolves its credentials as:

```python
DB_USER = os.getenv("BACKTESTS_DB_USER", os.getenv("AUDIT_DB_USER", "ejaguiar1_stocks"))
DB_PASS = os.getenv("BACKTESTS_DB_PASS", os.getenv("AUDIT_DB_PASS", "stocks"))
DB_NAME = os.getenv("BACKTESTS_DB_NAME", os.getenv("AUDIT_DB_NAME", "ejaguiar1_stocks"))
```

but the job exported `DB_USER_BACKTESTS` / `DB_PASS_BACKTESTS` / `DB_NAME_BACKTESTS` — the
words in the other order. None of the three looked-up names were present, so the importer
connected as `ejaguiar1_stocks` with the literal default password `"stocks"` and was
rejected. The pre-flight step passed because it goes through
`tools.db_env.get_backtests_creds()`, which understands the `DB_*_BACKTESTS` spelling —
which is exactly why the failure only appeared one step later.

## Fix

Three job-level aliases, reading the same secrets the workflow already used:
`BACKTESTS_DB_USER`, `BACKTESTS_DB_PASS`, `BACKTESTS_DB_NAME`. No new secret, no change to
the importer.

## Verification

- `yaml.safe_load` — all five keys present at job level (`BACKTESTS_DB_*` and the existing
  `DB_*_BACKTESTS`).
- Only the workflow file changed (`git diff --stat` = 1 file).
- Live proof is the next non-dry-run dispatch, which must reach `Import` and log a MySQL
  connection instead of 1045.

## Note on the preceding marker fix

Run `46801086151` still ran the pre-merge code (`headSha c3fcd772`): its pre-flight
succeeded with `before: max_id=32725092  max_imported_at=2026-12-02 02:58:00`. So the
`1054 Unknown column 'id'` seen at 03:07 was not reproducible 40 minutes later — a
transient/schema-shape difference on the `backtests` copy rather than a permanent missing
column. The schema-agnostic marker (#1300) is kept because it removes the assumption
entirely and behaves identically when `id` is present.
