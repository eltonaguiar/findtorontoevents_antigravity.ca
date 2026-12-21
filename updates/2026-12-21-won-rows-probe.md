# Read-only probe for WON rows in trading_picks

**Date:** 2026-12-21
**Workflow:** `.github/workflows/ops-won-rows-probe.yml` (`workflow_dispatch` only)

## What was unknown

`DB Freshness Guardian` run 50888827564 (20:12Z) failed on `status_standardization`
with `2 non-canonical status row(s) in trading_picks (WON=2)`. The hourly sweep
(`tools/standardize_statuses.py --apply`, run 50886260174 at 20:01Z) found nothing to
fix, so both rows were written after 20:01Z. Reading the code on `main` did not say
which writer produced them: PR #2514 (c20cc1d8) removed the `WON` label from
`audit_trail/mysql_client.py::mysql_close_trade`, and `alpha_engine/mysql_trading_sync.py`
routes every upsert through `pick_to_row`, which converts `WON` before writing. That
was established by reading the code, not by querying the table.

No direct database client on the workstation can reach the stocks database, so the
rows themselves (which `source_system` they carry, and when they were created and
closed) had not been observed.

## What the probe does

The workflow runs on a GitHub-hosted runner with the same database environment mapping
as `db-freshness-guardian.yml` and prints:

1. the `trading_picks` column names (`SHOW COLUMNS`), so `updated_at` is selected only if it exists;
2. up to 20 rows with `status='WON'`, newest first: `id, symbol, strategy, source_system,
   status, exit_reason, pnl_pct, created_at, closed_at` (and `updated_at` when present);
3. `SELECT status, COUNT(*) FROM trading_picks GROUP BY status`;
4. the newest 5 `TP_HIT` rows for each `source_system` seen on the `WON` rows, for comparison.

It runs `SELECT` and `SHOW` statements only: nothing in the database is inserted,
updated or deleted. No credential value is printed. The job exits 0 whatever the rows
show, so the result is read from its log rather than from a pass/fail status.

## Dispatching

```
gh workflow run ops-won-rows-probe.yml -R eltonaguiar/findtorontoevents_antigravity.ca --ref main
```
