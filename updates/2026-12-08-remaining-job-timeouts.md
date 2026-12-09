# Two jobs still ran with the default 360-minute timeout

**Date:** 2026-12-08

The review originally measured 16 jobs without `timeout-minutes`; most were later
additions that fixed them, and a re-scan of all 421 active workflows leaves **two**:

| Workflow | Job | Added |
|---|---|---|
| `audit3-health.yml` | `health` | 30 min |
| `deploy-bestiejob-page.yml` | `deploy` | 15 min |

(A third category — jobs that only `uses:` a reusable workflow — is out of scope: their
timeout belongs to the callee.)

Without a timeout, a hung step holds a runner for up to 360 minutes, which on a fleet
that already queues 39-running / 58-queued is the most expensive failure mode available:
it burns the slot and reports nothing.

## Verification

```
python -m pytest tests/test_workflow_lint_gate.py tests/test_schedule_guard_invariant.py \
                 tests/test_action_pin_baseline.py -q    # 59 passed
yaml.safe_load over all 421 workflow files               # all parse
```

## Not changed

289 steps carry `continue-on-error: true`. Most are legitimately advisory (sidecars,
optional feeds, non-blocking digests) and the repo already has
`silent_continue_on_error --verify` as the guard for the ones that are not; a blanket
removal would turn advisory steps into reds and is not a safe mechanical edit.
