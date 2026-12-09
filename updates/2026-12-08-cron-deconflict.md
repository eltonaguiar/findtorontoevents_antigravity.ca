# Cron de-conflict: 31 shared expressions → 0

**Date:** 2026-12-08
**Scope:** scheduled workflows (owner's first priority)

## What was wrong

341 scheduled workflows held **395 cron entries** across 354 distinct expressions, and
**31 expressions were shared by 2–4 workflows (70 workflows involved)**:

```
4x  20 * * * *     ghcopilot-paper-monitor, meta-strategy,
                   send-accountability-reminders, smart-picks-tracker
4x  24 * * * *     live_tracker, picks-now-live-pnl, signal-integrator, volatile-alt-scanner
3x  23 */6 * * *   audit3-ledger, clean-ledger-v2-rebuild, ml-health-monitor
3x  40,10 * * * *  alpha-gainer-capture, claude-gainer-short-term, cross-aggregator
... 27 more
```

Same-minute bursts all become runnable at once and compete for the same runner pool —
that is what produces the 39-running / 58-queued backlog measured at 21:12Z. It also
makes a red run ambiguous: was it this workflow or one of the three it collided with?

## What changed

**Minute only.** Hour, day-of-month, month and day-of-week are untouched, so cadence and
coverage do not move; two workflows simply stop starting in the same second.

Rules, taken from this repo's own workflow-lint history rather than invented:

* never minute `0` — `workflow-lint` fails hard on it (`master-automation-scheduler.yml`
  documents why: it is the busiest scheduler slot);
* never share a minute with another workflow on the same hour-field;
* new minutes are chosen as the first free value for that hour-field.

39 expressions moved by one minute each (full before/after list in the commit body).

The three-way `40,10 * * * *` collision was split by hand — it is a ranged minute field,
so an automatic rewrite would have to guess:
`claude-gainer-short-term` → `41,11`, `cross-aggregator` → `31,1`, `alpha-gainer-capture`
keeps `40,10` as the declared intent ("speed matters for catching pumps").

Result: **394 distinct expressions, 0 exact collisions.**

### The coupling the gates caught

The first version broke `tests/test_schedule_guard_invariant.py`:
`master-automation-scheduler.yml` guards on `github.event.schedule == '11 */4 * * *'`, so
moving the cron without moving the guard stops the four-hourly branch from ever running.
The guard moved with it, and a scan now confirms **0 stale guards** anywhere in the fleet
(no workflow guards on a cron it does not schedule).

## Verification

```
python -m pytest tests/test_schedule_guard_invariant.py tests/test_workflow_lint_gate.py \
                 tests/test_concurrency_queue_policy.py -q      # 52 passed
yaml.safe_load over all 421 workflow files                       # ok
exact-expression collisions                                      # 0 (was 31)
stale schedule guards                                            # 0
```

## Known limit

The hourly minute space is saturated: every minute 1–59 already hosts at least one hourly
job, so a perfectly collision-free assignment is impossible without changing *how often*
workflows run. This PR removes the collisions it can (exact-expression equality); further
gains need retirements, not reshuffling.
