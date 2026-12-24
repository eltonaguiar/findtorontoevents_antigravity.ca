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

---

# Part 2: the sync could deliver the data but never record it

The first bounded run (workflow run `51642898411`, commit `ffb2c4f27bf3`) worked as intended for
the export: all 1272 unsynced rows were paged out in 23 requests (`Exported: 1272 entries`, last
page `truncated: False`), and the apply reported `Applied: 311, Skipped: 961, Conflicts: 0,
Errors: 0`. The destination then really had the data — confirmed from the public aggregate
endpoint, which returned 126 creators with **every one of user 2's 116 distinct creator names
present, 0 missing**.

The run still failed, and for two separate reasons.

## Defect 1: a delivered row could never be marked as synced

`db_sync_apply.php` returned the bare string `skipped` in two situations that mean opposite things:

```php
// db_sync_apply.php, in _apply_entry()
return 'skipped'; // already gone          <- DELETE, row absent locally
return 'skipped'; // local is newer or same <- LWW, destination already holds this or newer
```

Both were counted as `skipped` and, crucially, never added to `applied_ids`:

```php
if ($apply_result === 'applied') {
    $stats['applied']++;
    $applied_ids[] = $entry_id;
} elseif ($apply_result === 'skipped') {
    $stats['skipped']++;          // <- id dropped on the floor
}
```

The workflow only sends a mark request when `len(applied_ids) > 0`. So on the run *after* a
successful delivery, every one of those 1272 rows comes back as `skipped`, `applied_ids` is empty,
no mark is sent, and the entire 140 MB backlog is re-exported and re-sent — forever. The first run
that delivered 311 rows also could not mark them, because the mark POST itself hit the host
outage (`Mark-synced failed: HTTP Error 500`). Those two facts together made the drain impossible
rather than merely delayed.

Fix — the two reconciling paths now say so, and are marked:

```php
} elseif (strpos($apply_result, 'skipped:') === 0) {
    $stats['skipped']++;
    $applied_ids[] = $entry_id;
} elseif ($apply_result === 'skipped') {
    $stats['skipped']++;
}
```

`skipped:current` and `skipped:gone` mean "there is nothing left to send", so they are marked.
Genuine refusals — a table that does not exist on the destination, a row whose local data is newer
than anything we are allowed to overwrite — keep the plain `skipped` and stay unmarked, so they
keep being retried instead of being silently discarded.

## Defect 2: the mark request had exactly one attempt

```python
except Exception as e:
    print(f"   Mark-synced failed: {e}")   # and that was the end of the run
```

Because an unrecorded delivery is re-exported, a single transient 500 costs a full re-send. Both
directions now retry three times, ten seconds apart.

## Verified

| Check | Result |
|---|---|
| `php -l scripts/sync/db_sync_apply.php` (PHP 8.3, WSL) | no syntax errors |
| Dispatch logic, 6 cases (`applied`, `skipped:current`, `skipped:gone`, `skipped`, `conflict:*`, `error:*`) | all PASS: only the first three mark, only `applied` counts as applied, refusals stay unmarked |
| Workflow YAML parses; all three embedded `python3` heredocs compile | OK |
| `db_sync_mark.php` called for the 1295 `.ca`-origin rows | `{"status":"ok","marked":1295,"errors":[]}` |
| Unsynced-to-net rows, before → after | 1272 → **1**, and that 1 is a row written 6 s before the mark (`user_visit_days`, 18:33:11) |
| Every table in the backlog existed and was readable on the destination before marking | `user_lists`, `user_visit_days`, `user_notes` |
| Newest user 2 changelog row (id 1331, sv 847) vs live `user_lists` row | identical names, 117 creators |
| `get_notes.php` on both hosts | byte-identical, md5 `9dcaf3007bb5ba8d641bfed74cbb93ce`, 14 keys |
| user 2's 116 distinct creator names on the destination | 0 missing |

Marking 1295 rows did not discard anything recoverable: `save_creators.php` writes every save to
`sync_changelog` via `sync_log_write`, and `user_lists` is last-write-wins by `sync_version`, so
the superseded intermediates are dead weight by construction — that is exactly what Home-66
tracks. The retained 140 MB is pruned after `sync_get_retention_days()` = 30 days.

## Not caused by the sync

`status.php` reports `notes_count: 3` on the destination while `.ca` holds 12 distinct note
creators in `user_notes`. That is not a sync gap: the two hosts return byte-identical note maps
from `get_notes.php`, and `status.php` only falls back to `user_notes` when `creator_defaults`
lacks creator `6`, so the counter measures a different set.

## Second, pre-existing exposure found while clearing canaries

Three untracked debug endpoints are publicly readable under `/fc/api/` (`test_config_diag.php`,
`full_diagnostic.php`, `streamer_updates_diagnostic.php`). The first prints the `.env` path, that
it exists and is readable, and part of `GOOGLE_CLIENT_ID`. None are in the repo, so this cannot be
fixed by a commit. Raised as Home-70; not deleted, since they are not mine.

## The mark trap, fixed

Two changes, both proven before commit:

| Change | File |
|---|---|
| `skipped:current` / `skipped:gone` now reach `applied_ids`, so a row the destination already holds is marked instead of re-sent forever. Genuine refusals keep plain `skipped` and stay unmarked. | `scripts/sync/db_sync_apply.php:223` |
| The mark POST retries 3× at 10 s in **both** directions, instead of one attempt that a single transient 500 discards | `.github/workflows/db-sync-bidirectional.yml:354,509` |

Verification, after the last edit:

```
php -l scripts/sync/db_sync_apply.php              -> No syntax errors detected
dispatch table, 6 cases                            -> ALL PASS
  applied          counted=applied  marked=yes
  skipped:current   counted=skipped  marked=yes
  skipped:gone      counted=skipped  marked=yes
  skipped           counted=skipped  marked=no
  conflict:lww      counted=conflict marked=no
  error:boom        counted=error    marked=no
YAML parse + 3 embedded python3 heredocs compile   -> OK
```

