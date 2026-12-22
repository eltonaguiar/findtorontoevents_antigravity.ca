# backfill_missing_sources: a slow inventory query must not red a completed backfill

## What was broken

`backfill.yml` run `50955805581` (2026-12-22T02:38:24Z, GitHub-hosted) failed, but the
backfill itself succeeded:

```
--- Claude Gainer ML ---
  Inserted: 2
--- Super Signals ---
  Inserted: 18
--- Regime Terminal ---
  Inserted: 8
--- Genome DNA ---
  Inserted: 0
--- Predictions Engine ---
  Inserted: 0
```

Then, 65 s after the step started:

```
pymysql.err.OperationalError: (2013, 'Lost connection to MySQL server during query (timed out)')
##[error]Process completed with exit code 1
```

Timeline: step started `02:39:13`, traceback `02:40:18` — the 60 s `read_timeout`
(`audit_trail/backfill_missing_sources.py`, `read_timeout = 60`) firing on the final

```sql
SELECT source_system, COUNT(*) FROM at_local_picks GROUP BY source_system ORDER BY 2 DESC
```

Because the connection uses `autocommit=True`, the 28 inserted rows were **already
durable**. The run went red over a cosmetic summary report, which reported a
completed backfill as a failure and hid the real result.

## What changed

`_print_inventory()` no longer propagates failures. It:

- returns normally (printing the header) when it cannot connect;
- returns normally when the `GROUP BY` does not finish, printing the exception type
  and the note that the inserted rows are committed and only the summary is missing;
- still prints per-system rows and `TOTAL` on the happy path;
- still closes its connection.

The failure is **swallowed loudly** — the reason is printed, so a reader sees the
summary is missing rather than silently absent.

## Verification

`tests/test_backfill_inventory_nonfatal.py`, 4 tests with a stubbed `pymysql` (no
driver, no network):

| test | pins |
|---|---|
| `test_inventory_timeout_does_not_raise` | the exact 50955805581 shape: timeout on the group-by, 28 rows already committed |
| `test_inventory_connect_failure_does_not_raise` | a report that cannot connect also does not fail the run |
| `test_healthy_inventory_still_reports_rows` | happy path unchanged: per-system rows + TOTAL, connection closed |
| `test_inventory_failure_is_not_silent` | swallowing must be loud — the exception type is printed |

Negative control: against the original unguarded function **3 of 4 fail**
(`TimeoutError: timed out`, `OSError: connection refused`); with the fix all 4 pass.
`python -m py_compile` is clean.

## Not fixed here

The query is genuinely slow on the shared host: a `GROUP BY source_system` over
`at_local_picks` exceeding 60 s. Making the failure non-fatal stops it from masking
backfills, but the scan itself is still slow. A covering index on
`(source_system)` — or counting from the per-source results already in hand
instead of re-scanning the table — would remove the slowness. Left to the owner
because it needs the live schema.
