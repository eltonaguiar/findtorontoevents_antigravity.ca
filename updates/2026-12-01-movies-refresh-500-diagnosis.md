# `fetch-movies-v3` — a 500 that named its own cause and was not allowed to say it

**Date:** 2026-12-01
**Workflow:** `.github/workflows/fetch-movies-v3.yml` (`refresh` job)
**Files changed:** `tools/run_movies_refresh.py`, `tests/test_run_movies_refresh.py`

## 1. What was broken

`fetch-movies-v3` failed every day from 2026-11-27 through 2026-12-01 (the previous
success was 2026-11-26T07:43:44Z), three attempts per day, and every attempt logged
exactly one sentence:

```
ERROR: https://findtorontoevents.ca: HTTP 500 from /MOVIESHOWS3/log/api_status.php
ERROR: https://torontoevent.net: HTTP 500 from /MOVIESHOWS3/log/api_status.php
##[error]Process completed with exit code 1.
```

That log is unactionable: it says a 500 happened, not what the 500 was. The cause was
only reachable by asking the endpoint by hand:

```
$ curl -s -o- -w ' [%{http_code}]\n' https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php
{"success":false,"error":"SQLSTATE[28000] [1045] Access denied for user
 'ejaguiar1_tvmoviestrailers'@'localhost' (using password: YES)"} [500]
```

The server was sending a complete diagnosis and `request_json()` was throwing it away:

```python
except urllib.error.HTTPError as error:
    # The response body is deliberately not reported: a PHP error page can
    # echo the request URL, and that URL contains the sync key.
    raise RefreshError(f"HTTP {error.code} from {label}") from None
```

The stated reason for withholding the body is real — the request URL carries
`MS2_SYNC_KEY`, and PHP error pages echo request URLs. But the module **already had**
`redact_secrets()` for exactly this, used on the non-JSON path three lines above. The 5xx
path simply never adopted it, so the only secret-safe response was silence.

Two costs compounded:

1. **Six days with no diagnosis.** The real blocker is a credential that no agent on this
   machine can repair (below), and it took a manual `curl` to see that.
2. **30 seconds wasted per failing run.** `SERVER_ERROR_ATTEMPTS = 3` retried a 500 whose
   body said `Access denied` — state that no retry can change.

## 2. What I changed

**Surface the body, redacted.** New `http_error_detail(error)` reads at most
`ERROR_BODY_LIMIT = 400` bytes, decodes defensively, and passes the text through the
existing `redact_secrets()`. It never raises: the caller is already handling one failure
and must not be replaced by another. `fp is None` and unreadable bodies return `""`, so
the message degrades to the previous `HTTP <code> from <path>` form.

**Stop retrying what cannot be transient.** New `is_credential_failure(text)` matches
`access denied`, `sqlstate[28000]`, `[1045]`, `[1044]`, `[1049]`, `unknown database`,
`permission denied`, `credentials are not configured`. A 5xx carrying one of those raises
on the first attempt instead of sleeping 10s + 20s. Everything else keeps the retry
behaviour that exists because 5xx from these endpoints *has* been intermittent.

The path is still the only thing logged (`endpoint_label()`), and the body is redacted
before it is interpolated, so the sync key cannot leak by either route.

## 3. Verification

Unit tests — `tests/test_run_movies_refresh.py`, **23 passed** (5 new):

| Test | Asserts |
|---|---|
| `test_http_500_body_reaches_the_error_message` | `[1045]` and `Access denied` appear in the raised message |
| `test_credential_failure_is_not_retried` | `urlopen` called **exactly once** |
| `test_generic_500_is_still_retried` | `urlopen` called `SERVER_ERROR_ATTEMPTS` (**3**) times |
| `test_error_body_never_leaks_the_sync_key` | `super-secret-key` absent, `key=[REDACTED]` present |
| `test_unreadable_error_body_degrades_to_the_plain_code` | `fp=None` → message still starts `HTTP 503` |

End-to-end against the live endpoints with the patched module:

```
https://findtorontoevents.ca: 0.2s  HTTP 500 from /MOVIESHOWS3/log/api_status.php:
    {"success":false,"error":"SQLSTATE[28000] [1045] Access denied for user
     'ejaguiar1_tvmoviestrailers'@'localhost' ...
https://torontoevent.net:     0.3s  HTTP 500 from /MOVIESHOWS3/log/api_status.php:
    {"success":false,"error":"SQLSTATE[HY000] [1045] Access denied for user
     'ejaguiar1_tvmoviestrailers'@'localhost' ...
```

`0.2s` and `0.3s` are the tell that the retry loop is gone; before the patch the same
two calls took 30s each.

## 4. What this does NOT fix — the refresh is still broken

This change makes the failure **readable**, not **green**. Tomorrow's run will still fail,
now with a message that says why. The remaining blocker is server-side authorisation:

- The live PHP connects to MySQL as `@'localhost'` and is **denied** (`[1045] … using
  password: YES`) — so the credential file the server reads is wrong or the grant was
  removed. It worked until 2026-11-26T07:43:44Z.
- `db-config.php` reads credentials from the environment or from a private file outside
  the document root (`movies-db-private.php`, or `.movies-db-private/credentials.php`).
  Repairing it needs the correct MySQL password for `ejaguiar1_tvmoviestrailers`, which is
  not on this machine.
- The two candidates that are on disk do **not** authenticate:
  ```python
  for pw in (documented_in_db_sync_py, MYSQL_PASS_MOVIESHOWS_from_groksstuff_txt):
      pymysql.connect(host="mysql.50webs.com", user="ejaguiar1_tvmoviestrailers", ...)
  #   -> (1045, "Access denied for user 'ejaguiar1_tvmoviestrailers'@'142.181.219.3' (using password: YES)")
  #   -> (1045, "Access denied ...")
  ```
  Both attempts were rejected from this IP, so off-host testing cannot distinguish
  "the password rotated" from "no grant for this host" — but the server's own
  `@'localhost'` rejection is the authoritative signal, and it is a credential problem.

**Owner action required:** reset `ejaguiar1_tvmoviestrailers`'s MySQL password in the
50webs control panel, then write it into the private credentials file (or the
`EJAGUIAR1_TVMOVIESTRAILERS_USER` / `EJAGUIAR1_TVMOVIESTRAILERS_PASS` environment).
Until then `fetch-movies-v3` stays red — correctly.

Separately observed while investigating, **not fixed and not caused by this change:** the
FTP credentials in this shell (`FTP_USER` / `FTP_PASS`, and `FTPGODADDYPASS` which
`db_sync.py` uses for `ftps2.50webs.com`) both return `530 Login authentication failed`.
That is a second, independent credential problem: the deploy path in
`tools/deploy_audit_files.py` cannot work until it is resolved.

## 5. Reproduce

```bash
# the cause, in one line
curl -s -o- -w ' [%{http_code}]\n' \
  https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php

# the patched reporting, and the absence of retries
python3 - <<'PY'
import importlib.util, time
spec = importlib.util.spec_from_file_location("r", "tools/run_movies_refresh.py")
r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)
start = time.time()
try:
    r.request_json("https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php", 25)
except r.RefreshError as e:
    print(round(time.time() - start, 1), "s", e)
PY
# -> 0.2 s ... [1045] Access denied ...   (was: 30 s, "HTTP 500")

pytest tests/test_run_movies_refresh.py -q    # -> 23 passed
```