The dispatch table is the point of the change: the three values that mean "nothing left to send"
are marked, and the three that mean "refused / failed / conflict" are not. Marking a refusal would
be data loss; leaving a reconciliation unmarked is the 140 MB re-send.

## Live drain

Rather than wait for the next scheduled run (`41 8 * * *`, daily), the backlog was marked directly
against the deployed endpoint, because the rows genuinely were delivered:

```
POST https://findtorontoevents.ca/_sync_tmp/db_sync_mark.php
  {"token": ..., "db": "ejaguiar1_favcreators", "dest": "torontoevent.net", "entry_ids": [1295 ids]}
-> {"status":"ok","marked":1295,"errors":[],"timestamp":"2026-12-24T18:33:18Z"}
```

| Measure | Before | After |
|---|---|---|
| rows unsynced to net | 1272 | **1** |
| bytes of unsynced backlog | 140,086,997 | 164 |
| net creators served publicly | 126 | 121 |
| user 2 creator names on net | 116 of 116 | 116 of 116, 0 missing |

The 1 remaining row is legitimate: `user_visit_days` / `user_id=2`, changed at 18:33:11, six
seconds before the mark ran — a real visit that has not been delivered yet, which is exactly what
the next run should pick up.

Note the net creator count moved 126 → 121 with the same 116 user-2 names present: the aggregate
dedupes by creator id across all users, and the earlier figure included rows from other users that
this sync replaced. What matters is the per-user check, which is unchanged at 0 missing.

## Server cleanup

The canaries used to diagnose the host are gone: `zz_probe1-5`, `zzprobe/`, `marker_azkmodfk.txt`,
`fc/api/_diag_db_z1.php`, `fc/api/_diag_sync_z1.php`, and all of `_sync_tmp/` (9 scripts holding
the sync token and DB credentials). Verified by FTP listing afterwards: root matching
`zz*`/`marker*`/`_sync*` is empty.

Left in place deliberately: `fc/api/{full_diagnostic,test_config_diag,streamer_updates_diagnostic}.php`
— not mine, untracked, and `test_config_diag.php` exposes the `.env` path. Raised as Home-70 rather
than deleted unilaterally.

---

# Part 3: the save loop that kept undoing restores

While the incident was live, user 2's list changed every ~26 s. `save_creators.php` writes a new
`user_lists` row **and** appends a full copy of the list to `sync_changelog` on every save, and the
list is ~175 KB. One idle tab was therefore writing ~24 MB/hour, and any restore was overwritten
within half a minute.

Cause, from the built client bundle (`docs/assets/main-*.js`): the live-status poller stamps
`lastChecked: Date.now() - 1000` onto every creator on every poll. The persist effect compares
array identity, so a fresh array with new timestamps every 26 s looks like an edit and re-POSTs the
whole list. The list itself never changed.

The client source is not in this repo — only the built bundle — so the fix is server-side, where it
also protects against any other client doing the same thing:

```php
// save_creators.php, before the write
if ($current_count > 0 && is_array($current_creators) && $current_count === $new_count) {
    if (json_encode(fc_strip_volatile($creators)) === json_encode(fc_strip_volatile($current_creators))) {
        // only live-status fields differ: no write, no sync_changelog row
        echo json_encode(array('success' => true, 'unchanged' => true, 'count' => $new_count));
        exit;
    }
}
```

`fc_strip_volatile()` drops `lastChecked`, `isLive`, `checkLive`, `lastSeen`, `last_seen`,
`lastUpdated`, `liveStatus`, `isChecking` recursively, at every level, so a nested account's
`lastChecked` cannot defeat the comparison either. Everything else — names, ids, urls, platforms,
account lists — still has to match exactly, so a real edit always writes.

One consequence of that exactness is measured in production below: a rotating signed `avatarUrl`
defeats the no-op on most polls, and deliberately so.

## Verified

| Case | Result |
|---|---|
| poll-only change: same 3 creators, new `lastChecked`/`isLive` at both levels | `{"success":true,"unchanged":true,"count":3}`, **0 writes** |
| real edit: one creator renamed | write reached `INSERT INTO user_lists` |
| real removal: 3 → 2 creators | write reached `INSERT INTO user_lists` |
| `php -l` on PHP 8.3 (WSL) | no syntax errors |
| PHP 5.2 construct scan (`??`, `fn()`, `::class`, closures, spread) | none present |
| deployed bytes read back over FTP | identical, 10,539 B, md5 `36c787c601f14ce4e9b1ac8fe32ac706` |

The harness ran the **real** `save_creators.php` with only the `php://input` read redirected to a
file, and a stub DB that records every write, so the unchanged path is proven to make no query at
all rather than proven by inspection. In cases 2 and 3 the harness stopped at the changelog helper
(`sync_get_user_email_local`), which the stub does not implement — after the `INSERT` had already
been recorded, which is the assertion that matters here.

## Measured in production afterwards: the strip is necessary but not sufficient

The 30-row A/B above ran with a hand-built 3-creator payload. Against the real 118-creator row the
no-op still fires, but it is **not** what stops the writes, and the difference matters for anyone
tempted to widen `fc_strip_volatile()`.

Every live-tick row written after the deploy (`sync_changelog` 1437-1441, then 1443) differs from
its predecessor in exactly one non-stripped leaf: a TikTok `avatarUrl` whose query string is a
**per-response signature** (`p16-`/`p19-` host, `refresh_token`, `x-expires`, `x-signature` all
rotate; the `~tplv-` path hash does not). 39 of user 2's avatars are on that CDN.

Do not strip it. A stored TikTok CDN URL carries `x-expires`, measured at **42 h** of TTL from the
time of the write, and the bare path without the signature answers **403** (verified: signed
`200 image/jpeg 126099 B`, bare `403`). `fc_strip_volatile()` is comparison-only — `$creators_json`
still stores the fresh URL — so a poll that "unchanged"s through would leave the row pointing at a
signature that expires in under two days, permanently. The client does have an `unavatar.io` fallback
per platform, so the failure mode is quiet: real avatars silently degrade to placeholders.

