# Rapid Validation endpoints returned an empty 500 instead of an error

**Date:** 2026-12-10

## Symptom

`[torontoevent.net] Rapid Validation Engine` failed twice in a row (runs 48539825018 at 11:52Z and the 11:48Z run) at the
"Checking Deployed Status" step:

```
=== Checking Deployed Status on torontoevent.net ===
Status response (unparseable):
##[error]Process completed with exit code 1
```

The workflow is behaving correctly. Probed directly:

```
HTTP/1.1 500 Internal Server Error
Server: Apache
X-Powered-By: PHP/8.3.37
Content-Length: 0
Content-Type: application/json
```

An empty body, so the workflow's `json.loads` fails and it cannot say *why*.

## Root cause

Both endpoints assume `mysqli_connect()` exists. This host runs PHP 8.3 **without the mysqli extension**, so the call is a
fatal `Error`, and with `display_errors=off` the body is empty. Reproduced exactly on a local PHP 8.3.37 that also lacks
mysqli:

```
Fatal error: Uncaught Error: Call to undefined function mysqli_connect() in
  rapid_validation/api/rapid_signal_engine.php:31
```

A second, related failure on `findtorontoevents.ca`: its `run_validation.php` returns
`Call to undefined function http_response_code()` in an **HTTP 200** HTML page — a fatal on the unauthorised branch that a
client cannot distinguish from success.

## What changed

- `rv_emit()` / `rv_shutdown()` helpers: JSON is always emitted, and a shutdown handler converts any uncaught fatal into
  `{"ok":false,"error":"fatal: …","at":"file:line"}` instead of an empty body.
- `http_response_code()` is now called only when `function_exists()`, with an `HTTP/1.1` header fallback.
- Explicit guard before connecting: if `mysqli_connect` is unavailable the endpoint answers
  `{"ok":false,"error":"mysqli extension unavailable on this host","db":"unavailable"}` with 503.
- **`status` no longer lies**: `ok` was a hardcoded `true`, so a host with no database reported `ok:true` with all-zero
  counts. `ok` is now `(bool)$conn` and a `db` field says `connected` / `unavailable`.

No gate was weakened; the change makes failures *legible*, and makes one false-success field honest.

## Verification

`php -l` clean on both files. Executed the three paths under PHP 8.3.37 with **no mysqli**, `display_errors=0`:

| case | before | after |
|------|--------|-------|
| `?action=status`, mysqli absent | fatal, empty body | `{"ok":false,"error":"mysqli extension unavailable on this host","db":"unavailable"}` |
| non-status action, bad key | fatal on `http_response_code` (on the affected host) | `{"ok":false,"error":"Unauthorized"}` |
| `run_validation.php`, bad key | fatal on `http_response_code` (on the affected host) | `{"ok":false,"error":"Unauthorized"}` |

## Still red, deliberately

With no mysqli the engine genuinely cannot answer, so the workflow will keep failing — but now with a parseable reason
naming the missing extension instead of `unparseable:`. Making it green needs **mysqli enabled on the hosts**, tracked
separately. The hardcoded credentials and API key in these two files are also tracked as a security issue and are NOT
changed here (removing them would take the endpoints down without a deployment-side secret store).
