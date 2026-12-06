# crypto intraday sim: the push budget died because a 75s cap ran 190s

**Date:** 2026-12-06
**Workflow:** `.github/workflows/crypto-intraday-sim.yml` (+ `.github/scripts/safe_commit_push.sh`)
**Evidence:** run `47690005808` (19:12:30Z, the `:07` tick delayed ~5m into the scanner's push window),
logged in CI digest issue #1531 as a non-listed scheduled failure.

## What was broken

The tick itself was fine; the `Commit sim state + forward ledger` step failed with:

```
Push attempt 1/8 (budget 360s)      -> rejected (fetch first)
Rebase failed or timed out          -> 75s after attempt 2 began
No new diff, but local HEAD is ahead -> ~190s later
Pre-push rebase failed or timed out -> rejected again
::error::Commit/push budget 360s exhausted before backoff; aborting
```

Two things compound:

1. **The per-op cap was not enforced.** The helper wraps each pull in
   `timeout "${GIT_PULL_TIMEOUT}" … | _sanitize`. A bare `timeout N` sends only
   `TERM`; git can take a long time to die, and this repo's `main` is huge
   (~2,400 commits/day, 1.35M-line generated files). The logged
   `19:18:08 → 19:21:24` gap is a **75s-capped** pull consuming **~196s** of a
   360s budget. The comment in the helper — "per-op cap … cannot overrun the job" —
   was therefore not true.
2. **360s only buys two attempts.** With `main` moving under a scanner tick that
   pushes in the same minute window, two attempts is not enough. The job's own
   `timeout-minutes: 15` also left no room to raise the step budget.

Net effect: the forward ledger for the three pre-registered paper slots stops
advancing whenever the tick lands inside another writer's window, and it fails
**red** rather than retrying.

## What changed

`.github/scripts/safe_commit_push.sh` — every bounded git op now uses
`timeout -k 10 …`, so `TERM` escalates to `KILL` after a 10s grace period
(4 pull sites, `ls-remote`, `fetch`, `push`). The cap now actually bounds the op,
which is what the whole budget model assumes.

`.github/workflows/crypto-intraday-sim.yml`:

| knob | before | after | why |
|---|---|---|---|
| `MAX_TOTAL_SECONDS` | 360 | 600 | ~4 bounded attempts instead of 2 |
| `GIT_PULL_TIMEOUT` | 75 (default) | 150 | this tree's pulls legitimately exceed 75s |
| `timeout-minutes` | 15 | 25 | job must outlive the step budget, else a retrying push is killed red |

The push payload is three small JSON/JSONL files, so the larger budget costs
nothing in the happy path (a clean push finishes in seconds).

## Verification

- `bash -n .github/scripts/safe_commit_push.sh` → OK; `python3 -m pytest tests/test_safe_commit_push.py -q` → passed.
- Workflow parses: `timeout-minutes: 25`; step env `MAX_TOTAL_SECONDS: '600'`, `GIT_PULL_TIMEOUT: '150'`.
- Every `timeout` invocation in the helper re-read: 10/10 carry `-k 10` (`grep -c 'timeout -k 10'` → all sites, none left bare).

Not verifiable locally: the next contention window. Success criterion is the next
`:07`/`:37` tick finishing green even when it collides with a scanner push; if the
step still fails, the helper now prints each op's real elapsed time bounded by the
cap, which is the data needed to size the next step.