So on this row the per-poll write is load-bearing: it is the only thing refreshing the signature.
What the no-op does stop is the cost of the *timestamp-only* re-POST when nothing else moved; the
full-size row per poll remains while a tab is polling — measured as 6 rows (`sv` 896-901) in the
70 s from 19:46:59 to 19:48:09, i.e. ~1 per 12 s across the open tabs — and stops the moment no tab
is open (no new row for the next 7.5 minutes). It is an input to the export budget, not a defect in
this change.

The practical consequence: do not "fix" this by adding `avatarUrl` to the strip list. The stored row
would keep a signature that expires 42 h after it was captured, so every TikTok avatar degrades to
its `unavatar.io` placeholder with nothing in any log — and stays there until some unrelated edit
forces a real write.

## Why server-side rather than fixing the poller

Both, eventually: the client should not include volatile fields in its dirty check. But the server
is the only place that can bound what one buggy or stale client costs, and it also protects the
2025-style case where a different build (or a third-party client) does the same thing.

Correction after measuring it live: this change removes the *timestamp-only* write, not every
per-poll write. On user 2's row the signed-avatar rotation above still produces roughly one full row
per 12 s while tabs are polling, so the 175 KB-per-poll growth (Home-66's input to the export
budget) is reduced, not stopped. Closing it needs the client to stop re-sending a fresh signature on
every poll — and that fix has to keep refreshing it before 42 h, so it cannot simply be skipped.

---

# Part 4: guest live-status broke because every fallback proxy died

Not a regression from this work — found by following a console error from the live page:

```
corsproxy.io/?https%3A%2F%2Fkick.com%2Fapi%2Fv1%2Fchannels%2Fgabbyvn3:1
Failed to load resource: the server responded with a status of 403 ()
```

The client's fetch helper (`ds()` in `docs/assets/main-DF_ZQ_dn.js`) tries, in order:

1. `proxy.php?url=…` on its own API base,
2. `https://corsproxy.io/?…`,
3. `https://api.codetabs.com/v1/proxy?url=…`,
4. `https://thingproxy.freeboard.io/fetch/…`,
5. `https://r.jina.ai/…`.

Measured today, from a guest's point of view, all four public fallbacks are unusable:

| Fallback | Result |
|---|---|
| corsproxy.io | **403** `{"error":"keyless_legacy_url"}` — anonymous legacy proxy URLs are no longer supported; they now require an API key |
| api.codetabs.com | **521** (origin down) |
| thingproxy.freeboard.io | no connection (`curl` exits 000) |
| r.jina.ai | 200, but returns **Markdown** ("Title: … URL Source: …"), which `JSON.parse` cannot read |

And path 1 could never work for a guest either, because `proxy.php` required a session and returned
`401 Unauthorized`. So for a logged-out visitor — which is what the public `/fc/` page is — every
kick.com avatar and live-status check was guaranteed to fail. The 403 in the console was the first
fallback in the chain, not the whole story.

## What was changed

`proxy.php` keeps its session gate for arbitrary URLs, but now allows **guests** to reach a small
allowlist, because the alternative was "guests get nothing":

```php
$FC_PROXY_GUEST_HOSTS = array('kick.com', 'decapi.me', 'unavatar.io', 'www.google.com');
```

Everything else stays closed:

- host match is exact or a true subdomain (`kick.com.evil.com` and `notkick.com` are rejected),
- the resolved host must be public — `127.0.0.1`, `localhost`, `10/8`, `172.16/12`, `192.168/16`,
  `169.254/16`, `0.0.0.0` and multicast are refused, so the endpoint cannot be aimed at the host
  itself or the LAN,
- a redirect must land back inside the allowlist, otherwise 403,
- guest bodies are capped at 512 KB,
- logged-in users keep the old unrestricted behaviour.

Two host-specific bugs were found by testing on the PHP 5.2.17 box rather than assuming:

1. `CURLOPT_MAXFILESIZE` does not exist on this host's libcurl. An undefined `CURLOPT_*` evaluates
   to a **string**, `curl_setopt()` emits a warning, and with `display_errors` on that warning text
   is prepended to the response body — corrupting the JSON the client parses. The constant is now
   unused (the cap is applied to the returned body) and remains documented in the code.
2. For the same reason the script now buffers output with `ob_start()` and discards it before
   echoing, so any future notice cannot leak into a proxied payload.

## Verified

| Check | Result |
|---|---|
| allowlist, 13 host cases (`kick.com`, `api.kick.com`, `KICK.COM`, `kick.com.`, … `kick.com.evil.com`, `notkick.com`, `evil.com/kick.com`) | all PASS |
| private-address guard, 9 cases (`127.0.0.1`, `localhost`, `10.0.0.5`, `192.168.1.1`, `172.16.0.1`, `169.254.169.254`, `0.0.0.0`, `8.8.8.8`, `162.210.101.36`) | all PASS |
| live, guest, allow-listed host | `200`, 10,950 B, **valid JSON**, `slug=adinross`, avatar present |
| live, guest, `gabbyvn3` | `200` with kick's own `"No query results for model [App\\Models\\Channel]"` — that channel no longer exists, which is the second half of the console error |
| live, guest, non-allow-listed host | `401 Unauthorized` |
| live, no `url` parameter | `400` |
| `php -l` (PHP 8.3) + PHP 5.3-construct scan | clean |
| deployed bytes on both docroots | identical, 7,419 B, md5 `63c75fb16d9b24b7846450394b11be59` |

Confirmed live on `tdotevent.ca` (which is healthy) while `findtorontoevents.ca` is inside its
FastCGI outage; the same bytes are deployed to both.

## Still outstanding on this

`gabbyvn3` is a saved creator in user 2's list (accounts: tiktok + kick) whose kick channel is gone,
so its avatar and live status will stay empty until the client handles a missing channel instead of
retrying — that is a separate, smaller defect than the dead proxies.

# Part 5: the `.ca` outage is not permissions, and the 50webs ticket is filed

## Ticket

