# `genome-daily-pipeline`: the third FTP attempt could never run

## What the run shows

`genome-daily-pipeline` has failed six consecutive times on `FTPError: 530 Login authentication failed` at
Deploy to tdotevent.ca. A three-attempt retry was added earlier today. Run `48499756358` (07:54Z) shows what actually
happened:

| step | result |
|---|---|
| Deploy to tdotevent.ca (`id: tdot_try1`, `continue-on-error: true`) | `conclusion: success` - but its **`outcome` was failure**, which is why the pause fired |
| Pause before retrying | ran |
| Deploy to tdotevent.ca (retry after a 530) | **failure** |
| Pause before the third attempt | **skipped** |
| Deploy to tdotevent.ca (third attempt) | **skipped** |

The third attempt exists and is documented ("allow a third attempt"), but it is unreachable.

## Why

Both third-attempt steps read:

```yaml
if: steps.tdot_try2.outcome == 'failure'
```

Once `tdot_try2` fails without `continue-on-error`, the job's state is failure, and a step whose `if:` names no status
function does not run after a failed predecessor - which is exactly what the run above shows. The condition is true
(`tdot_try2.outcome` *is* `failure`) and the step still did not execute. Adding the status function makes the intent
explicit and reachable:

```yaml
if: failure() && steps.tdot_try2.outcome == 'failure'
```

## Also changed

Both pauses were `sleep 60` and `sleep 90`. Two 530s one minute apart prove the lockout window is longer than a minute, so
both are now `sleep 300`. That costs five minutes on a job that runs a few times a day and only when the deploy has already
failed.

## What this does and does not fix

It does **not** clear the 530 - that is host-side (`ops-ftp-docroot-probe` gets the same rejection against
`162.210.101.60` while `mirror-site` uploaded to tdotevent.ca over lftp+TLS successfully at 06:44, and the credentials
logged in fine in yesterday's matrix probe). It makes the third attempt actually run, with a backoff long enough to clear a
short lockout.

**Verification pending:** the next scheduled run either goes green on attempt 2 or 3, or it fails with three attempts
visible in the step list - which will be the first time that has ever happened. Until then this is a shipped change.
