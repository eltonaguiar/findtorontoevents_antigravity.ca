# Token-gated user_lists diagnostic for the bi-directional sync

Date: 2026-12-24
Card: Home-68

## What was blocked

`GET https://torontoevent.net/fc/api/get_my_creators.php?user_id=2` returns `403
Access denied` without a session, which is the correct behaviour. But `.ca`
cookies do not carry across to `torontoevent.net`, so a list restored and
verified on `findtorontoevents.ca` proves nothing about what the other host
serves — and there was no authenticated, scriptable way to ask either host *how
many creators does user 2 actually have*.

The only channel to the target database is the sync workflow, and its only
reader was a browser session.

## What changed

### `scripts/sync/db_diag_user_lists.php` (new)

Read-only diagnostic, gated by the same `DB_SCRIPT_TOKEN` placeholder the rest of
`scripts/sync/` uses, deployed the same way (`_sync_tmp` + placeholder
substitution at run time, so no credential is ever committed).

```
GET /db_diag_user_lists.php?token=SECRET&db=ejaguiar1_favcreators&user_id=2
GET /db_diag_user_lists.php?token=SECRET&db=ALL
```

Per database and user it returns: the joined `users.email`, `creators` (decoded
element count), `creators_bytes`, the row's own `sync_version`, and how many of
**this origin's** writes for that row are still queued — with the operations,
versions and newest `changed_at`. Without `user_id` it samples the 25 largest
lists, so a diagnostic call cannot become a full-table dump in an HTTP response.

Design points, each pinned by a test:

- **Own origin only.** `origin_site = sync_detect_site()`; another site's queued
  entry is not this host's state.
- **Already-exported entries excluded** (`synced_to IS NULL OR synced_to = ''`),
  matching what an exporter would still ship.
- **`row_key` built the way `sync_log.php` builds it** (`urlencode(col) . '=' .
  urlencode(val)`), not by assumption.
- **Tolerates a host that has not run the column migration**: `sync_version` is
  read through `SHOW COLUMNS`, so a missing column yields `null` instead of a
  fatal.
- **SELECT / SHOW only.** Nothing here writes, and `get_my_creators.php` keeps
  its 403 — no auth path is relaxed to make this provable.

### `.github/workflows/db-sync-bidirectional.yml`

A new step, *Diagnose synced user lists (read-only)*, runs for `DIAG_USER_ID`
(default `2`) against both hosts immediately after *Ensure sync tables*
— i.e. while the `_sync_tmp` deployment is still on disk and before the sync
steps — and writes the comparison into `$GITHUB_STEP_SUMMARY`. The call is
non-fatal (`|| echo`): a diagnostic must not fail a sync run.

## Verification

- `python tools/php52_compat_lint.py scripts/sync favcreators/docs/api/sync_log.php`
  → 11 files scanned, **0 new findings** (50webs serves PHP 5.2.17, so this is
  the gate that matters, not `php -l` alone).
- `php -l` clean.
- 19 assertions against a real MariaDB 10.11, driven through `php -S` over HTTP:
  wrong token → `403 Forbidden`; unknown `db` → `Invalid db parameter`; creator
  count / byte size / email / row `sync_version` read correctly; pending count
  excludes both an already-exported entry and another origin's entry; operations
  and versions come back newest-first; a missing user returns a null row rather
  than an error; `db=ALL` covers both databases; a database without `user_lists`
  reports an error object instead of a fatal; the no-`user_id` path returns the
  largest-lists sample; and dropping `user_lists.sync_version` does not break the
  read.
- The workflow's own Python step was extracted from the YAML and executed
  against that server with the two host URLs pointed at it: it printed the
  per-host line and produced the summary table. This caught a real defect — the
  first version of the step read `r['db']` while the endpoint returns
  `r['database']`, so every row showed `None`; fixed before commit.
