# Sync changelog: coalesce never-exported writes of the same row

Date: 2026-12-24
Card: Home-66

## What was broken

Every `user_lists` save appended a **complete** new row to `sync_changelog`:

```
INSERT INTO sync_changelog (table_name, operation, row_key, row_data, ...) VALUES (...)
```

`row_data` for `user_lists` is the user's whole creator list. A list measured at
170,107 bytes therefore cost ~170 KB of changelog per save, and a user who
reorders their list ten times in a minute left ten full copies queued for
`db_sync_export.php` to ship. The table has no retention on the write path; only
`db_sync_prune.php` (a separate cron) removes rows.

Both write paths funnelled into that INSERT:

- `favcreators/docs/api/sync_log.php` `sync_log_write()` — used by the live
  endpoints (`save_creators.php`, `save_note.php`, `save_link_list.php`, …);
- `scripts/sync/sync_helpers.php` `log_sync_change()` — used by
  `scripts/sync/db_sync_apply.php` when a mirrored change is applied.

Neither had any way to resolve two queued writes of the same row.

## What changed

Two files.

### 1. `favcreators/docs/api/sync_log.php` — fold a pending entry

Before the INSERT, look for this origin's newest entry for the same
`(table_name, row_key)` that **no destination has exported yet**
(`synced_to IS NULL OR synced_to = ''`) and, if one exists, rewrite that row's
`operation`, `row_data`, `user_email`, `sync_version` and `changed_at` instead of
queueing another copy.

Why the destination ends in the identical state:

- `db_sync_export.php` selects unsynced entries `ORDER BY changed_at ASC, id ASC`,
  so a folded entry keeps its queue position, and `changed_at` is rewritten to
  `now` so it is not exported *before* the write it now carries.
- `db_sync_apply.php` applies `INSERT` as an `UPDATE` when the row already
  exists, `UPDATE` as an `UPDATE`, and returns `skipped` for a `DELETE` of a row
  that is already gone. A destination that consumes one entry per row_key
  therefore cannot tell a folded entry from a queue of superseded ones.

Four guards, each of which a test pins:

| guard | why |
|---|---|
| `origin_site = <this origin>` | another site's queued entry is *that site's* write; folding it would destroy data this site has not received yet |
| `synced_to IS NULL OR synced_to = ''` | an already-exported entry must keep its body, or a site that applied it desynchronises without being re-queued |
| `version >= queued version` | a lower-version write is one `db_sync_apply.php` would `SKIP` against a newer local row; folding it would also erase the queued body it was going to skip past. An unversioned `DELETE` (tombstone passed as `NULL`, so `sv` defaults to 1) falls here and is queued separately — unchanged behaviour |
| `user_visit_days` excluded | that table is merged field-wise (`first_visit_at` = MIN, `last_visit_at` = MAX, per `sync_get_aggregate_rules()`), so every body carries a value the merge still reads |

If the UPDATE fails, the code falls through to the INSERT: a fold is an
optimisation, never a reason to lose a write.

### 2. `scripts/sync/ensure_sync_tables.php` — index the lookup

The fold query, and `db_sync_export.php`'s per-row work, both resolve a row by
`(table_name, row_key)`. The original table definition indexed `changed_at`,
`origin_site`, `(table_name, operation)` and `user_email` — none of which serves
that pair, so the fold would have been a table scan on a table deliberately
holding every user-data body.

- `INDEX idx_table_row (table_name, row_key)` added to the `CREATE TABLE`.
- An idempotent migration adds it to existing databases: `SHOW INDEX FROM
  sync_changelog WHERE Key_name = 'idx_table_row'`, then `ALTER TABLE … ADD
  INDEX` only when absent (the pattern already used for the `sync_version` /
  `origin_site` column migrations in the same file). Skipped on `dry_run`.

## Verification

`php -l` clean on both files (PHP 8.3.6).

Behaviour was proven against a real MariaDB 10.11, not a stub: a throwaway
harness created both sync databases with the **pre-change** `sync_changelog`
definition (no `idx_table_row`), deployed `scripts/sync/*.php` through the same
placeholder substitution `db-sync-bidirectional.yml` performs, called
`ensure_sync_tables.php?db=ALL`, then called the real `sync_log_write()` and
asserted on the resulting rows. 22 assertions, all passing:

- migration adds `idx_table_row`, reports it, and a second run neither errors nor
  re-adds it; a fresh `CREATE TABLE` carries it;
- two saves of one row leave **one** entry, holding the newest body and
  `sync_version`, keeping its original `id`;
- `changed_at` is refreshed to the newest write;
- an entry with `synced_to` set keeps its old body and a second entry is queued;
- `synced_to = ''` still folds;
- a foreign-origin pending entry is not folded into;
- a versioned `DELETE` folds over a pending `UPDATE`; an unversioned `DELETE`
  does not;
- distinct rows and distinct composite `row_key`s never fold together, including
  an escaped `creator_id` containing `=` and `&`;
- `user_visit_days` keeps both bodies;
- five saves of a 170,000-byte list leave one row and under 200 KB in total.

The `scripts/sync/sync_helpers.php` copy of the INSERT is **not** changed by this
commit: its only caller is `db_sync_apply.php`, which logs a change it has just
applied locally, and an apply-driven row is by construction already resolved.

## Not done here

`save_creators.php` on both hosts was claimed (card note) to return
`unchanged:true` and skip the write when only live-status fields differ. That
string appears in **no** file of `findtorontoevents.ca` or
`findtorontoevents_antigravity.ca` (`search/code`, 0 hits for `unchanged` in
`save_creators.php` and in `sync_log.php`; the two `findtorontoevents.ca` copies,
`docs/api` and `public/api`, are byte-identical at 159 lines and hold 0
occurrences). Whatever the live 412/401-responding endpoint does, it is
server-side drift from a repo that does not contain it, so this commit does not
add a second variant of that guard. The size defect the guard was meant to
mitigate is fixed at the changelog instead, which is where the duplicate bodies
were.
