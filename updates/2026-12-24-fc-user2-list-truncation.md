# FavCreators: user 2 creator list truncated 113 → 50

**Date:** 2026-12-24
**Surface:** `findtorontoevents.ca/fc/`, `tdotevent.ca/fc/`, `torontoevent.net/fc/`
**User:** `zerounderscore@gmail.com` (`user_id = 2`)

## Symptom

The FavCreators guest view under `zerounderscore@gmail.com` showed **50 creators** instead of the
113 the user remembered. The list had been destroyed at **2026-12-24 17:50:23 UTC**.

## What pinned the truncation

`sync_changelog`, `table_name = 'user_lists'`, `row_key = 'user_id=2'`:

| id | sync_version | `LENGTH(row_data)` | changed_at (UTC) | note |
|---|---|---|---|---|
| 1247 | 791 | 170,107 | 2026-10-20 23:48:06 | last good blob |
| 1261 | 792 | **24,135** | **2026-12-24 17:50:23** | truncation |
| 1264–1283 | — | 24–26 KB | 17:50–18:00 | stays damaged |
| 1284 | 802 | 165,091 | 2026-12-24 18:00:20 | restore begins |
| 1331 | 847 | 175,474 | 2026-12-24 18:14:40 | client still writing |

The truncating write landed **9 seconds after a login**: `guest_usage.id = 10625`,
`registered_user_id = 2`, `registered_at 17:50:14`, `ip 142.126.185.227`.

Because `user_lists` is merged last-write-wins by `sync_version`
(`scripts/sync/sync_config.php`), the smaller `sv 792` body won on every peer that pulled it.

## Why nothing stopped it

`favcreators/docs/api/save_creators.php` had a shrink "guard" at the old line 82:

```php
if ($current_count > 10 && $new_count > 0 && ($current_count - $new_count) > 5 && $new_count < $current_count * 0.6) {
    // INSERT INTO user_lists_backup ...
    $log_entry .= "  Backup saved. Proceeding with save.";
}
```

It is **backup-then-proceed**. Only the empty-list case (`new_count === 0 && current > 5`) was
refused. A 113 → 50 write passed straight through.

## Root cause of the silent multi-day sync failure

The truncation would have been recoverable in hours if the bi-directional sync worked. It did not.
Run [51640304732](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/51640304732)
concluded **success** while both directions logged:

```
Export attempt 1/2/3 failed: Expecting value: line 1 column 1 (char 0)
No entries to sync
```

Measured on `findtorontoevents.ca` (PHP 5.2.17, `memory_limit=128M`, `max_execution_time=30`)
exporting `sync_changelog` rows whose bodies reach ~170 KB each:

| rows requested | PHP peak | JSON bytes | result |
|---|---|---|---|
| 5 | 0.9 MB | 0.94 MB | ok |
| 50 | 7.7 MB | 9.3 MB | ok |
| 200 | 30.8 MB | 37.9 MB | ok |
| **400** | — | — | **empty body (fatal)** |

The workflow asked for `limit=1000`. PHP died before emitting a byte, and the caller read the
empty 200 as "0 entries". Not a `json_encode`/UTF-8 fault — scanning 1000 rows reported
`bad_count: 0`.

## Changes

### `scripts/sync/db_sync_export.php`

- Byte-budgeted fetch (`MAX_ROW_BYTES` = 6 MB of row bodies, `MYSQLI_USE_RESULT` + `free()`),
  sets `truncated = true` when rows remain.
- 8 MB encoded-payload cap that halves the batch and re-encodes, so a response can never
  approach `memory_limit`.
- `tables=` whitelist (regex-validated `^[a-zA-Z0-9_]+$`) so one oversized row cannot starve
  the rest of a batch.
- Explicit `500` on query failure instead of a silent empty 200.
- PHP 5.2-safe throughout: no short arrays, `??`, closures, `?:`, `<=>`.

### `.github/workflows/db-sync-bidirectional.yml`

- `export_all()` pages by `offset` until `returned == 0` or `offset >= total_unsynced`.
- An export failure now **fails the job** instead of reporting "nothing to sync".
- Apply chunks sized by **bytes** (700 KB) instead of 25 rows, because a single row can be
  170 KB and GoDaddy caps POST bodies near 1 MB.

### `favcreators/docs/api/save_creators.php`

- The shrink branch now **refuses the write** with `HTTP 409`, returns the authoritative
  `current` list so the client can reconcile, still snapshots into `user_lists_backup` for
  auditability, and never reaches the UPDATE.
- `$current_creators` initialized before the guard so the 409 body is always well-formed.

## Verification

**Exporter, live on the host** (`findtorontoevents.ca/_sync_tmp`, deployed via FTP):

```
limit=1000 offset=0  -> HTTP 200, 7,772,697 B, returned 42, truncated true, ids 2..43
offset=42            -> HTTP 200, 7,683,865 B, returned 40, truncated true, ids 44..83
```

The identical request previously returned an empty body. PHP 5.2 compatibility was proven by
execution on the live 5.2.17 interpreter, not just by inspection.

**`save_creators.php`**: content verified byte-identical between local and server after CRLF
normalization (9,148 B stored, `md5 89e2df83278ddaa4359397e4eb25e63c`); the pre-deploy server copy
is preserved. The guard predicate was evaluated on the live host for 8 cases — 113→50, 117→60,
12→6 and 117→0 are rejected; 50→113, 117→116, 117→70 and 10→5 are allowed.

## Measured backlog

```
SELECT COUNT(*), SUM(LENGTH(row_data)) FROM sync_changelog
 WHERE origin_site != 'torontoevent.net'
   AND (synced_to IS NULL OR synced_to NOT LIKE '%torontoevent.net%')
-> 1272 rows, 140,086,997 bytes
```

All 56 of user 2's rows written since 17:50 have `synced_to IS NULL`. At ~175 KB per save and one
save per ~26 s, that single user generates ~24 MB/hour of changelog.

## Follow-ups raised

| Card | Defect |
|---|---|
| Home-62 | the truncation incident + restore + exporter fix |
| Home-64 | `save_creators.php` accepted a 56 % shrink (fixed by this PR) |
| Home-65 | 140 MB unsynced backlog; first real sync run |
| Home-66 | each save appends a full 175 KB body to `sync_changelog` |
| Home-67 | an open tab rewrites the list every ~26 s, undoing restores |
| Home-68 | `get_my_creators.php` 403s without a session, so net's copy is not scriptably verifiable |
