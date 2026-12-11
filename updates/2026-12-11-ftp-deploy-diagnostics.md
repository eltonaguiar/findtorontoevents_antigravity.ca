# 2026-12-11 - FTP deploy steps: stage-specific diagnostics + safe failure

## What was broken

`torontoevent-deploy-riseoftheclaw.yml` wraps each FTP deploy in a single
`except Exception` that retries everything four times, so every failure class
looks identical in the log ("attempt N failed"). Two classes must never be
retried - a rejected login (530) and a certificate failure - and both used to
burn the full retry budget before failing.

Worse, both steps treated *missing credentials* as success:

* torontoevent.net: `::warning::...skipping...` + `sys.exit(0)`
* findtorontoevents.ca: `print("...skipping")` + `exit(0)` (silent, no annotation)

A GitHub secret that does not exist resolves to the empty string, so a renamed
or deleted secret produced a green job that deployed nothing while the site kept
serving the previous build.

## What changed

* New `tools/ftp_deploy_guard.py` (stdlib only): `require_env()` raises
  `MissingCredentialError` naming variables (never values); `classify()` maps an
  exception + phase to a stable category (`dns_error`, `connect_timeout`,
  `banner_timeout`, `tls_error`, `auth_error`, `permission_error`,
  `data_channel_error`, `transient_server_error`, ...); `is_retryable()` marks
  auth/TLS/permission/storage as non-retryable.
* Both workflow steps now:
  * fail with `::error` + exit 1 when credentials are absent;
  * print `category=... phase=... retryable=... hint=...` on every attempt;
  * exit immediately on a non-retryable category instead of retrying four times;
  * track `phase` as connect -> login -> transfer, so a timeout is attributed to
    the right stage (a TCP timeout and a passive data-channel timeout are not the
    same bug).
* `tests/test_ftp_deploy_guard.py` - 16 stdlib tests, no network.

## How it was verified

* `python3 -m unittest tests.test_ftp_deploy_guard -v` -> 16 passed.
* YAML parses (`yaml.safe_load`, 11 steps); both embedded heredoc scripts were
  extracted and `py_compile`d.
* Extracted step script run with credentials unset -> exit code 1 with the
  `::error` annotation (previously 0).
* Extracted step script run against an unresolvable host -> each attempt logs
  `category=dns_error phase=connect retryable=yes`.

## Not changed

* Retry count and socket timeouts (45 s x 4 for torontoevent.net).
* Any secret value, any hosting setting.
