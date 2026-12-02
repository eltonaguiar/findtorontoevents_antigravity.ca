# GitHub Actions push-race misclassified as auth failure (2026-12-02)

## What broke

`OBI Hourly Snapshot` run 46955545732 failed at 2026-12-02T19:46Z. The actual git error was a normal concurrent-push race:

```
! [remote rejected] main -> main (cannot lock ref 'refs/heads/main': is at 58c8e7c0... but expected ba7ce14f...)
```

`.github/scripts/safe_commit_push.sh` matched its auth-failure regex (`403|401|Authentication|Permission denied`) against that output and exited immediately with `Authentication/permission failure - aborting (no retry)`. The regex was unanchored and the script never got to its retry path. A transient race became a red scheduled run.

## What changed

In `.github/scripts/safe_commit_push.sh`, before the auth check:

- Added a retryable branch for `cannot lock ref`, `but is at`, `failed to lock`, `stale info`. It sets `prior_push_rejected=true`, backs off, and continues the existing 5-attempt loop.
- Anchored the auth codes: `(^|[^0-9])(401|403)([^0-9]|$)` so a `403` substring inside a SHA or filename cannot abort a retryable push.
- Kept real auth failures fatal: `Authentication failed`, `Permission denied (publickey)`, `remote: Permission to`.

## Verification

- `bash -n .github/scripts/safe_commit_push.sh` -> syntax ok.
- Simulated the exact OBI error string: race branch matches, auth branch does not.
- Simulated `remote: Permission to x/y.git denied`: auth branch still matches.
- Existing GH013 / protected-branch retry block is unchanged and still runs after auth.

## Remaining

The OBI job's commit `5183ca8a` was created locally in the runner and then rejected; the data file was regenerated on the next scheduled run. No data was corrupted and no force-push was attempted.

## Files

- `.github/scripts/safe_commit_push.sh`
- `updates/2026-12-02-gha-push-race-classification-fix.md`
## Second failure: pull timeout loop (Copy Trader Intelligence, run 46945853402)

`safe_commit_push.sh` spent ~10 minutes on five retries. On every attempt both `git pull --rebase --autostash` and the merge fallback hit the 60s `GIT_NET_TIMEOUT`, so the remote tip was never integrated. The script then tried to push a stale HEAD and got `! [rejected] main -> main (fetch first)` five times.

Hardening added:

- `GIT_TERMINAL_PROMPT=0` and `GIT_ASKPASS=/bin/true`: a missing/expired token fails fast instead of blocking a runner with no TTY.
- `GIT_HTTP_LOW_SPEED_LIMIT=1000` / `GIT_HTTP_LOW_SPEED_TIME=30`: abort a stalled transfer instead of waiting out the whole timeout.
- Separate `GIT_PULL_TIMEOUT` (default 120s): a rebase over a moving main with a large generated-data tree can legitimately exceed 60s. Push stays at 60s.

`bash -n` passes. This does not prove the Copy Trader runner's network is healthy; it makes the failure fast and retryable instead of a 10-minute loop that ends with a stale push.