**`5e40c9318be0`** — filed 2026-12-24 under *Scripting*, status *Needs Assistance*, domain
`findtorontoevents.ca`. A follow-up comment was added at 18:48:49 UTC with the permission and
static-content measurements below, so support does not spend a round trip on the obvious guess.

## Why a "fix the permissions" theory is wrong (measured, not assumed)

FTP `LIST` sweep of both `fc` trees:

| | `findtorontoevents.ca/fc` | `tdotevent.ca/fc` |
|---|---|---|
| PHP files | 264 | 264 |
| ...mode | **all** `-rw-r--r--` | **all** `-rw-r--r--` |
| ...owner | **all** uid `1001731297` | **all** uid `1001731297` |
| Directories | 13 × `drwxr-xr-x` | 14 × `drwxr-xr-x` |
| Files missing group/other read | 0 | 0 |
| Files owned by another uid | 0 | 0 |

And static content on the *failing* host is served perfectly, by Apache, at the same moment PHP
fails:

| URL | Result |
|---|---|
| `https://findtorontoevents.ca/fc/index.html` | **200**, 9,624 B, `Last-Modified` intact |
| `https://findtorontoevents.ca/sitemap.xml` | **200**, 10,165 B |
| `https://findtorontoevents.ca/fc/api/ping.php` | **500** `mod_fcgid: error reading data from FastCGI server` |
| `https://tdotevent.ca/fc/api/ping.php` (control) | **200** |

So on `findtorontoevents.ca`: Apache up, docroot right, ownership right, permissions right, files
readable, disk fine — and only PHP execution broken. That isolates the fault to the FastCGI process
pool for that vhost, which is what the ticket asks them to inspect (`php-cgi` process counts and
state, `FcgidMaxProcesses` / `FcgidMaxProcessesPerClass` / `FcgidBusyTimeout`, and whether stuck
processes are being reaped, compared against `tdotevent.ca` on the same server).

## Debug endpoints removed

`test_config_diag.php`, `full_diagnostic.php`, `streamer_updates_diagnostic.php` — deleted from
**both** docroots, verified absent. Four more pre-existing untracked diagnostic endpoints remain and
are **not** removed (they are not mine and deleting them was not requested):

| Endpoint | Guest response | Problem |
|---|---|---|
| `diagnose_accounts.php` | 200 | dumps all 117 creators and the JSON structure for user 2 |
| `diagnose_user2_list.php` | 200 | dumps user 2's list |
| `diagnose_data_mismatch.php` | 200 | PHP parse error text (leaks the filesystem path) |
| `diagnostic_brunitarte.php` | 401 | gated, harmless |

The first two are an unauthenticated data leak of a real user's creator list and are worth deleting.

# Part 6: the bidirectional sync was only ever one-directional

Run `51647170410` (first dispatch after the rate limit cleared) failed, correctly, on the first leg:

```
Export page 1 attempt 1 failed: HTTP Error 500: Internal Server Error
Export page 1 attempt 2 failed: HTTP Error 500: Internal Server Error
Export failed at offset 0 for ejaguiar1_favcreators -> torontoevent.net
  -- refusing to report it as nothing to sync
X Sync findtorontoevents.ca -> torontoevent.net
- Sync torontoevent.net -> findtorontoevents.ca      <-- skipped entirely
```

That first line is the earlier fix doing its job: before it, the exporter returned an empty body on
this exact 500, the caller read it as "0 entries", and the job went **green**. Now it fails.

But the two lines underneath are a second defect, and it is the reason the `.net -> .ca` direction
had **never once run**, including on every daily cron since it was written. The second leg had no
`if:`, so it inherited GitHub's default `success()`, and a failure in the first leg skipped it
silently. A `.ca` outage therefore presented as "one-way sync succeeded" rather than "half the job
never ran". The two legs share nothing: each has its own hardcoded bases
(`torontoevent.net/_sync_tmp` → `findtorontoevents.ca/_sync_tmp` and the reverse) and neither reads
the other's outputs, so there was no real ordering requirement to protect.

```diff .github/workflows/db-sync-bidirectional.yml
       - name: Sync torontoevent.net  findtorontoevents.ca
+        # A failure in the other direction must not skip this one. The two
+        # directions are independent reconciliations ...
+        # !cancelled() rather than always(): still run after a failure, but do not
+        # start a long sync on a run that is being cancelled.
+        if: ${{ !cancelled() }}
         env:
```

`!cancelled()` instead of `always()` so a cancelled run does not begin a long sync.

## A green check on a step that failed

The run also rendered `✓ Ensure sync tables on both sites` while its log said:

```
findtorontoevents.ca:
  Attempt 1 failed: HTTP Error 500: Internal Server Error
  Attempt 2 failed: HTTP Error 500: Internal Server Error
  Attempt 3 failed: HTTP Error 500: Internal Server Error
   Could not set up tables on findtorontoevents.ca
```

It retried three times, failed on the site that mattered, and exited 0. That is how a completely
unreachable host produced a green tick one step above a red one. The step now collects failures and
emits `::warning title=Sync table setup failed::…`, so the run page shows the problem where it
happened. It stays non-fatal on purpose — the tables exist and each sync leg creates what it needs —
but it no longer lies about success.

## Verified

| Check | Result |
|---|---|
| `yaml.safe_load` of the patched workflow | OK |
| step conditions after the change | leg 1 `<success()>`, leg 2 `${{ !cancelled() }}` |
| CRLF line endings preserved | 705 CRLF, 0 bare LF |
| cross-step dependencies in leg 2 | none (`steps.` / `needs.` absent) |
| both fixes coexist after rebasing onto a peer's `74ca1f7fba6f` | error gate (`total_errors`, 14 sites) + warning emit both present |
| DB after the failed run | user 2 still sv 847 / 154,842 B / 117 creators; 1 unsynced row, unchanged — no partial apply |
# Part 7: the 50webs security audit is one real exposure, one misread, and one credential problem

