# fetch-movies-v3 MySQL "Access denied" — fixed via FTP credentials deploy (2026-12-04)

## What was broken

`fetch-movies-v3.yml` (Refresh Movies Databases, cron `3 7 * * *`) was failing
because every DB-touching endpoint under `/MOVIESHOWS3/` on **findtorontoevents.ca**
returned a 500 with `[1045] Access denied for user 'ejaguiar1_tvmoviestrailers'@'localhost'`.

Root cause: `MOVIESHOWS3/api/db-config.php` reads credentials from env vars
(`EJAGUIAR1_TVMOVIESTRAILERS_USER/PASS`) or from a private include outside the
doc root (`.movies-db-private/credentials.php`). The private credentials file
on the 50webs host had a stale/wrong MySQL password.

Related history: `updates/2026-12-01-movies-refresh-500-diagnosis.md`,
`updates/2026-11-26-movieshows3-api-status-500-fix.md`.

## What was changed

**No repo code changed.** The fix was a config deploy over FTP:

1. Created `.movies-db-private/` directory on `ftps2.50webs.com` (user `ejaguiar1`)
   at the site root (outside the public doc root).
2. Uploaded `credentials.php` defining `ejaguiar1_tvmoviestrailers` with the
   correct password (recorded in `~/dbpasses.txt`).
3. torontoevent.net (GoDaddy) already had correct credentials — untouched.

## How it was verified (2026-12-04 ~04:58 UTC)

| Check | findtorontoevents.ca | torontoevent.net |
|---|---|---|
| `api/get-movies.php?limit=5` | ✅ 200, JSON, 8,174 records (4,244 movie / 3,930 TV) | ✅ 200, 8,176 records |
| CORS preflight `OPTIONS` on api | ✅ 204 | — |
| `log/api_status.php` (status oracle the workflow fingerprints pre/post) | ✅ `success:true`, last_update 2026-12-04 02:47:45 | ✅ |
| `fetch_new_content.php` (the refresh endpoint) **without** key | ✅ **403** `Unauthorized. Provide ?key=...` — key-gated, **not** a 500 DB-login failure | — |

The critical proof is the last row: the refresh endpoint now fails closed on the
auth gate (403) instead of dying on a DB login (500 `[1045]`). With the workflow's
sync key, the PHP side can now open its MySQL connection.

## Notes for the fleet

- The next scheduled run (cron `3 7 * * *`) should pass the refresh step; watch it.
- The OPTIONS-on-`fetch_new_content.php` 403 is expected — that endpoint gates on
  the key; only `/api/*` endpoints answer CORS preflight with 204.
- If the 500 `[1045]` reappears, suspect the 50webs password again (transient
  FTP auth issues have been seen on `ftps2.50webs.com`).
