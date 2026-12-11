# FRED 400s were indistinguishable — surface the API's own error_message

**Date:** 2026-12-10

## Symptom

`worldclass-pipeline` run 48401342749 logs five identical-looking failures:

```
[fred_macro] ERROR: FRED fetch failed for T10Y2Y: 400 Client Error: Bad Request for url: ...
[fred_macro] ERROR: FRED fetch failed for UNRATE: 400 Client Error: Bad Request for url: ...
[fred_macro] ERROR: FRED fetch failed for VIXCLS: 400 Client Error: Bad Request for url: ...
[fred_macro] ERROR: FRED fetch failed for FEDFUNDS: 400 Client Error: Bad Request for url: ...
[fred_macro] ERROR: FRED fetch failed for DGS10: 400 Client Error: Bad Request for url: ...
```

`requests`' `str(e)` stops at the status line, so the log cannot say *why*.

## What the API actually returns

Both causes are HTTP 400, distinguishable only in the body:

```json
{"error_code":400,"error_message":"Bad Request.  Variable api_key is not set. ..."}
{"error_code":400,"error_message":"Bad Request.  The value for variable api_key is not registered. ..."}
```

A missing key is not the case here — `fred_macro.py` returns early with
`FRED_API_KEY not set — skipping <series>` when the env var is empty. So the production failures are
the second shape: **the key is present but not registered with FRED** (expired, revoked, or a typo in the
secret). That is a credential rotation, not a code defect.

## Change

On a failed request, read the response body and append FRED's `error_message` (falling back to the first
200 characters of the text) to the existing log line. No behaviour change beyond the message.

## Verification — against the real API, with a deliberately bogus key

```
FRED fetch failed for DGS10: 400 Client Error: Bad Request for url: ... — Bad Request.
  The value for variable api_key is not registered.  Read https://fred.stlouisfed.org/docs/api/api_key.html
```

Before, that line ended at `Bad Request for url: …`. Now the next run names the actual cause, and a
future "Variable api_key is not set" would be instantly distinguishable from an unregistered key.

`py_compile` clean. No new data is logged: the URL (which already contained the query string) was
printed before this change too, and GitHub masks secret values in logs.