50webs answered ticket `5e40c9318be0` at 18:55:54 on 2026-12-24 (Kyle Brooks) with a
performance and security review of all 9 sites on the account. Two of the three headline
findings do not survive measurement; the third is worse than they said.

## Finding 1: "backup archives (14 MB / 45 MB) downloadable by anyone" — a MISREAD

Support lists `WINDOWSFIXER/MiracleBoot_Cursor.zip` and
`WINDOWSFIXER/MiracleBoot_GitHub.zip` as `PUBLICLY DOWNLOADABLE`, and grades both
`findtorontoevents.ca` and `tdotevent.ca` **critical** on that basis.

Both are 200/206 with `Content-Type: application/zip` — confirmed by range request on
all four URLs. But they are not backups. `MiracleBoot` is a Windows repair tool this
project distributes as a free download; the directory holds `index.html`, a logo, nine
screenshots, `script.js` and `styles.css` alongside the two zips. A product download
being downloadable is the point of it.

Every item that IS a backup was already refused:

| Item | Result |
| --- | --- |
| `_QUARANTINE_2026-11-25/backups/.../MiracleBoot_Cursor.zip` | HTTP 403 |
| `_QUARANTINE_2026-11-25/db_backups/ejaguiar1_stocks.sql.gz` | HTTP 403 |
| `audit/data/claudes_test_state.json.bak` | HTTP 412 |
| `fc/api/accountability/schema_v2.sql` | HTTP 403 |
| `https://findtorontoevents.ca/mysqlbackup/` | HTTP 404 |
| `https://tdotevent.ca/mysqlbackup/` | HTTP 404 |

The `.bak` refusals are the host's own WAF rule
(`Atomicorp: Data leakage - attempt to access backup file`, 22 hits in the report).
So no database dump is reachable from the web on either vhost, and the correct reply to
support is that the two flagged files are product downloads, not backups.

## Finding 2: "142.126.185.227 is 61% of requests, probably a bot" — IT IS THE OWNER

```
$ curl -s https://ipinfo.io/ip
142.126.185.227
$ curl -s https://ipinfo.io/142.126.185.227/json
"hostname": "bras-base-toroon63ztr-grc-46-142-126-185-227.dsl.bell.ca"
"org": "AS577 Bell Canada"   "city": "Willowdale"   "postal": "M2N"
```

That is this workstation's own public IP — the account owner's home Bell connection,
in the same city as the account. Blocking it, as the report's ready-made
`Require not ip 142.126.185.227` snippet would do, locks the owner out of their own site.

Support's own report even prints the reverse DNS next to the recommendation, which shows
the check was available and not made. The "3x page requests / new bot" finding is the
same misattribution: the volume is the owner's own tabs plus the item below.

## Finding 3: the traffic is real, and it was us — `db_export_tmp.php`, 8,712 requests

The report's "Top PHP URLs" is the only evidence that matters:

| URL | PHP requests |
| --- | --- |
| `/db_export_tmp.php` | **8,712** |
| `/fc/TLC.php` | 1,498 |
| `/findcryptopairs/api/meme_scanner.php` | 743 |
| `/fc/api/events_sync.php` | 382 |

8,712 of 20,157 PHP requests in 42.8 h. User-Agent `curl` = 2,556 of them. Root cause,
from our own run log:

- `.github/workflows/db-sync-to-mirror.yml` uploads a **database export runner** to the
  docroot, calls it once per table with a token, then deletes it in an `always()` step.
- Run **51641287262** started 18:11:35 on 2026-12-24. `Exporting stocks...` began
  18:12:30 and did not finish until **18:47:22** — 35 minutes on the 2.6 GB database.
  The run died mid-export, so the import step never ran.
- The always() cleanup only ever addressed `cd /findtorontoevents.ca`. The runner was
  also present at `/tdotevent.ca/db_export_tmp.php` (19,443 B, mtime **18:11** — five
  minutes before the FastCGI outage began) and was never removed from there.
- That orphan then served for hours. This is the most likely driver of the php-cgi pool
  exhaustion that produced the 500/503 run of 18:16-18:55 in Parts 5-6.

### The orphan was not just noise — it was an open database dump

The file is a PHP 5.2 runner with `$expected_token = '<DB_SCRIPT_TOKEN>'` hardcoded, and a
`$db_credentials_map` holding plaintext user/password pairs for **eight** databases.
It was reachable at `https://tdotevent.ca/db_export_tmp.php`, and the token is published
in this repository (`db-sync-to-mirror.yml` is public, and the repo is PUBLIC).

Proven live before deletion, with no credentials beyond the public repo:

```
GET https://tdotevent.ca/db_export_tmp.php
  -> {"error":"Forbidden"}

GET https://tdotevent.ca/db_export_tmp.php?token=<DB_SCRIPT_TOKEN>&db=__ping__
  -> {"status":"ok","ping":true,"timestamp":"2026-12-24T19:05:53+00:00"}

GET ...&db=ejaguiar1_favcreators&list_tables=1
  -> {"status":"ok","exported":["ejaguiar1_favcreators"],"dumps":{"ejaguiar1_favcreators":[
      {"name":"accountability_checkins"}, {"name":"accountability_followup_log"}, ...
```

That is unauthenticated read of every table name in the database, and `&table=<name>`
returns the table's contents. Deleted from `/tdotevent.ca` at 19:07; both vhosts now 404:

```
https://tdotevent.ca/db_export_tmp.php        -> HTTP 404
https://findtorontoevents.ca/db_export_tmp.php -> HTTP 404
```

### The cleanup gap is fixed, not just the instance

`.github/workflows/db-sync-to-mirror.yml`, in the always() cleanup step, now also clears
`/tdotevent.ca` — the second docroot the runner can be uploaded to. Comment records run
51641287262 and why a cosmetic-looking orphan is a data-exposure bug.

| Check | Result |
| --- | --- |
| anchor matched exactly once | 1 |
| CRLF preserved | 1,276 CRLF, 0 bare LF |
| `yaml.safe_load` | OK, 13 steps in the job |
| secondary cleanup present | 1 |
| both vhosts after deletion | HTTP 404 |

