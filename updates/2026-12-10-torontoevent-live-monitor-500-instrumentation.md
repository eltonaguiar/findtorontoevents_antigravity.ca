# torontoevent.net live-monitor 500s — self-describing DB failures (#2072)

**Date:** 2026-12-10
**Status:** diagnosis + instrumentation; secret value still needs confirming from the deploy log.

## What was broken

Every JSON endpoint under `https://torontoevent.net/live-monitor/api/` returned **HTTP 500 with a 0-byte body**
(`Content-Type: application/json`), while the same endpoints on `findtorontoevents.ca` returned 200:

| endpoint | before |
|---|---|
| `goldmine_maintenance.php?action=status` | 500, 0 B |
| `spike_scanner.php?action=status` | 500, 0 B |
| `goldmine_tracker.php?action=alerts` | 500, 0 B |
| `pair_fingerprint.php?action=status` | 500, 0 B |
| `db_connect.php` (direct) | 500, 0 B |

Measured from this seat at 15:39Z (five probes, 0.3 s each): the failure is immediate, so it is the MySQL
handshake, not a query or a timeout.

## Why it was invisible

`live-monitor/api/db_connect.php` did:

```php
$conn = new mysqli($servername, $username, $password, $dbname);
if ($conn->connect_error) { echo json_encode(...); exit; }
```

`new mysqli()` did not return a connection object: on PHP 8.1+ mysqli raises `mysqli_sql_exception` by default.
That exception is uncaught, so PHP aborts after `header('Content-Type: application/json')` has already been sent —
the client sees **500 with an empty body**. `db_config.php` also calls `error_reporting(0)`, so nothing reached the log.

## Change

1. `live-monitor/api/db_connect.php`
   - `mysqli_report(MYSQLI_REPORT_OFF)` before connecting, so a failed connect returns instead of throwing.
   - On failure: `http_response_code(503)` + `{"ok":false,"error":"Database connection failed","error_code":<errno>}`.
     A future break now says *which* failure it is (1045 bad credentials, 2002 host down, 1049 unknown DB) instead
     of 0 bytes.
2. `.github/workflows/torontoevent-deploy-live-monitor.yml`
   - The generator prints `user=<user> pass_len=<n>` (never the password) and emits `::error::` when
     `TORONTOEVENT_DB_USER` / `TORONTOEVENT_DB_PASS` are empty — that is the exact silent-deploy shape that produced
     this outage (the workflow previously wrote `'admin'`/`''` defaults and said only "db_config.php written").
   - The verify step now captures the response body and prints the first 200 chars, so `WARN … (500)` is followed by
     the reason rather than nothing.

## Root-cause hypothesis (to be confirmed by the next deploy log)

The generated `db_config.php` hardcodes `$servername = 'localhost'` and takes the user from
`secrets.TORONTOEVENT_DB_USER` (default `'admin'`), password from `secrets.TORONTOEVENT_DB_PASS` (default `''`).
Both secrets were last written **2026-12-10T14:20Z**, 21 minutes before the 14:41Z deploy that broke production.
Two plausible shapes, both now distinguishable in one run:

- secrets hold `admin` / empty → 1045 (or 2002) in the new JSON body;
- secrets hold a rotated password that no longer matches the GoDaddy MySQL user → 1045.

Independent evidence: on the shared 50webs host the rotated fleet password is good — `ejaguiar1_stocks` /
`<REDACTED-see-secret-rotation>` connected successfully from a non-hosted IP (`142.181.219.3`) while `admin` failed with
`1045 Access denied for user 'admin'@'142.181.219.3'`. So "admin" is not a valid user anywhere in this fleet.

## Verification

Pending the branch deploy: expect the log line `db_config.php written for torontoevent.net: user='…' pass_len=…`
and, on the four endpoints, either 200 (fixed) or a 503 body naming the mysqli error code.
