# sync_changelog coalesce: gate the fold's four silent failure modes

**Card:** Home-66 (`Home-68` blocked on a separate diagnostic)
**Date:** 2026-12-24
**Follow-up to:** `680c8fae62fb` — `sync: coalesce never-exported writes of the same row in sync_changelog (#2658)`

## What was broken

`sync_log_write()` appended a full row body on every save. `user_lists` carries the
whole creator list (~175 KB for user 2), so a tab re-saving every ~26 s wrote
~24 MB/hour for one user, and the unsynced backlog on `ejaguiar1_favcreators`
reached **1272 rows / 140,086,997 bytes** — more than a daily export drains inside
the host's `memory_limit`.

Only one version of a row can ever be applied (`db_sync_apply.php` returns
`skipped` for a version that is not newer), so a pending entry no destination has
exported yet can be rewritten instead of duplicated.

`680c8fae62fb` fixed that: `sync_log_write()` now folds this origin's newest
never-exported entry for the same `(table_name, row_key)` with an `UPDATE`, and
adds `idx_table_row` to `sync_changelog`. Its evidence was a 22-assertion run
against a **live MariaDB 10.11** — a one-off session, not a check that exists in
the repository.

## Why this change

The fold is only correct because of four guards, and **every one of them fails
silently**:

| Guard | If it regresses |
|---|---|
| `origin_site` scoping | Another site's queued body is overwritten — their change never arrives, with no error on either side. |
| `(synced_to IS NULL OR synced_to = '')` | A row a destination already applied is rewritten underneath it; the two databases disagree forever and nothing re-queues it. |
| `(int) $sv >= (int) $pending_row['sync_version']` | Apply would have skipped the older body; folding it erases the newer queued write, so the destination keeps a state that no changelog row describes. |
| `$field_merged` exclusion (`user_visit_days`) | `first_visit_at` merges by `MIN` across bodies; a fold drops the older body and the merge loses its input. |

There was no test in the repo for any of it. A future edit — a new `AGGREGATE`
table in `sync_config.php`, a "simplify this query" cleanup — would ship green.

## What this adds

`tests/test_sync_changelog_coalesce.py` — 13 tests, two halves:

- **Source-level (5, no PHP needed).** The fold is decided before the `INSERT`;
  the lookup carries `origin_site` and the `synced_to` clause; the version guard
  is the `>=` comparison; and the `$field_merged` set is parsed against
  `sync_get_aggregate_rules()` in `scripts/sync/sync_config.php` so a table
  promoted to `AGGREGATE` upstream fails here rather than losing a body.
- **Executable (8).** A temporary PHP driver `require_once`s the real
  `favcreators/docs/api/sync_log.php` and calls the real `sync_log_write()` under a
  stub `mysqli`. The statements it emits are then **executed in stdlib `sqlite3`**
  against the real `sync_changelog` shape, so the lookup, the fold and the
  `synced_to` predicate are evaluated rather than pattern-matched. The lookup's
  answer comes from SQLite, not from a hand-fed row: the first emission is run to
  capture the `SELECT`, that `SELECT` executes against the seeded state, and the
  emission repeats with the row it actually returned.

`.github/workflows/fc-sync-changelog-coalesce-gate.yml` runs both halves on any PR
that touches `sync_log.php`, `sync_config.php`, `ensure_sync_tables.php`, or the
test. It asserts `php --version` first — the executable half skips without a PHP
CLI, and a silent skip would leave the guards unmeasured while the gate reported
green.

## Verification

```
php -l favcreators/docs/api/sync_log.php      → No syntax errors detected
pytest tests/test_sync_changelog_coalesce.py  → 13 passed
```

Regression proof — the same test file against the pre-`#2658` file
(`680c8fae62fb^:favcreators/docs/api/sync_log.php`):

```
9 failed, 4 passed
```

The 9 failures include the defect itself (`test_a_second_save_folds_into_one_row`,
`test_neither_save_appends_a_second_body`, `test_a_newer_delete_folds_over_a_pending_insert`)
and all five source-level guards, which fail on the pre-fix file because there is
no fold to guard. The 4 that pass are the ones whose expectation is "leave the row
alone" — with no fold at all, "alone" is trivially satisfied.

Cases pinned: two saves of one row leave one row carrying the newest body; the
second save issues an `UPDATE`, never an `INSERT`; an entry with `synced_to` set is
kept and a second row is queued; a lower version does not fold a higher one; a
foreign origin is not folded into; `user_visit_days` never issues the lookup at
all; a `UNION_DEL` table folds its own key; a newer `DELETE` folds over a pending
`INSERT`, so the deletion still reaches the destination.

## Not verified here

No live save was replayed against `ejaguiar1_favcreators`, and this commit touches
no deployed PHP — it adds a test and a gate for `680c8fae62fb`, which is already on
`main`. Confirming the backlog actually drains needs one client save cycle on the
host measuring unsynced rows/bytes for `user_id = 2`.