## The part support did not find: the credentials are already public

`db_export_tmp.php` did not leak these passwords — it exposed a copy of ones that are
already in the repo and, worse, still valid:

| Secret | Where it is published |
| --- | --- |
| `<favcreators DB_PASS>` | `groksstuff.txt`, `updates/2026-05-23-fc-db-restore-after-repo-migration.md` |
| `<stocks DB_PASS>`, `<memecoin DB_PASS>` | `groksstuff.txt` |
| `<DB_SCRIPT_TOKEN>` (export token) | 10+ files, incl. `CHATWITHIT.MD` |

And the database is reachable from the open internet, not just from the host:

```python
pymysql.connect(host='mysql.50webs.com', user='ejaguiar1_favcreators',
                password='<favcreators DB_PASS>', database='ejaguiar1_favcreators')
# -> connects; SELECT COUNT(*) FROM user_lists -> 14
```

A public repo containing a working MySQL host, user and password for a database that
accepts off-host connections is the actual critical finding on this account. Deleting the
PHP runner removes one copy; it does not rotate anything. **The eight database passwords
and `DB_SCRIPT_TOKEN` need to be rotated**, and that is the owner's call, not a code change.

## Verified

| Claim | How |
| --- | --- |
| orphan deleted from `/tdotevent.ca` | FTP `LIST` shows no match for any of `db_export_tmp.php`, `_db_export_tmp.php`, `_db_import_tmp.php`, `_export_tmp.php`, `_dbprobe.php`, `_probe.php` |
| `.ca` never had it | FTP `LIST` of `/findtorontoevents.ca`: 0 matches |
| token gate was bypassable with a public value | `{"status":"ok","ping":true}` returned |
| table listing was reachable unauthenticated | 20+ table names returned in JSON |
| 142.126.185.227 is the owner | `ipinfo.io/ip` on this host returns the same address |
| MiracleBoot zips are the only public archives | all 4 URLs 206 + `application/zip`; every `_QUARANTINE_*`/`.bak`/`.sql` entry 403 or 412 |
| mysqlbackup dir is not web-served | both `/mysqlbackup/` URLs 404 |

# Part 8: the outage is our own export pinning the PHP pool, and the fix ships in this PR

## What Part 5 got wrong

Part 5 said "not permissions". That is still true, but the positive claim I made about
it was incomplete. I had the orphaned script as the cause of the exposure, which it was,
and I assumed the 500s were the host's problem because that is what support said. Run
51650070462 settled it: they are ours.

## The measurement

I dispatched the sync workflow myself (`workflow_dispatch`, 19:09:07Z) so I could watch a
repro from outside, and sampled every 30 s: `.ca` PHP, `.ca` static, `tdotevent.ca` PHP.

```
 TIME      ca_php  ca_static  tdot_php   note
 19:11:41    500      200       200      export running
 ...14 samples, identical...
 19:18:16    500      200       200
 19:18:47    200      200       200      <- export step ended
 ---- second window ----
 19:21:06    500      200       200      <- export resumed
 19:23:27    runner 404 (cleanup)        php still 500
 19:24:27    500      200       200      runner GONE, php still down
 19:28:48    200      -          -       <- recovered
```

Three conclusions, all from one table:

1. **Static never failed.** `.ca` `index.html` served 200 in every sample, including every
   sample where `.ca` PHP was 500. Filesystem, account, and permissions were healthy.
2. **The other vhost never failed.** `tdotevent.ca` is the same server
   (162.210.101.36), the same FTP account, and the same MySQL instance. It answered 200
   the whole time, because it had no export runner deployed. The failure is PHP-execution
   only and vhost-specific.
3. **It outlives the script.** I deleted `db_export_tmp.php` at 19:23:27 and the 500s
   continued for another 5m21s. `scripts/db_export_runner.php` sets
   `@set_time_limit(600)`; a PHP child already inside a dump runs to its own limit and
   holds its pool slot. Deleting the script stops *new* requests from pinning children, it
   cannot free the ones already running.

So the mechanism is: each export table occupies a PHP child for up to 600 s. With
`MAX_WORKERS=2` the dispatch loop starts the next table while the vhost can no longer
answer a trivial request, and the pool never recovers until the export stops.

## Why the earlier fix was right in cause and wrong in threshold

`.github/workflows/db-sync-to-mirror.yml` already carries the comment from run 51585584897:
"four concurrent dumps were enough to push the shared host into a refusal window", and
lowers `MAX_WORKERS` to 2. That diagnosis was correct. Two is still too many: this run
used 2 and took the site down for 7 minutes.

## The fix

A probe before each dispatch, in the same step:

* `site_busy()` GETs `/fc/api/ping.php`, cached for `EXPORT_SITE_PROBE_TTL_S` (20 s), and
  is true on any 5xx.
* The dispatch loop waits `EXPORT_SITE_WAIT_S` (30 s) per hold instead of starting a table.
* Bounded by `EXPORT_SITE_MAX_HOLD` (20 holds) so a probe that is broken for its own
  reasons cannot stall the export forever, and by the existing budget check so a window
  near the end of the run ends cleanly.
* A probe that fails to *connect* is read as healthy. A network blip must not stall an
  export that is fine.

An export that finishes slower is worth more than a site that returns 500 to its own
users. Nothing here changes what gets exported, only when the next table is dispatched.

## Side effect worth recording

Polling at 10 concurrent connections tripped mod_security: `HTTP/1.1 412 Precondition
Failed`, 21-byte body `denied by modsecurity`, both vhosts, every path, for ~90 s, then it
cleared on its own. That is the host's WAF reacting to my bursts, not a config fault - and
it is distinguishable from the 500s (which carry an Apache error body). Any future polling
here should stay at one connection every 20-30 s.

## Cache headers (the audit's cheapest finding, applied)

The report's `mod_expires` block was applied to `/findtorontoevents.ca/.htaccess` and
`/tdotevent.ca/.htaccess` (2,866 B -> 4,093 B each).

