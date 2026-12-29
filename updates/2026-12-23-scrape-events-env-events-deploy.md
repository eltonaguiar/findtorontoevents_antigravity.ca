# 2026-12-23 — `scrape-events.yml` fails every run: stale `.env.events` on the 50webs `fc/api`**

## What was broken

`scrape-events.yml` calls `GET https://findtorontoevents.ca/fc/api/events_sync.php` at the end
of every run. The step fails on every 04:58Z schedule since 2026-12-16:

```
HTTP 200
{"ok":false,"pull_id":null,"events_synced":0,"events_updated":0,"events_inserted":0,
 "errors":[],"error":"Database connection failed: Access denied for user 'ejaguiar1_events'@'localhost' (using password: YES)"}
```

- `events_sync.php` (source in the Cursor history on this machine,
  `AppData/Roaming/Cursor/User/History/-2e319d89/7JOf.php`, line 24-25) does
  `require_once dirname(__FILE__) . '/events_db_config.php';` then
  `new mysqli($events_servername, $events_username, $events_password, $events_dbname)`.
- `favcreators/docs/api/events_db_config.php` reads `.env.events` from its own directory
  (`_events_db_read_env_file`, line 30), then falls back to the hardcoded `'event123'` (line 73).
- The committed `favcreators/docs/api/.env.events` (and `favcreators/public/api/.env.events`)
  contained `EVENTS_MYSQL_PASSWORD=event123456`.
- Verified against `mysql.50webs.com` (read-only): `ejaguiar1_events` with `event123456` -> 1045,
  `event123` -> 1045, `<REDACTED-see-secret-rotation>` -> LOGIN OK (7 tables). All 10 supplied 50webs accounts log in OK.
- No workflow deployed `.env.events` at all: `deploy-fc-api-hotfix.yml` deployed only `.env`
  (favcreators DB), so the server kept the stale/wrong file and every scrape-events run fails.

Also verified live: `https://findtorontoevents.ca/favcreators/api/events_sync.php` already answers
`{"ok":true,"pull_id":912,"events_synced":17401,...}`; only `/fc/api/events_sync.php` and
`tdotevent.ca/fc/api/events_sync.php` fail with the 1045.

## What changed

- `.github/workflows/deploy-fc-api-hotfix.yml`:
  - Generates `favcreators/docs/api/.env.events` at deploy time from
    `secrets.FINDTORONTOEVENTS_DB_CREDENTIALS['ejaguiar1_events']` (same secret the workflow
    already uses for `ejaguiar1_favcreators`). If the key is absent the file is removed and the
    deploy step prints `SKIP` for it (leaves the server's existing file untouched).
  - Adds `.env.events` to the FTP deploy lists for `findtorontoevents.ca/fc/api/`,
    `findtorontoevents.ca/favcreators/api/`, `tdotevent.ca/fc/api/`, `tdotevent.ca/favcreators/api/`.
  - The workflow triggers on push to `favcreators/docs/api/**`, so merging this PR deploys it.
- `favcreators/docs/api/.env.events` and `favcreators/public/api/.env.events`: replaced the stale
  `EVENTS_MYSQL_PASSWORD=event123456` with a credential-free template comment (repo is public;
  the real file is generated at deploy time).
- `favcreators/docs/api/events_db_config.php`: removed the dead hardcoded `'event123'` fallback
  (falls back to empty string, so a missing `.env.events` fails with 1045 instead of a magic password).

## How it was verified

- All 10 50webs credentials from the owner (`mysql.50webs.com`) log in OK read-only;
  `ejaguiar1_events` with `<REDACTED-see-secret-rotation>` -> LOGIN OK (7 tables); `event123456` and `event123` -> 1045.
- `actionlint -shellcheck= .github/workflows/deploy-fc-api-hotfix.yml` -> exit 0; YAML parses.
- Ran the workflow's *Generate .env files from secrets* Python block locally in a scratch dir with
  fake `FINDTORONTOEVENTS_DB_CREDENTIALS`: wrote `.env` and `.env.events` (with the events user/pass);
  with the events key missing it removes `.env.events` and prints
  `ejaguiar1_events not in DB_CREDENTIALS_JSON, leaving server file untouched`.
- `php -l` (PHP 8.3.6 on gx10) on the edited `events_db_config.php` -> `No syntax errors detected`.
- Live checks before the change: `findtorontoevents.ca/fc/api/status.php` -> db connected;
  `findtorontoevents.ca/favcreators/api/events_sync.php` -> ok:true; `/fc/api/events_sync.php`
  -> 1045.

## Verification after merge (to do)

Run/deploy the `deploy-fc-api-hotfix.yml` workflow (auto on push) then:
`curl -s https://findtorontoevents.ca/fc/api/events_sync.php` must return `"ok":true`
(not 1045), and the next `scrape-events.yml` run must be green.

## Remaining owner items

- `db-sync-to-mirror` scheduled run 2026-12-22 failed with "Access denied ... (using password: NO)"
  for the 8 DBs because `FINDTORONTOEVENTS_DB_CREDENTIALS` lacked those keys at 07:53Z; the
  secret was updated 15:43Z and a dispatch at 15:58Z succeeded (6/8 exported). Subsequent edits by
  Hermes (16:03-16:08Z) changed the export runner; the next scheduled run (06:58Z) will show if it
  is green.
