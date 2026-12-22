# 2026-12-22 — Clean Ledger v2 Rebuild: `(2013, Lost connection to MySQL server during query)` at the forward-flags UPDATE

## Symptom

`.github/workflows/clean-ledger-v2-rebuild.yml` (cron `1 */6 * * *`) failed its last three scheduled
runs on 2026-12-22 (06:13Z, 12:10Z, 18:09Z; runs 50988153235, 51053984435, 51132116230) with the same
traceback:

```
pymysql.err.OperationalError: (2013, 'Lost connection to MySQL server during query')
  tools/build_clean_ledger_v2.py:483 in populate_forward_flags
    n = run_sql(cursor, sql, dry_run, "UPDATE forward flags")
```

The same 2013 at the same line had already hit the scheduled runs on 2026-12-18, 12-19 and 12-21,
on both gx10 and GitHub-hosted runners, so this is not a side effect of the runner move.

## Root cause (measured, not inferred)

`at_pick_outcomes_v2` is `DROP`ped and `CREATE`d at the start of every run, so it has no InnoDB
statistics when the fuzzy-linked DELETE runs:

```sql
DELETE po FROM at_pick_outcomes_v2 po
INNER JOIN _dirty_keys dk
  ON po.symbol = dk.symbol AND po.strategy = dk.strategy AND DATE(po.resolved_at) = dk.dt
```

With no stats the optimizer drives from the 20,012-row TEMPORARY MEMORY table `_dirty_keys` and
probes `at_pick_outcomes_v2` through its single-column `strategy` index (~48 rows per probe). The
resulting DELETE took **60–89 s** in four local runs. The connection dies during that long
statement, and the *next* statement — the forward-flags UPDATE — fails immediately with 2013.
Instrumented reproduction (`tools/build_clean_ledger_v2.py --execute` against `mysql.50webs.com`,
2x/4x loop):

| Run | fuzzy DELETE | next UPDATE | outcome |
|---|---|---|---|
| 1 | 69.15 s | 2013 at 0.00 s | FAILED |
| 2 | 69.46 s | 2013 at 0.00 s | FAILED |
| 3 | 89.15 s | 2013 at 0.00 s | FAILED |
| 4 | 68.43 s | 2013 at 0.00 s | FAILED |

The UPDATE itself is not slow: run alone it takes 0.1–1.1 s and changes 0 rows (the join matches
163 `AlphaEngine` rows and none need a flag change). `EXPLAIN` on the DELETE after the fresh table
was recreated showed the pathological join order (`_dirty_keys` type=ALL → `po` type=ref on
`strategy`). `ANALYZE TABLE at_pick_outcomes_v2` (0.04 s, permitted for the workflow user) makes
the optimizer drive from `at_pick_outcomes_v2` and probe `_dirty_keys` on its
`(symbol, strategy, dt)` key: the same query drops from **60.46 s to 0.06 s**. Pinning the order
with `STRAIGHT_JOIN` gives 0.11 s even without statistics.

## Change (`tools/build_clean_ledger_v2.py`)

1. `populate_pick_outcomes_v2`: run `ANALYZE TABLE at_pick_outcomes_v2` before the fuzzy DELETE,
   and use `STRAIGHT_JOIN _dirty_keys dk` so the plan cannot regress if stats are missing.
2. `run_sql`: retry once (default `retries=1`) on MySQL client errors 2006/2013 after
   `cursor.connection.ping(reconnect=True)`, logging a WARN. Safe because `--execute` runs with
   `autocommit=True` and the whole builder is idempotent (it drops and recreates both v2 tables).
   Only statements without a TEMPORARY-table dependency go through `run_sql`; the fuzzy DELETE
   keeps its direct execute because a reconnect would drop `_dirty_keys`.

## Tests

`tools/tests/test_forward_flags.py` gained three regression tests:

- `test_fuzzy_delete_analyzes_table_and_pins_join_order` — ANALYZE TABLE executes before the fuzzy
  DELETE and the DELETE uses `STRAIGHT_JOIN`, not `INNER JOIN`.
- `test_run_sql_retries_lost_connection_2013` — one retry after `ping(reconnect=True)` on 2013.
- `test_run_sql_does_not_retry_sql_errors` — a non-connection error (1054) is not retried.

Results:

- `python -m pytest tools/tests/test_forward_flags.py -q` → **14 passed**
- `python -m pytest tools/tests -q` → **190 passed**
- Full `--execute` run against `mysql.50webs.com` after the change: **RUN OK in 25.3 s**, fuzzy
  DELETE no longer flagged slow, `UPDATE forward flags` 0.17 s (0 rows), and the workflow's
  "Verify the copy advanced" condition passes (`at_pick_outcomes_v2` max `resolved_at` =
  source max = `2026-12-22 20:23:05`).
- **GitHub Actions confirmation**: PR #2568 merged at 2026-12-22T20:57:22Z (merge commit
  `90a8017585`). `workflow_dispatch` on `main` run
  [51167993576](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/51167993576)
  (created 20:57:34Z) **succeeded**: `Rebuild at_pick_outcomes_v2` 21:00:26Z -> 21:00:52Z (26 s),
  `Verify the copy advanced` 21:00:52Z -> 21:00:53Z, log shows `Inserted 65970 rows`, `Removed 6
  direct-linked dirty outcomes`, `Removed 2395 fuzzy-linked dirty outcomes`, `Updated forward flags:
  0 rows`, `Done.`, `v2 rows=63569 max=2026-12-22 20:23:05 | source max=2026-12-22 20:23:05`.

## Honest limits

- The workflow writes the real `ejaguiar1_stocks` v2 tables; the local end-to-end run above wrote
  them too (the script is the same code the workflow runs and is idempotent; the workflow's own next
  scheduled run will rewrite them again).
- The retry is a backstop; the primary fix is the plan change. If 50webs drops the connection for
  an unrelated reason (e.g. host restart), the builder still exits non-zero and the next 6-hour
  schedule rebuilds.
