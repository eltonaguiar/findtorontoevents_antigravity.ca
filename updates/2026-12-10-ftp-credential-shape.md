# TDOTEVENT logs in with lftp but 530s with the deploy action

**Date:** 2026-12-10

## The contradiction

In the same minute:

- `ops-ftp-matrix` (run 48517466133, `[self-hosted, gx10]`) reports
  `TDOTEVENT (SERVER/USER/PASS)  OK  login works  host=*** ip=162.210.101.60` using `lftp` with
  `set ftp:ssl-force true` on port 21.
- `genome-daily-pipeline` (run 48505504322) fails `Deploy to tdotevent.ca` twice with
  `FTPError: 530 Login authentication failed` using `SamKirkland/FTP-Deploy-Action` with
  `protocol: ftps`, then again on the retry, and is now on its third attempt.

Port 990 on that IP is **refused** (`ConnectionRefusedError`), and port 21 answers
`220 ... Pure-FTPd [privsep] [TLS]`.

## What this rules out

- **Not a bad credential:** the same secret pair authenticates via lftp.
- **Not transient:** attempts 1 and 2 both failed, and the 60 s / 90 s pauses from #1933 did not change it.
- **Not "implicit FTPS unavailable" alone:** the workflow's own `Deploy to findtorontoevents.ca` step
  uses the same action and the same `protocol: ftps` and succeeds against the same host.

## New diagnostic

A second step in `ops-ftp-matrix.yml`, `Credential shape (no secret values printed)`, reports per pair:
`user_len`, `has_at`, `user_ws`, `pass_len`, `pass_ws`, `pass_newline`, `user_case`.

Nothing secret is printed - only whether the *shape* could explain a mangled login (an `@` in the
username, stray whitespace, a trailing newline, mixed case).

## Why shape

The remaining variable is how the secret value is passed to the action versus to lftp. A trailing
newline or an email-style `user@domain` username is handled by lftp but can be mangled by an action that
builds the login string itself - and both would produce exactly this 530-with-valid-credentials pattern.

`yaml.safe_load` parses; the probe job lists both steps in order.