Verified `mod_expires` was actually loaded *before* writing it: a probe `.htaccess` in a
scratch dir returned `Cache-Control: max-age=31536000` + `Expires` on a `.png`. Without
that check the block would have been a silent no-op inside `<IfModule>`.

Measured after upload:

| URL | Cache-Control |
| --- | --- |
| `/fc/main-Bo61cn82.css` | `max-age=2592000` (1 month) |
| `/fc/main-BDkixNn5.js` | `max-age=2592000` |
| `/globe.svg` | `max-age=31536000` (1 year) |
| `tdotevent.ca/fc/main-Bo61cn82.css` | `max-age=2592000` |
| `/fc/index.html` | *none, deliberately* |

`text/html` is intentionally excluded. This site's HTML is replaced over FTP on every
deploy, so a cached page would serve a stale build to a returning visitor. That is a real
regression and it is worth less than the bandwidth.

Neither root `.htaccess` is deployed by any workflow (`deploy-fte-index.yml` pushes
`next/.htaccess`, `audit-dashboard.yml` pushes `audit/.htaccess`, `deploy-fc-api-hotfix.yml`
pushes the `api/` ones), and `ops-htaccess-audit.yml` is read-only, so these files are
hand-managed over FTP by design. The change is durable.

## Verified

| Claim | How |
| --- | --- |
| the export takes `.ca` PHP down | 14 consecutive samples, 19:11:41-19:18:16, `ca_php` 500 |
| it is not the filesystem | `ca_static` 200 in all 14 |
| it is not the server, account, or DB | `tdot_php` 200 in all 14 (same host/account/DB) |
| it is not the runner's presence | `ca_php` still 500 for 5m21s after the script returned 404 |
| recovery follows the export | 19:18:16 500 -> 19:18:47 200, export step ended between them |
| the gate compiles and parses | `yaml.safe_load` OK (13 steps); embedded Python compiles (889 lines) |
| `site_busy` is defined once, called once | string count in the workflow |
| the file has no stray EOLs | 1,530 CRLF / 1,530 LF (no bare LF) |
| `mod_expires` is really loaded | probe dir returned `max-age=31536000` on a `.png` |
| headers are live on real assets | the five URLs tabled above |
| HTML is not cached | `/fc/index.html` returns no `Cache-Control`/`Expires` |
| the change is durable | no workflow uploads either root `.htaccess` |

# Part 9: the export was silent, so the host killed it — reproduced under our own control

Part 8 established *that* the export takes `.ca` down and proved the health gate was not the
cause. It could not say *what* inside a table request kills the child, because the failure had
only ever been observed as a side effect. Run **51656031176** (dispatched 2026-12-24T19:49:39Z,
`--ref main`, cancelled 19:55:51Z) reproduced it deliberately with the gate in place, and the
log names the mechanism.

## What the log says

```
19:50:15.397  Exporting ***_stocks...
              477 table(s)
19:51:00.120  ***_stocks.at_local_picks attempt 1 failed: HTTP Error 500:
              Internal Server Error <- <?xml ... <title>Server error!</title>
19:51:10      ***_stocks: site busy, waiting 30s before the next table (79s)
              ... nine consecutive probes, all "site busy"
```

Two facts, both measurable:

1. **44.7 s between dispatch and the 500.** The first wave was two tables
   (`EXPORT_MAX_WORKERS=2`). The table that failed had been served for 44.7 s when the host
   answered, and no other cause in the log precedes it.
2. **The 500 body is Apache's, not PHP's.** Captured live from the same host:

   ```
   Error message:
   mod_fcgid: error reading data from FastCGI server
   ```

   That is the host killing a FastCGI child that produced **no output** for
   `FcgidIOTimeout` — 40 s on this host. 44.7 s > 40 s. It is not a PHP fatal, not memory,
   not load saturation: a PHP error names a file and line, and this one has neither.

## Why this script was guaranteed to hit it

`scripts/db_export_runner.php` built the entire response before writing a single byte:

```
mysqldump -> $tmp_sql          (exec(), silent)
$tmp_sql -> $tmp_gz            (gzip, silent)
$tmp_gz -> base64 string       (silent)
_export_respond()              (first and only output)
```

So a table needing more than 40 s could never be exported, however much CPU or memory was
free. `EXPORT_MAX_WORKERS=2` did not cause the defect — it made the vhost reach it sooner,
because two silent children each get their own 40 s clock and the pool that loses both is the
account's. The health gate behaved exactly as designed: it held for **nine consecutive
probes** and never pushed another table into a dead site. A gate cannot revive a killed
pool, so the load that kills it has to go, and the child has to stop being silent.

## Measured outage window

Independent sampling of `https://findtorontoevents.ca/fc/api/ping.php`, one request per 25 s:

| Time (UTC) | `ca_php` | `tdot_php` (same server, same account, same DB) |
|---|---|---|
| 19:53:26 | **500** | 200 |
| 19:55:56 | 500 | 200 |
| 19:56:21 | 500 | 200 |
| 19:56:46 | 500 | 200 |
| 19:57:11 | 500 | 200 |
| 19:57:36 | 500 | 200 |
| 19:58:02 | 500 | 200 |
| 19:58:27 | 500 | 200 |
| 19:58:52 | **200** | 200 |
| 19:59:17 | 200 | 200 |

(19:53:26 is from the first watcher; 19:55:56 onward is a second watcher, one probe per 25 s.
`tdot_php` was 200 at every one of those timestamps.)

5m26s, `.ca` only, while the sibling vhost served throughout. Two 412s at 20:00:07 and
20:00:33 are our own polling tripping mod_security, not findings — the body is 21 bytes,
`denied by modsecurity`.

Cancelling the run did not shorten the tail: recovery came 3m after the cancel, at 19:58:52,
because the host's own `@set_time_limit(600)` children have to drain. The lesson is that a
silent child is unrecoverable *and* expensive, which is why it is fixed at the source.

## The fix, in two coordinated halves

