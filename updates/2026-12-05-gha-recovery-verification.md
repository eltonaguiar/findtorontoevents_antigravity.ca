# GHA recovery verification — 2026-12-05 (movies proof + red sweep)

Verification-only pass: no production code changed. It records what was proven
after the fixes merged earlier today (#1464, #1468, #1469, #1471, #1472, #1473,
#1475, #1477, #1481), which reds were real, and which were platform/transient.

## 1. Movies cron — fix proven, moved-window hypothesis still pending

`fetch-movies-v3.yml` was moved from `3 7 * * *` to `3 9 * * *` in #1473 on the
theory that `07:0x UTC` is inside the shared host's nightly MySQL window
(`SQLSTATE[28000] [1045]` on `ejaguiar1_tvmoviestrailers`).

- The merge landed **2026-12-05T14:38Z**; the last scheduled run
  (**47492924503**, 07:13Z) predates it. So no scheduled run has yet exercised
  the new window.
- A dispatch at 16:15Z — **47540899795 → completed/success** — proves the
  workflow itself is healthy outside `07:0x`; it does not prove the window
  hypothesis.
- The 1045 hypothesis is proven or refuted only by the next scheduled run,
  **09:03Z on 2026-12-06**. If a 1045 still appears outside `07:0x`, stop
  rotating credentials and inspect the site's deployed MySQL config instead.

## 2. Red sweep — latest completed run per workflow

Method: `gh run list --limit 400` grouped by `workflowName`, latest completed run
per workflow, then failures/timed_out/startup_failure/cancelled extracted.

Result at 16:20Z: **one** workflow whose latest completed run was not green —
`ML Battleground System F (Claws of Doom)` **47536985999 cancelled** (a
superseded run, no failure). No workflow was red on its latest completed run.

Everything from the earlier triage report is confirmed green: panel-filename-guard
(47539984917 success, 16:05Z), CI Tests (47539984927 success), Forward Benchmark
Ledger (47535153630 success).

**Enhanced ML Crypto is proven on the schedule, not just on dispatch.** After five
consecutive failures (06:43, 08:40, 10:40, 12:39, 13:49Z) the OKX pagination fix
turned it green twice in a row — 47531724282 and 47531811110 at 14:39/14:40Z — and
then **47541864103 at 16:24Z, the first cron-scheduled run on the fixed code,
completed/success**. The run that was failing for lack of candles now trains.

## 3. The 387-failure day decomposes into three causes, none of them ours

387 failing runs were created on 2026-12-05. They are not 387 bugs:

| Cause | Volume | Evidence |
|---|---|---|
| Platform checkout/token outage | 228 runs, 78 distinct workflows, 07:00–09:30Z (191 scheduled) | job log: `##[error]fatal: could not read Username for 'https://github.com': terminal prompts disabled` at the checkout step; recovered on its own — the same workflows (e.g. Deploy Rise of the Claw) are green at 16:13Z |
| `strategy-exploration.yml` unparseable at that commit | ~150 push/schedule runs | at head `2e7169fe`, actionlint reports `31:13: expecting a single ${{...}} expression or mapping value for "env" section`; such runs have **zero jobs** and GitHub names them by file path. `origin/main` lints clean (actionlint exit 0) and carries `cron: '12 */6 * * *'` |
| Commit/push contention | ~15 runs | see §4 |

The `strategy-exploration` failures are therefore stale artefacts of a commit
whose copy of the file was broken, not a live defect: the file on main is valid
and the minute-0 cron is gone.

## 4. Known, recurring: commit/push contention on a ~250-push/hour repo

Two workflows alternate between green and red for the same reason.

**Copy Trader Intelligence** — 4 of 7 hourly runs failed today (10:54, 12:54,
14:54, 15:53Z), all in `Commit all data changes`. Measured from job log
145718135021:

```
15:29:28 === Push attempt 1/8 (budget 1500s) ===
15:33:28 Rebase failed or timed out, trying merge strategy...   (240s pull timeout)
15:37:31  ! [rejected]  main -> main (fetch first)
15:37:34 === Push attempt 2/8 (budget 1500s) ===
15:41:34 Rebase failed or timed out, trying merge strategy...   (240s again)
15:55:36  ! [rejected]  main -> main (fetch first)              (14-min merge fallback)
15:55:36 ::error::Commit/push budget 1500s exhausted before backoff; aborting
```

The next run (47538836818) reproduced it exactly — 16:32:40 rebase timeout,
16:46:42 rejected after the merge fallback, budget gone. So this is deterministic
under load, not a fluke.

The rebase never completes inside its 240s cap, the merge fallback then takes
~14 minutes, and by the time it finishes origin/main has advanced again — so the
push is rejected and the next attempt repeats the same 18-minute cycle. Two
consequences worth stating plainly:

- `MAX_RETRIES=8` is unreachable: each attempt costs ~18 minutes, so the 1500s
  budget admits two attempts at most. Raising the budget only buys more of the
  same 18-minute cycles.
- origin/main takes a commit roughly every 14 seconds (~250 pushes/hour), so no
  integrate-then-push cycle that takes minutes can ever win the race. The fix has
  to make the cycle short, not the budget large.

**ALPHA ENGINE FAST** recovered too, but only just: run 47540730045 succeeded after
~57 minutes against a 60-minute job cap (its recent successful runs took 27–36
minutes). The cap was already raised 40→60 on 2026-11-16 for runtime drift, so a
near-cap run is a chronic-kill warning rather than a one-off.

**crypto intraday sim** — 2 of 30 runs failed the same way (`Commit sim state +
forward ledger`, 47513338370, 47534983522), with the 360s default budget aborting
after attempt 2. Self-recovered on the following tick both times.

Proposed (not applied here, deliberately — `.github/scripts/safe_commit_push.sh`
is shared by dozens of workflows and a semantics change needs its own tested PR):
skip the rebase attempt entirely and go straight to the `-X ours` merge, since the
rebase provably never finishes inside its cap and each one costs 240s of the
budget before the merge that actually works begins. That alone removes 480s and
two dead attempts per failure. A larger structural fix — committing generated data
to a side branch and landing it out-of-band — is out of scope for a sweep.

## 5. What is still unproven

- `fetch-movies-v3` 09:03Z scheduled run (the 1045 window claim).
- The next *scheduled* `enhanced-ml-crypto` run (16:24Z, 47541864103) and the
  next `forward-benchmark-ledger` run — dispatched/scheduled successes so far do
  not cover those cron slots.
