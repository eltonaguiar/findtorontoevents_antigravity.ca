# Meme scanner (fixed endpoint): wrong DB password meant every scan persisted nothing

**Date:** 2026-12-10

## What was broken

`findcryptopairs/api/meme_scanner_fixed.php` connected to MySQL with a default password of
`'stocks'`, which does not authenticate against `ejaguiar1_stocks@mysql.50webs.com`. Two
consequences, both silent:

1. `action=stats` answered `{"ok":false,"error":"Database connection failed"}`.
2. `scanMemeCoins()` guards its log insert with `if ($db)`, so with a null handle it skipped
   the write and still returned `ok: true`. The workflow therefore reported a successful scan
   while the `meme_scanner_log` table received nothing.

Meanwhile `meme_scanner.php` — the original endpoint — connects successfully because it uses a
candidate list with `DB_STOCKS_PASSWORD` (fallback `testing123`) for the same account on the
same host. That is why the stats endpoint kept reporting `last_scan: 2026-12-09 21:39:27`
hours after the workflow's hourly scans "succeeded".

## What changed

- `getDB()` now uses `DB_PASS`, else `_msm_cred('DB_STOCKS_PASSWORD', 'testing123')`, where
  `_msm_cred`/`_msm_env_candidates` are ports of the exact lookup `meme_scanner.php` uses: the
  value comes from an `.env` file on the server (walking up to 6 parent dirs, plus
  `live-monitor/api/.env`), not from `getenv()` alone. Without that file lookup the endpoint
  could never authenticate.
- `scanMemeCoins()` returns `db_recorded: true|false` so a scan that could not be persisted is
  visible in the response instead of looking identical to one that was.

## Verification

- `php -l`: no syntax errors (PHP 8.3.37)
- `php -l` clean; `_msm_cred()` extracted from the patched file and unit-tested against a
  temporary `.env` beside the script → resolves the value (PASS)
- After deploy: `action=stats` should stop answering "Database connection failed" and a scan
  should report `db_recorded: true`
- Cross-check: `meme_scanner.php?action=stats` `last_scan` should advance after a scan that
  records a row

## Note on what this does NOT fix

`last_scan` in the original endpoint only advances when a *winner* is saved (observed: a scan
of 113 USDT pairs, 12 deep-analysed, 0 winners → `last_scan` unchanged). So `last_scan` is
"last winner time", not "last scan time". The workflow's freshness gate looks for a
`data_freshness` key that no endpoint returns; with the cron now reduced to hourly (`7 * * * *`)
that branch only warns, so it no longer produces the hourly reds.