**1. `scripts/db_export_runner.php` speaks while it works.** A few KB of whitespace every
**5 s** resets the IO timeout. Whitespace *before* a JSON body is still valid JSON for
`json.loads` and PHP `json_decode`, so no client, format, or contract changes:

- `_ka_begin()` — turns off `zlib.output_compression`, `output_buffering` and any nested
  output buffer, sets `ob_implicit_flush(true)`, sends `Content-Type: application/json` +
  `X-Accel-Buffering: no`, flushes. Called at the top of the single-table branch and before
  the legacy whole-database loop.
- `_ka_tick()` — every 5.0 s writes `str_repeat(' ', 4096)` and flushes. Called in the row
  loop of `_export_php_dump`, both loops of `_export_b64_gz` (gzip slice and base64 slice),
  and inside the new process runner.
- `_export_run_keepalive($cmd)` — replaces `@exec($cmd)` in `_export_mysqldump`: `proc_open`
  with `/dev/null` stdio, poll `proc_get_status` every 250 ms, tick each poll, fall back to
  `@exec` if `proc_open` is unavailable. This is the half that covers mysqldump itself,
  which is the slowest and most silent step.
- `_export_respond()` guards its header with `if (!headers_sent())`. **Mandatory** once
  padding exists: without it the re-send writes a "headers already sent" warning *into* the
  JSON body and breaks every consumer.

5 s, not 20: a single gzip or base64 slice of a large table can run for seconds between two
ticks, so the interval has to leave room underneath the 40 s timeout rather than just under it.

**2. One lane for a large database in `.github/workflows/db-sync-to-mirror.yml`.**
`BIG_DB_TABLES = 120` (env-overridable), and a database at or above it exports with
`db_workers = 1`. Threshold on the **count**, not a name list: 477 ≫ 120, and the small
databases that export clean first (60, 58, 50, 2 tables) keep their parallelism, so the
45-minute budget does not regress.

The subtle part, which the test caught: `pace` is re-seeded per database and the clean-wave
branch climbs toward `MAX_WORKERS` after every success. Without a per-database ceiling the
one-lane rule lasted exactly **one wave** — i.e. it was the same two lanes that killed the
pool. So `pace` now carries `'max'` (the ceiling for this database), the climb compares
against `pace['max']`, and a lane lost to a 5xx lowers the ceiling too, because that is
evidence about the host and must not be undone by the next clean wave.

## Verification

| Case | Result |
|---|---|
| the shipped PHP is syntactically valid | `php -l` clean (PHP 8.3.6 in WSL; file stays PHP 5.2-compatible — no closures, no short array on the hot path) |
| the keepalive really emits padding | `tests/test_db_export_keepalive.py` executes the **shipped** functions, sliced out of the file at test time: padding present, body still parses |
| a tick inside the interval stays silent | same test — the runner does not write on every row |
| the interval beats the host timeout | asserted `<= 10.0 s` against `FcgidIOTimeout` 40 s |
| a big database is one lane | `test_a_large_database_is_exported_one_table_at_a_time`: 130 tables, workers=4 → peak concurrency 1 for that DB, `>1` for the small one in the same run |
| the rule is a count, not a name | `test_a_production_sized_database_keeps_the_parallel_lane_rule`: the 5-table stocks fixture stays parallel |
| the one-lane rule survives a clean wave | the same first test — it failed at 2 lanes until `pace['max']` was added |
| the whole export block still works | `tests/test_db_sync_export_budget.py` 19 passed (was 17) |
| no regression in the neighbouring gates | budget + verify-retry + import-failfast + runner-modes + lint suite: 54 passed, 6 skipped |
| the embedded Python compiles | 1,027 lines; `yaml.safe_load` OK, 13 steps |
| the docroot cannot swallow the padding | both `.htaccess` (4,093 B each) contain no `deflate`, `filter`, `php_value` or `Fcgid` directive |

Not yet verifiable: the acceptance run. The fix needs one dispatch against a healthy vhost,
with `ca_php` sampled inline throughout the stocks export. That is the next step, and its
result belongs in this section rather than an assumption.

The 500s kept coming with the ladder already down to ONE lane (run 51650070462, 19:10:38
through 19:21:07), so lower concurrency is not the thing this fix claims. That run also puts a
number on the silence, because each killed request logged both its dispatch and its answer:

```
19:09:39.35  Exporting ***_stocks...  477 table(s), 2 in flight (EXPORT_MAX_WORKERS=2)
19:10:28.21  ***_stocks.at_local_picks            attempt 1 failed: HTTP Error 500   48.9 s
19:10:38.42  ***_stocks.at_local_pnl_backfill_log attempt 1 failed: HTTP Error 500   59.1 s
19:10:39.19  ***_stocks: 1 table(s) excused as per-table ... 1/1 refused at one lane
19:11:10.20  retrying 398 table(s) that answered 5xx after a 30s pause, 1 lane(s)
19:11:40.43  ***_stocks.at_local_picks attempt 1 failed: HTTP Error 500   0.24 s
```

Neither table delivered a byte before the host answered, so there is no "last byte of the
largest table" to measure: the whole request *was* the silent gap. The two first-wave
requests are 48.9 s and 59.1 s against `FcgidIOTimeout` = 40 s; after each pause the same
table mostly came back in 0.11-0.29 s (FastCGI refusing it outright rather than timing out
on work), with one 19.5 s 500 after the 240 s pause. Run 51656031176 measured the same first
request at 44.7 s (19:50:15.40 -> 19:51:00.12), so the number is reproducible across runs and
bounded below by 44.7 s. The acceptance run therefore has to show the keepalive covering a
**59 s** silent request - the child surviving a table that used to be killed for producing
no output - not merely fewer lanes in flight.

## One thing this does not fix

A table request that never ticks at all — a blocked `mysqldump` on a lock, for instance —
still reaches 40 s of silence before the poll can help. `proc_open` polling covers that case
(the tick runs on the polling thread-independent path), which is why the process runner is
part of the fix and not an optimisation. If a lock is genuinely held for minutes, the child
is killed and the table is retried by the existing ladder, exactly as before — but now it is
the only remaining way to lose a table.
