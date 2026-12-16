# 2026-12-16 — [torontoevent.net] Spike Scanner: PHP 8 fatal in spike_scanner.php

## What was broken
The `[torontoevent.net] Spike Scanner` workflow has been red on every run since
2026-12-15 17:06Z (41 consecutive). The workflow checks the scan body for `"ok":true`
(commit 86f071259f, 16:45Z) and the body is EMPTY (log line `spike_scan: `, ~1.1s).

torontoevent.net runs PHP 8.3.37 (GoDaddy); findtorontoevents.ca runs PHP 5.2.17
(50webs). Two PHP 8 problems in `live-monitor/api/spike_scanner.php`:

1. **Literal passed to a by-reference parameter** — `_ss_scan_crypto_internal()`
   called `$ins->bind_param('ssssdddddddisssss', $pair, 'CRYPTO', ...)` with the
   literal string `'CRYPTO'`. `mysqli_stmt::bind_param` args are by-ref, so this is a
   fatal `Cannot pass parameter by reference`. The same block repeats the call with
   `$cls` a few lines later — the first call was a leftover.
   It only runs when a crypto spike is detected; baselines on .net are stale
   (last_scan 2026-04-03) so vol_ratio is huge → every run hits it.
2. **No `mysqli_report(MYSQLI_REPORT_OFF)`** — PHP 8.1+ defaults mysqli to
   `MYSQLI_REPORT_ERROR|MYSQLI_REPORT_STRICT`, so any SQL error throws
   `mysqli_sql_exception` (empty body with error_reporting(0)/display_errors=0).
   `db_connect.php` and `pair_fingerprint.php` already call
   `mysqli_report(MYSQLI_REPORT_OFF)`; spike_scanner.php did not.

## What changed
- Deleted the first `bind_param` call that passed the literal `'CRYPTO'` (kept the
  `$cls` call).
- Added `if (function_exists('mysqli_report')) { mysqli_report(MYSQLI_REPORT_OFF); }`
  right after the `db_config.php` require, matching db_connect.php.

## How to verify
After merge + deploy, re-run the workflow. Expected: `spike_scan: {"ok":true,...}`
and a green run; body no longer empty. The stale message "Reconcile
secrets.LIVE_MONITOR_KEY" is misleading for this failure — auth passes (bad keys
return JSON `{"ok":false,"error":"Unauthorized"}`, not an empty body).

Ref #2394. Paper only.
