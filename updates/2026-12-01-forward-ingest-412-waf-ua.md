# forward-observations-ingest: the 412 was the User-Agent, not the query

## What was broken

`.github/workflows/forward-observations-ingest.yml` had been red for days with

```
ERROR: ingestion unavailable (RuntimeError: forward read endpoint HTTP 412: denied by modsecurity)
Process completed with exit code 3.
```

A previous pass concluded the 50webs modsecurity WAF was rejecting the *response
size* of a full-table cohort query, and lowered `--limit` from 4000 to 50. That
changed nothing. A follow-up pass moved the query into a `cohort_refresh` op with a
server-side cache. The cache step then failed at its **first** call —
`cohort_status` — 10 ms after the deploy ping returned HTTP 200. A cache cannot fix
a request that never reaches PHP.

## What it actually was

The WAF rejects requests whose `User-Agent` is a Python client. Measured directly
against the live endpoint with no token (so the PHP auth path cannot influence the
result):

| User-Agent | HTTP |
|---|---|
| `Python-urllib/3.11` | **412 denied by modsecurity** |
| `python-requests/2.31.0` | **412 denied by modsecurity** |
| `curl/8.5.0` | 403 `{"error":"Forbidden"}` (PHP, no token) |
| *(empty)* | 403 (PHP) |
| `Mozilla/5.0 (X11; Linux x86_64)` | 403 (PHP) |

The workflow's deploy ping is `curl`, which passes; every read is
`urllib.request` from `tools/db_http_reader.py`, which never did. That is why the
ping was green while every real call was blocked, and why request size made no
difference.

## The fix

`tools/db_http_reader.py` now sends a browser `User-Agent` on every request
(`_WAF_SAFE_UA`), with the measurement above recorded next to it.

## Verified

- `python3 -m py_compile tools/db_http_reader.py` clean.
- UA matrix against `https://findtorontoevents.ca/_fwd_read_tmp.php` reproducible
  (the table above).
- End-to-end confirmation is the next `forward-observations-ingest` dispatch on
  `main`: the ingest step must pass the `--limit 50` call it has always made.

## Correction to the record

`updates/2026-12-01-forward-ingest-412-cache.md` attributes the 412 to response
size. That attribution is wrong. The server-side cohort cache it added is retained
because it removes a genuinely slow query from the request path, but it was not the
cause of the 412 and did not fix it.
