# 2026-12-15 — Credential-family fixes: fail-loud auth + 50webs admin key resolution

Covers issues #2214, #2319, #2324, #2300 (credential-family sweep).

## What was broken

1. **Masked "Unauthorized" / "ok": false responses in workflows.**
   - `spike-scanner.yml` (and the `torontoevent.net` twin) called the PHP admin
     endpoints and ignored the body: the endpoints answer **HTTP 200** with
     `{"ok":false,"error":"Unauthorized"}`, so `curl` exits 0 and the step stayed
     green. The `|| true` in `spike-scanner.yml` hid even transport failures.
   - `torontoevent-goldmine-tracker.yml` called a non-existent action
     `archive_and_check` (PHP returns `Unknown action`) with no key, and its
     `|| echo '{...timeout...}'` fallback turned every failure into a log line.
   - `scrape-events.yml` gated the GET sync fallback on HTTP 200 only;
     `events_sync.php` returns HTTP 200 with
     `{"ok":false,"error":"Database connection failed: Access denied for user
     'ejaguiar1_events'@'localhost' (using password: YES)"}`, yet the step
     printed "Database sync triggered successfully".

2. **`getenv('ADMIN_API_KEY')` is always empty on 50webs shared hosting.**
   `live-monitor/api/db_config.php` documents that 50webs cannot set custom PHP
   env vars via `.htaccess` so `getenv()` returns false, and the authoritative
   store is the FTP-deployed `.env` file read by `_lm_cred()`. The three admin
   endpoints (`spike_scanner.php`, `pair_fingerprint.php`, `goldmine_tracker.php`)
   called `getenv('ADMIN_API_KEY')` directly, so the expected key was `''` and
   every admin call was denied regardless of the GitHub secret.

3. **Credentials validation (read-only).** All ten `ejaguiar1_*` databases on
   `mysql.50webs.com` authenticated with the user-supplied credentials
   (10/10 `SELECT 1` OK). The hardcoded fallback `'event123'` in
   `favcreators/docs/api/events_db_config.php:73` fails with 1045 — the live
   events DB needs `EVENTS_MYSQL_PASSWORD` deployed (see follow-up below).

## What changed

- `.github/workflows/torontoevent-spike-scanner.yml` — capture response and
  fail unless body contains `"ok":true` (same pattern as merged PR #2382).
- `.github/workflows/torontoevent-goldmine-tracker.yml` — add workflow-level
  `SM_ADMIN_KEY`, use `action=archive&key=$SM_ADMIN_KEY`, validate `ok` via
  python3 (fail step on Unauthorized).
- `.github/workflows/scrape-events.yml` — validate JSON `ok` field of
  `events_sync.php`; `::error::` + exit 1 on failure.
- `live-monitor/api/spike_scanner.php`, `pair_fingerprint.php`,
  `goldmine_tracker.php` — resolve admin key via
  `_lm_cred('ADMIN_API_KEY', isset($ADMIN_API_KEY) ? $ADMIN_API_KEY : '')`
  (getenv → $_ENV → FTP-deployed `.env`).
- `live-monitor/api/db_config.php` — define
  `$ADMIN_API_KEY = _lm_cred('ADMIN_API_KEY', '')` as canonical source for
  the endpoints and deploy-time injection.

(`spike-scanner.yml` and `goldmine-tracker.yml` were fixed on main by merged
PRs #2382 and #2370, so this branch leaves them untouched.)

## How it was verified

- `php -l` clean on all four PHP files.
- _lm_cred resolution tested under `getenv`, `$_ENV`, and `.env`-file fallback
  (each returned the expected value; absent all sources returns `''`).
- `actionlint` clean on the three changed workflows.
- Python guard snippets tested: `{"ok":false,"error":"Unauthorized"}` → exit 1,
  `{"ok":true,...}` → exit 0, timeout fallback → exit 1.
- Live probes (read-only):
  - `GET .../spike_scanner.php?action=status` → `total_scans: 0, last_scan: "never"`
  - `GET .../goldmine_tracker.php?action=archive` → `{"ok":false,"error":"Unauthorized"}`
  - `GET .../events_sync.php` → HTTP 200 with `Access denied for user 'ejaguiar1_events'@'localhost'`

## Follow-up requiring owner/deploy action

- Deploy `live-monitor/api/*.php` + `.env` containing `ADMIN_API_KEY` (matching
  the `LIVE_MONITOR_KEY` GitHub secret) to findtorontoevents.ca and
  torontoevent.net.
- Deploy `EVENTS_MYSQL_PASSWORD` (verified in scratch) into `fc/api/.env` /
  `.env.events` on 50webs; remove stale `'event123'` default at
  `favcreators/docs/api/events_db_config.php:73`.
- #2214 (db-sync-to-mirror 1045 on all 10 DBs) still needs the correct
  `TORONTOEVENT_DB_USER` / `TORONTOEVENT_DB_PASS` mirror secrets.
