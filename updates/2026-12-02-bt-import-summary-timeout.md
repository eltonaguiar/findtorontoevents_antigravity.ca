# backtest-trades-import: the post-insert summary timed out on a 32.7M-row COUNT(*)

**Date:** 2026-12-02
**File:** `audit_trail/import_backtest_trades.py`
**Run:** `46802108515`

## Symptom

After the credential fix the import finally authenticated and wrote its data:

```
before: max(id)=32733724
INFO:   Inserted 3052 trades
INFO:   Inserted 271 runs
```

then failed in the summary section, **after the writes**:

```
pymysql.err.OperationalError: (2013, 'Lost connection to MySQL server during query (timed out)')
  File ".../audit_trail/import_backtest_trades.py", line 821, in main
    cur.execute("SELECT COUNT(*) FROM bt_backtest_trades")
```

## Cause

The summary block ran `SELECT COUNT(*)` over `bt_backtest_trades` (32.7M rows) and two
`GROUP BY` aggregates over the same table on the 50webs host, against a 60-second
`read_timeout`. A full-table count there exceeds the timeout, so a *diagnostic* step killed
a job whose actual work had already committed.

## Fix

The summary is now non-fatal and cheap:

- totals come from `information_schema.TABLES.TABLE_ROWS` — instant and approximate, and
  the print lines now say so;
- each aggregate runs through `_summary()`, which sets `max_execution_time = 20000` (ms) so
  the server aborts a slow query itself, and catches any error to print
  `[summary unavailable] ...` instead of raising.

Data integrity is unaffected: the inserted-row counts printed above the totals remain exact
(`trades_inserted` / `runs_inserted` come from the insert itself, not from a scan).

## Verification

- `py_compile` clean; AST confirms `_summary` is defined and no stale
  `top_runs = cur.fetchall()` remains.
- Only one file changed.
- Live proof: the next dispatch must reach `IMPORT COMPLETE` and let the post-flight delta
  step run (it was skipped on every previous attempt because `Import` failed).
