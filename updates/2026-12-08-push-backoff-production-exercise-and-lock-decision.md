# Push backoff: the first production exercise, and the lock decision it settles

**Date:** 2026-12-08
**Card:** `t_582c62ec` (follow-up to `t_fa601517`)
**Supersedes:** the "next measurement" item in
`updates/2026-12-08-push-backoff-floor-and-queued-run-supersession.md`
**Evidence:** `docs/review_2026-12-08/push_backoff_production_exercise_and_lock_decision.json`
**Scope:** measurement only. No workflow and no script change in this commit.

## 1. `#4018` never tested anything — recorded, final

`#4018` (`47999446495`) is the run the card named as the decisive test. It never ran:

| field | value |
|---|---|
| head_sha | `4801971275` — helper present, 8,109 B, `15 45 120`, symmetric +/-30 % jitter |
| event | `workflow_dispatch` |
| created | 2026-12-08T06:06:11Z |
| cancelled | 2026-12-08T06:25:04Z |
| `jobs` | **`total_count: 0`** |
| push attempts | **0** |
| printed `retry[i] base=… delay=…` lines | **none** |
| superseded by | `#4019` (`48002052899`), created 06:25:03Z, event `schedule` |

Mechanism (already documented in `audit-dashboard.yml`): the run sat in the single
*pending* slot of the `dashboard-publish` concurrency group. `cancel-in-progress: false`
protects the executing run only; the pending slot is governed by `queue`, whose default
`single` lets a newer trigger replace it. `queue: max` has since been added, so the
hazard that consumed `#4018` is closed.

**So the card's acceptance item 1 is satisfiable only as a negative result:** 0 attempts,
0 delays, no push. A cancelled run cannot be evidence for or against a retry policy.

## 2. The script has now been exercised in production — three runs, all won on attempt 2

Read from the run-zip logs (`GET /actions/runs/{id}/logs`), not from git:

| run | head | helper version | attempt 1 | failure class | printed wait | attempt 2 | outcome |
|---|---|---|---|---|---|---|---|
| `#4017` `47997445726` | `e459a7bc77` | **pre-helper** inline loop | 06:48:21Z | **real ref-lock rejection** (`cannot lock ref 'refs/heads/main': is at cbda3f55… but expected ad6b93cb…`) | `retrying in 11s` | 06:48:37Z | `Pushed successfully on attempt 2` |
| `#4019` `48002052899` | `df9cacecd9` | helper, `15 45 120`, symmetric jitter | 08:12:55Z | **partial-clone promisor fetch during merge** (`upload-pack: not our ref 0cb296c9…` / `could not fetch b95ca51f… from promisor remote`) — never reached `git push` | `retrying in 15s (base 15s, jitter +/-30%)` | 08:14:18Z | `Pushed successfully on attempt 2` |
| `#4020` `48027986612` | `49553539e6` | helper, `20 60 150`, one-sided jitter | 10:05:37Z | **partial-clone promisor fetch during merge** (`upload-pack: not our ref b8cd0976…`) — never reached `git push` | `retrying in 22s (base 20s, jitter +0..+30%)` | 10:06:47Z | `Pushed successfully on attempt 2` |

Runs that produced no evidence and are excluded: `#4021`–`#4024` (cancelled; log archives
are 22–152 B, i.e. empty), `#4025`/`#4026` still in flight/queued at the time of writing.

### What the numbers say

- **2 of 4 attempts used, in every run that executed. No run has ever reached attempt 3,
  and none has exhausted.** The card's "wins on attempt 1-2" branch is the one that fired.
- **The one genuine ref-lock collision was cleared by an 11 s wait** (`#4017`). The wait
  that cleared it was *shorter* than the 20 s floor. One sample cannot invert a policy
  derived from the cadence distribution (median gap 17 s, p75 35 s), but it does mean the
  20 s floor is **not** empirically required by any observed failure — it is a prior,
  asserted by test, not a measured necessity.
- **The dominant first-attempt failure in helper runs is not a competitor at all.** Both
  helper runs failed in `git merge` on a partial-clone promisor fetch
  (`filter: blob:none` clone + a ref that moved mid-fetch). That class is fixed by
  re-fetching, not by waiting longer: 15 s and 22 s both worked, and `#4017` shows an
  11 s wait clearing a real lock rejection. The class is now printed on every failed merge
  by the current helper, so the next runs will label it instead of calling it a collision.
- Failure→retry→success wall time: 84 s (`#4019`), 70 s (`#4020`), 16 s (`#4017`). The
  push step is still seconds; the waits are the cost.

## 3. Decision: no ref-keyed concurrency group — and now it is measured, not premise

**Decision: do not add a concurrency group keyed on the ref.** The card's own rule was
"if it wins on attempt 1-2, the burst hypothesis holds; stop here". Three of three
executions won on attempt 2.

Reasons, strongest first:

1. **Zero exhaustions in the only three runs that could exhaust.** `#4017` lost a real
   ref-lock race and recovered on the next attempt; `#4019`/`#4020` recovered on the next
   attempt. A lock would have serialised writers to prevent a race that the retry already
   absorbed in ~15-20 s.
2. **The observed failure class a workflow lock cannot fix.** 2 of the 3 first-attempt
   failures were promisor *fetch* failures before `git push`; there is no second pusher to
   serialise, only a moving ref to re-read. Serialising whole pipelines does not remove
   that race — the ref still moves between fetch and merge.
3. **Cost is not seconds, it is a pipeline.** GitHub has no step-level concurrency, so
   `group: push-main` on the writing workflows would queue 60-125 min runs (#4016 measured
   74-84 min end-to-end; its commit+push step was 26 s). Capability without materiality.
4. **The group that already exists removed the last decisive run.** `#4018` is the
   precedent: more groups mean more silently cancelled evidence.

**Reopen condition (unchanged, now measurable without log archaeology):** a run printing
`push failed after 4 attempts` — i.e. four consecutive losses against *different*
competing tips with printed delays ≥ 20 s. Then the fix is at the push site (re-fetch
immediately before `git push` so the exposure window is seconds), not a workflow group.

**Named follow-up, deliberately not carded yet:** the promisor merge failure is now the
most frequent first-attempt failure (2/2 helper runs). It costs one 15-22 s wait and
self-heals, but a merge retry that uses `git fetch --refetch` (or drops the partial-clone
filter for this clone) would remove it at the source. Not worth work while it recovers
100 % of the time on attempt 2.

## Verification performed for this note

- RED/GREEN run locally against the exact `main` blobs, on this host, git 2.56.1 +
  Python 3.14, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`:
  - `main` (`20 60 150`): `11 passed in 79.00s`.
  - defaults reverted to `15 45 120` in a copy: `1 failed, 10 passed` —
    `AssertionError: retry wait 18s (base 15s) is below the 20s commit-cadence floor`.
- The guard runs in CI: `verification-tests.yml` run `48062546887` (`#381`, push,
  head `fc16d2d76a`, success) lists `tests/test_push_with_cadence_backoff.py` in
  `GUARD_FILES` and reports `146 passed in 21.99s`.
- Attempt counts and delays above are quoted from the run-zip logs of the three runs
  named, at the timestamps shown.
