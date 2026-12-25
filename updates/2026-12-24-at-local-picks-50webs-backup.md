# `ejaguiar1_stocks.at_local_picks` gets an off-host backup job (231.3M rows, 1.29 GB gz)

**Date:** 2026-12-24
**Workflow:** `.github/workflows/db-backup-email.yml` (FINDTORONTOEVENTS.CA Database Backups)
**New job:** `backup-stocks-50webs`
**Tools:** `tools/db_dump_restore_check.py` (extended: `--shard-table`)
**Tests:** `tests/test_db_dump_backtests.py` (29 offline tests)

## What was broken

`ejaguiar1_stocks.at_local_picks` on `mysql.50webs.com` had no off-host copy. It is the
largest table in the stocks database and it cannot go through the PHP one-request export path:
PR #2724 made `scripts/db_export_runner.php` decline tables over `EXPORT_MAX_TABLE_BYTES`
(256 MB) before holding a PHP child, so this table is declined by design on that path.

Measured on gx10 against `mysql.50webs.com:3306` (2026-12-24):

- **Rows: 231,126,622** (`SELECT COUNT(*)`, 93-95 s), not the 76.3M InnoDB estimate
  `SHOW TABLE STATUS` reports (76,333,858).
- **Size: 24,854 MB** catalogued (14.5 GB data + 11.6 GB index).
- **Sharding key: `PRIMARY KEY (id)`** single column, `id` 1..233,615,292,
  `AUTO_INCREMENT=233,615,338`. The dumper's keyed sharding needs exactly that.
- **Credentials:** the `ejaguiar1_stocks` account on `mysql.50webs.com` is the same user/password
  shape as the other 50webs accounts; in GitHub the secret chain used by 80 other stocks
  workflows is `secrets.DB_PASS_STOCKS || secrets.MYSQL_PASSWORD || secrets.DB_STOCKS_PASSWORD`,
  with `vars.DB_HOST_STOCKS` = `mysql.50webs.com`, `vars.DB_USER_STOCKS` =
  `ejaguiar1_stocks`, `vars.DB_NAME_STOCKS` = `ejaguiar1_stocks` (all verified present).

## What changed

1. **New job `backup-stocks-50webs`** in `db-backup-email.yml`, on `[self-hosted, gx10]`,
   `timeout-minutes: 150`:
   - preflight picks a scratch filesystem with at least 4096 MB free (`ATLP_DUMP_ROOT`,
     `RUNNER_TEMP`, `/dev/shm`) and pre-pulls `mysql:8.0` for the restore check;
   - `tools/godaddy_db_dump.py --per-table --tables at_local_picks --shard-tables at_local_picks
     --shard-rows 2000000` against `mysql.50webs.com` as `ejaguiar1_stocks`;
   - `tools/db_dump_restore_check.py --outdir ... --shard-table at_local_picks` to smoke-restore
     the first shard and reconcile the summed shard count against the live source;
   - uploads the shards (`db-backup-stocks-at_local_picks-<run_id>`) and the manifest
     (`db-backup-stocks-manifest-<run_id>`), 14-day retention;
   - always cleans the scratch dir.

2. **`tools/db_dump_restore_check.py` gained `--shard-table <name>`.** A dump of nothing but one
   split table has no single-file restore target, so `pick_restore_target` raises
   `Nothing to restore`. With `--shard-table`, `pick_shard_restore_target()` loads the first
   shard into the throwaway MySQL, proves the DDL + rows load and match that shard's manifest
   count, then `reconcile_counts()` still compares the summed shard row count against the live
   `COUNT(*)`. Without the flag the old behaviour (raise) is unchanged, so the existing
   `backup-backtests-50webs` job is unaffected.

## Measured first attempt (real server, gx10)

Run on 2026-12-24 23:03Z against `mysql.50webs.com`, using the same dumper and flags the job uses:

- **116 shards** (115 x 2,000,000 rows + a 1,280,376-row tail), **231,280,376 rows**,
  **1,348,715,789 B (1.29 GiB) gzipped**, **3,761 s (62.7 min)**, `EXPORTED 1/1 databases`,
  exit 0.
- Each shard is self-contained: shard 1 carries the `CREATE TABLE`, the rest carry only their
  bounded key range (`id > N ORDER BY id LIMIT 2000000`), and the tail ends with
  `-- end table \`at_local_picks\` shard 116 rows=1280376`.
- All 116 shards pass `gzip -t` (`bad=0`, 98 s).

## Restore check (real, against the scratch container)

```
No single-file table to restore (... Nothing to restore ...); smoke-restoring the first shard of at_local_picks instead
Restoring first shard of at_local_picks (ejaguiar1_stocks__at_local_picks/at_local_picks.part001.sql.gz): 2000000 rows (18.0 MB gz) into the scratch server
  loaded in 32.4s
  restored 2000000 rows / 17 columns; manifest says 2000000 rows / 17 columns
RESTORE OK: ejaguiar1_stocks.at_local_picks first shard — 2000000 rows match the shard's manifest count
  OK   ejaguiar1_stocks.at_local_picks                         dump    231280376  source    231280376  +0 rows since the dump
COUNTS OK: all 231280376 dumped rows reconcile with the source
EXIT=0
```

## Tests

`python -m pytest tests/test_db_dump_backtests.py -q` -> **29 passed** (27 existing + 2 new:
`test_pick_shard_restore_target_returns_first_shard_of_a_split_table` and
`test_main_falls_back_to_shard_table_when_no_single_file_table`).

`actionlint -shellcheck= .github/workflows/db-backup-email.yml` -> exit 0 (433 workflows parse;
`scripts/concurrency_queue_lint.py` -> 0 errors).

## Not covered yet

The GitHub job itself has not run yet: a job in a workflow file only becomes dispatchable once the
change is on the default branch. The proof above is the same dumper and verifier run by hand on the
same runner against the same server with the same credentials shape.
