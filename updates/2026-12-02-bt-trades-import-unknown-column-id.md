# backtest-trades-import died on `Unknown column 'id'` before it could import

**Date:** 2026-12-02
**Files:** `.github/workflows/backtest-trades-import.yml`, `tools/bt_trades_progress.py` (new)
**Surfaced by:** run `46800251999`, 2026-12-02T03:07Z

## Symptom

The workflow's first data step failed, so `Import` was **skipped**:

```
File ".../pymysql/err.py", line 154, in raise_mysql_exception
pymysql.err.OperationalError: (1054, "Unknown column 'id' in 'field list'")
##[error]Process completed with exit code 1.
```

Step: `Pre-flight — record MAX(id)`.

## Cause

The pre-flight and post-flight both hard-code the column:

```sql
SELECT MAX(id), (SELECT imported_at FROM bt_backtest_trades ORDER BY id DESC LIMIT 1)
```

They connect with `tools.db_env.get_backtests_creds()`, i.e. the `ejaguiar1_backtests`
database. `ejaguiar1_stocks.bt_backtest_trades` does have `id` (verified: `id,
backtest_run_id, source_db, source_table, symbol, asset_class, direction, strategy,
entry_price, exit_price, take_profit, stop_loss, entry_time, exit_time, ...`), but the
database the workflow actually opens answers 1054, so that copy is keyed differently.

I could not read the `ejaguiar1_backtests` schema from this host — every attempt returns
`InternalError: Packet sequence number wrong` — so the fix does not guess the column name.

## Fix

`tools/bt_trades_progress.py` resolves an ordering marker at runtime from
`information_schema`:

1. `id`, when present (byte-identical behaviour to the old query on the schema the
   workflow assumed);
2. otherwise the `auto_increment` column;
3. otherwise a single-column primary key;
4. otherwise `COUNT(*)`, which still moves monotonically for an append-only import.

Both steps now call `read_progress()` and the post-flight compares marker *values*
carrying their kind, so a `count` delta and a `max` delta are never confused. A negative
delta fails the step (`lost rows during import`); zero remains a legitimate outcome
because the importer is idempotent.

`max_imported` output is dropped — it was logging only (no consumer), and it was produced
by the same `ORDER BY id` that fails without an `id` column.

## Verification

- Pure resolution logic unit-tested against six schema shapes: `id` present,
  auto_increment only, single-column PK, composite PK, no id/no PK, and `id` present
  without being the PK. All pass; an empty column list raises `ValueError`.
- Workflow re-parsed with `yaml.safe_load`; both inline heredocs pass `py_compile`;
  step order unchanged (`Pre-flight -> Dry run -> Import -> Post-flight`).
- Live: dispatched with `dry_run=true`, which still runs the pre-flight. See the run log
  for the resolved marker (`before: max(...)` or `before: count(*)=...`).

## Why it matters

`bt_backtest_trades` is what `db-freshness-guardian` measures for the `backtests` check
(threshold 2880 minutes). The freshness board is currently GREEN at 11.7 minutes stale,
but that is from rows already in the table; this importer — the writer that should add
more — could not get past its own pre-flight. Left alone, freshness flips RED again inside
48 hours.
