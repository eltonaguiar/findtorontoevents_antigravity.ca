# genome-daily-pipeline: the 530 retry fired instantly, so it failed the same way

**Date:** 2026-12-10

## Symptom

Three consecutive scheduled runs red — 48443769834 (00:53Z), 48463482652 (03:19Z), 48487406903 (06:26Z).
In each, the three data jobs succeeded and only `deploy-to-ftp` failed:

```
Deploy to tdotevent.ca (retry after a 530)   ->   FTPError: 530 Login authentication failed
```

## What the evidence says

- The step is **genuinely intermittent**, not broken: run 48406731372 shows both `Deploy to findtorontoevents.ca`
  and `Deploy to tdotevent.ca` succeeding.
- The credentials themselves are fine: `ops-ftp-matrix` (a credential probe, not a deploy — its green tick only
  means the probe ran) reports `TDOTEVENT (SERVER/USER/PASS)  OK  login works` against 162.210.101.60, using
  plain FTP with explicit TLS on port 21.
- The previous mitigation added a single retry with **no delay and identical inputs**, so it reconnected seconds
  after the failure and hit the same host state. Both attempts failed in all three runs.

## Change

Keep the retry shape, but give the host time and add one more attempt:

| step | behaviour |
|---|---|
| `Deploy to tdotevent.ca` (`tdot_try1`) | `continue-on-error: true` — the original attempt |
| `Pause before retrying the tdotevent.ca deploy` | `sleep 60` |
| `Deploy to tdotevent.ca (retry after a 530)` (`tdot_try2`) | hard fail |
| `Pause before the third tdotevent.ca attempt` | `sleep 90`, only if try2 failed |
| `Deploy to tdotevent.ca (third attempt)` | hard fail, only if try2 failed |

Only the first attempt tolerates failure, so a genuine outage still fails the job — no false success.

## Verification

`yaml.safe_load` parses the file; the `deploy-to-ftp` job lists exactly the seven expected steps in order, with
`tdot_try1` / `tdot_try2` ids wired to the two pauses and the third attempt. `continue-on-error` appears once,
on `tdot_try1` (the pre-existing comment at line ~319 documents that intent).

## Not claimed

This is a mitigation, not a root fix. If the 530 is per-IP login throttling triggered by the immediately preceding
`Deploy to findtorontoevents.ca` on the same host, 60/90-second pauses may not be enough; the structural fix would be
a single deploy to the one destination both steps write to (`/findtorontoevents.ca/genome/`), which is worth doing
only after confirming the second deploy is genuinely redundant.
