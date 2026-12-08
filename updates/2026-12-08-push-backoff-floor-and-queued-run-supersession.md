# Push backoff: the 11 s floor, and why run #4018 never tested anything

**Date:** 2026-12-08
**Card:** `t_582c62ec` (follow-up to `t_fa601517`)
**Files:** `.github/scripts/push_with_cadence_backoff.sh`, `tests/test_push_with_cadence_backoff.py`,
`.github/workflows/audit-dashboard.yml`, `.github/workflows/verification-tests.yml`
**Evidence:** `docs/review_2026-12-08/push_backoff_4018_superseded_queued_run.json`

## What was wrong

### 1. The first retry woke up *before* the cadence it was meant to clear

`_jittered_delay()` computed `span = base*30/100` and then drew
`delta` from `[-span, +span]`. For the first retry (`base=15`) that is
`delta ∈ [-4, +4]`, i.e. waits of **11-19 s**. Four of those nine possible
waits (11, 12, 13, 14) are shorter than the 15-20 s interval in which main
takes a bot commit - the exact race the helper was written to lose less often.
Measured on the pre-fix helper, 40 real `--print-schedule` draws produced
`{11: 3, 12: 4, 13: 2, 14: 1}` = **25 % of first waits under 15 s** (the
theoretical share is 4/9 = 44 % of the value band).

### 2. The run everyone was waiting for (#4018) was cancelled before it started

`#4018` (`47999446495`) never executed a step. Measured, not inferred:

| field | value |
|---|---|
| head_sha | `4801971275a0…` (script present, 8 109 B, `15 45 120`) |
| created / started | 2026-12-08T06:06:11Z (event `workflow_dispatch`) |
| cancelled | 2026-12-08T06:25:04Z |
| `jobs` | **`total_count: 0`** - no job, no step, no push line |
| superseded by | `#4019` `48002052899`, created 06:25:03Z (event `schedule`) |

`#4018` sat **pending** behind `#4017` (in progress since 05:50:58Z) in the
`dashboard-publish` concurrency group. GitHub's documented behaviour is that a
newer *pending* run in the same group cancels the previously pending one;
`cancel-in-progress: false` only protects the run that is already executing.
The scheduled 06:25 tick therefore deleted the dispatched run that the card had
named as the decisive test - one second before it would have had the slot.

So the honest answer to "what did #4018 do?" is **0 attempts, 0 printed
delays, no push** - and the reason is the concurrency group, not the backoff.

## What changed

1. **Schedule `20 60 150`** (was `15 45 120`).
2. **One-sided jitter**: `delay = base + [0, +30 %]`, so the base *is* the
   floor instead of a midpoint. Floors are now 20 / 60 / 150 s (was 11 / 32 / 84).
   Decoration still varies (20-26, 60-78, 150-195 s observed), so concurrent
   runners do not wake at the same instant.
3. **The floor is asserted, not documented**: `tests/test_push_with_cadence_backoff.py`
   now has `CADENCE_FLOOR_S = 20`, `assert_waits_clear_cadence()` and
   `test_default_schedule_floors_clear_the_commit_cadence`, plus
   `test_the_15_45_120_schedule_is_rejected_by_the_cadence_guard` which keeps the
   old schedule executable as a live counter-example.
4. **The test is in the gate**: `tests/test_push_with_cadence_backoff.py` joined
   `GUARD_FILES` in `.github/workflows/verification-tests.yml`, with the script,
   the dashboard workflow and the test itself added to both trigger path lists.
   A guard that CI does not run guards nothing.
5. The audit-dashboard step comment and the helper header now state the real
   schedule and why the jitter is one-sided.

## RED -> GREEN

RED (new guard, unfixed defaults):

```
E  AssertionError: retry wait 11s (base 15s) is below the 20s commit-cadence floor:
E                  that retry re-enters the race it just lost
E  assert 11 >= 20
FAILED tests/test_push_with_cadence_backoff.py::test_default_schedule_floors_clear_the_commit_cadence
```

GREEN (after the fix): `6 passed in 31.73s` - the four forced-race tests
(retry-wins, exhaustion-reports-competing-sha, permanent-rejection fail-fast,
post-merge hook) still pass unchanged, so the floor change did not disturb the
merge/retry structure.

## The concurrency-group decision (justified by measurement, not the premise)

**Decision: do not add a ref-keyed concurrency group.** Reasons, in order of
strength:

1. **#4018 produced no result, so the card's own decision rule cannot fire.**
   "Wins on attempt 1-2" and "exhausts 4 attempts" both require a run; neither
   happened. Shipping a lock on the strength of a cancelled run would be
   exactly the premise-driven change the card warns against.
2. **Main's arrivals are near-continuous, and the observed bursts are shorter
   than the new schedule.** Over the 8 h to 06:31Z: 858 non-merge commits,
   median gap **17 s**, p25 9 s, p75 35 s, **59 % of gaps ≤ 20 s**, 30.6 % ≤ 10 s,
   but only **2.5 % ≤ 3 s** (a push round-trip). Ten bursts held ≥ 5 commits and
   7.9 % of all commits landed in one; the longest burst ran **97 s**. The
   escalator `20/60/150` brackets that: attempt 2 waits longer than the longest
   observed burst, attempt 3 twice as long.
3. **A workflow-level group cannot serialise a push.** GitHub has no
   step-level concurrency, so `concurrency: group: push-main` would serialise
   whole 60-125 min pipelines, not the ~26 s commit-and-push step (#4016's
   "Commit updated data": 04:11:29 -> 04:11:55). That buys a lock at the cost
   of queueing every writer for an hour - capability without materiality.
4. **The one group this repo already has just demonstrated the side effect.**
   `dashboard-publish` silently cancelled the run that was supposed to be the
   test. More groups multiply that failure mode: evidence disappears, the badge
   stays green.

What would change the decision: a run that exhausts **all four** attempts with
the script actually in its tree, i.e. two consecutive retries losing to
different competing tips while the printed delays are ≥ 20 s. The next
candidate is **`#4019` (`48002052899`, head `df9cacecd9`)** - it is the first
run whose tree contains the helper (verified via contents-at-ref), and it is
still pending behind #4017. Its `retry[i] base=… delay=…` lines are the number
to read; if it exhausts, the push-site fix is a *push lock inside the helper*
(re-fetch immediately before `git push`, so the exposure window is seconds, not
gate-minutes), not a workflow concurrency group.
