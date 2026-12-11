# incubator-pipeline: FTP deploys had no timeout and no retry

**Date:** 2026-12-10

## Symptom

Scheduled run **48491941320** (2026-12-10T07:00Z) failed in `Deploy to torontoevent.net (GoDaddy)`:

```
Traceback (most recent call last):
TimeoutError: [Errno 110] Connection timed out
##[error]Process completed with exit code 1.
```

The previous scheduled run (2026-12-09T10:48Z) failed the same way. This is the third distinct FTP
timeout in ~3 hours — `deploy-battleground-ftp.yml` at 05:10Z and the audit-dashboard deploy earlier.

## Root cause

Both deploy blocks did a bare connect:

```python
ftp = ftplib.FTP(host)      # no timeout
ftp.login(user, pwd)        # no retry
```

`ftplib.FTP(host)` uses the OS default socket timeout (effectively no bound) and the block has no retry,
so a single stall on the shared host fails the whole job. `deploy-battleground-ftp.yml` already does
`ftplib.FTP(host, timeout=30)` with `MAX_RETRIES = 3` / `BACKOFF = 10` and rides out the same stalls.

## Change

Both blocks (`findtorontoevents.ca (50webs)` and `torontoevent.net (GoDaddy)`) now mirror that pattern:
3 connect attempts, 30-second socket timeout, 10-second backoff, and `SystemExit(1)` after the last
attempt so a genuine outage still fails the job loudly instead of reporting success.

## Verification

YAML parses; both `Deploy …` steps still present; **both embedded heredocs compile** (79 and 77 lines).

Behavioural proof — the real heredoc body executed against a stubbed `ftplib.FTP`:

```
attempt 1/3 ... failed: [Errno 110] Connection timed out
attempt 2/3 ... failed: [Errno 110] Connection timed out
attempt 3/3 ... Connected
  Uploaded: findcryptopairs/incubator.html
  Uploaded: findcryptopairs/incubator_report.json
  Uploaded: findcryptopairs/incubator_paper_ready.json
Deployed 3 files to torontoevent.net
RESULT: completed after 3 connect attempts
```

All-fail path:

```
attempt 3/3 ... failed
torontoevent.net FTP failed after 3 attempts
RESULT: exit 1 after 3 attempts (loud failure = correct)
```
