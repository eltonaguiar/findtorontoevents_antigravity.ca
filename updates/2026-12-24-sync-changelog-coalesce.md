# sync_changelog: coalesce unsynced LWW rows instead of appending every save

Date: 2026-12-24
Card: Home-66
Branch: `fix/sync-changelog-coalesce`

## What was broken

Every client save appended a full row body to `sync_changelog` and nothing ever
replaced an earlier, still-unsynced version of the same row. `user_lists` carries
the entire creator list as one JSON blob — ~175 KB for user 2 — so a browser tab
that re-saved every ~26 s produced ~24 MB/hour for a single user, and the export
path then shipped blobs that apply discards on arrival.

Measured on `ejaguiar1_favcreators` (2026-12-24 18:15 UTC):

| Observation | Value |
|---|---|
| `sync_changelog` ids 1328-1331 (sv 844→847, 18:13:03→18:14:40) | 4 rows, ~175 KB each, for a ~20-byte list change |
| rows for user 2, 17:50:23 → 18:14:40 | 56 |
| unsynced backlog | 1272 rows / 140,086,997 bytes |

That backlog is larger than one daily export can drain inside the host's
`memory_limit`, so the mirror fell progressively further behind.

`db_sync_apply.php` compares `sync_version` and treats a version not newer than
the local one as `skipped`. Under Last-Write-Wins only the newest version of a row
can ever be applied, so every intermediate version is wasted bytes.

## What changed

`favcreators/docs/api/sync_log.php`:

- `_sync_log_lww_tables()` — the tables merged Last-Write-Wins, mirroring the `LWW`
  half of `sync_get_merge_strategies()` in `scripts/sync/sync_config.php`.
- `_sync_log_supersede()` — before writing a new version of an LWW row, delete the
  older versions of the same `table_name` + `row_key` + `origin_site` that no
  destination has taken yet (`sync_version <= new`, `synced_to` empty).
- `sync_log_write()` calls `_sync_log_supersede()` for `INSERT`/`UPDATE` before its
  `INSERT`.

Deliberately unchanged:

- **Rows already synced are kept.** `synced_to` non-empty means a destination
  applied that version; pruning those stays `db_sync_prune.php`'s job on its own
  retention window. The audit trail of applied changes survives.
- **Only LWW tables coalesce.** `user_saved_events`, `user_visit_days`,
  `notification_preferences`, `accountability_followup_*`, `stock_subscriptions`,
  `user_queues`, `playlist_items` are UNION/UNION_DEL/AGGREGATE — per-key state
  that a supersede would erase. `DELETE`s are not coalesced either.
- **No schema change.** `sync_changelog` has no unique index (`idx_changed`,
  `idx_origin`, `idx_table_op`, `idx_email` — `scripts/sync/ensure_sync_tables.php`),
  so `ON DUPLICATE KEY UPDATE` cannot express this. Deleting the superseded rows
  needs no migration and no downtime.
- **`get_my_creators.php`'s 403** and every other endpoint are untouched.

The `save_creators.php` unchanged-list no-op (a separate change) short-circuits
poll-only saves that never modified the list. This change handles the saves that
*do* change it, which the counter in the evidence shows happen continuously. Both
are needed; neither subsumes the other.

## How it was verified

`tests/test_sync_changelog_coalesce.py` (7 tests, real PHP, real SQL):

1. Executes `sync_log_write()` under a stub `mysqli` that records each statement, then
   runs those statements against stdlib `sqlite3`. The SQL under test is the
   function's own, not a paraphrase.
2. `test_a_second_save_replaces_the_unsynced_row_instead_of_appending` — sv 846 then
   847 leaves exactly one row, sv 847.
3. `test_the_superseded_row_is_deleted_before_the_new_one_is_inserted` — the DELETE
   precedes the INSERT and is bounded by `sync_version <= 847`.
4. `test_a_row_already_sent_to_the_other_site_is_kept` — a seeded row with
   `synced_to = ["torontoevent.net"]` survives alongside the new one.
5. `test_an_older_version_cannot_delete_a_newer_row` — sv 900 then 847 keeps both.
6. `test_another_origin_is_never_deleted` — a `torontoevent.net` write leaves the
   `findtorontoevents.ca` row alone.
7. `test_a_union_table_is_not_coalesced` — two `user_saved_events` rows survive and no
   DELETE is issued.
8. `test_the_lww_whitelist_matches_sync_config` — parses both files; fails if the two
   lists diverge, so a table promoted to LWW upstream cannot silently keep flooding.

Results (`php` 8.3.6, WSL, 2026-12-24):

```
tests/test_sync_changelog_coalesce.py .......  [100%]  7 passed in 14.33s
```

Defect reproduced against the pre-fix file, same driver:

```
rows against ORIGIN/MAIN sync_log.php: [(846, 50), (847, 50)]
DELETE statements: []
```

— i.e. 2 rows and no DELETE, which is the flood. The fixed file leaves 1 row.

Gates:

```
$ php -l favcreators/docs/api/sync_log.php
No syntax errors detected in favcreators/docs/api/sync_log.php

$ python3 tools/php52_compat_lint.py favcreators/docs/api/sync_log.php
php52 lint: 1 file(s) scanned, 0 new finding(s), 0 baselined

$ python3 -m pytest tests/test_php52_compat_lint.py -q
18 passed in 15.90s
```

`tools/php52_compat_lint.py` clean ⇒ PHP 5.2-safe: no closures, no short-array
syntax, no `??`, no `?:` (`php52-gate.yml`, `php52-compat-lint.yml`).

## Not verified here

No live save was replayed against `ejaguiar1_favcreators` in this change; the proof
above is static + executable. Confirming the drop needs the fixed file deployed to
the host (FTP deploy) and then one client save cycle, measuring unsynced row count
and bytes for `user_id = 2`.
