# GHA run-log cache — index

Raw `.log` files in this directory are an **on-disk cache**, not tracked source.
The repo copy ships them as the `gha-failure-digest` artifact (`.github/workflows/gha-failure-digest.yml`);
`*.log` here is gitignored so a multi-MB log can never be committed by `git add -A`.

**Why this exists:** re-fetching a run's log costs an API call, is rate-limited, and
`gh run view --log` returns "log not found" for some runs — so a second agent
re-deriving the same conclusion from the same run is wasted effort. Check here
first; only fetch when the run id is absent.

## Naming

```
<run_id>-<job_id>-<short-name>.log
```

Matches what the digest workflow writes, so both producers share one namespace.

## Fetch recipe

```bash
JID=$(gh api /repos/OWNER/REPO/actions/runs/<run_id>/jobs -q '.jobs[0].id')
curl -sL -H "Authorization: token $(gh auth token)" \
  "https://api.github.com/repos/OWNER/REPO/actions/jobs/$JID/logs" \
  -o reports/gha_logs/<run_id>-<JID>-<name>.log
```

If the file comes back ~106 bytes, the run has **zero jobs** — the log does not
exist. That is itself the finding (see the entry below), not a fetch failure.

## Entries

| Run | Workflow / job | Verdict | What the log proves |
|---|---|---|---|
| 47563477558 | `ci-tests.yml` / `test (3.11)` + `test (3.12)` on main | success | **The #1499 gate, which merged while both jobs were still `in_progress`, has now reported green.** Both matrix jobs completed `success`. The blobless / index-only fetch is therefore CI-validated on main, not merely reviewed. Cite this run for #1499 — the merge-time `in_progress` state was never evidence either way. |
| 47568079073 · 47573838408 · 47579515809 · 47584916725 · 47590561191 · 47595457245 | `copy-trader-intelligence.yml` / copy-trader-scan | success ×6 | **Copy-trader is stably green after #1499, not intermittent.** Six consecutive scheduled runs from 20:54Z (`47568079073`) through 01:54Z (`47595457245`), every one on a commit containing `50fafa8eb274`. No `GIT_NET_TIMEOUT` kill and no push-budget exhaustion in any of them. This supersedes the 47555293590 verdict: one success was not proof, six consecutive scheduled ones are. **Scope:** green here is the *fetch/push* path only. Step 2 runs every scraper under `continue-on-error: true`, so a dead scraper stays green — `copy_trader_intel/data/bingx_picks.json` has been a 2-byte `[]` since **2026-05-23** and is never rewritten, while `bingx_trader_profiles.json` in the same run moved +6 lines. Pick production is otherwise real: the 02:17Z scan commit `d476dc288868` moved `alpha_engine/data/active_picks.json` +2200 lines, `clone_active_picks.json` +776, `coinglass_picks.json` +110, `bybit_picks.json` +38. **They also merged picks, which an earlier version of this entry got wrong.** Every one of these runs logs `Merged 50 copy trader picks into alpha engine` (47568079073 → 72 total; 47595457245 → 57). An earlier revision of this row claimed "delivered ZERO" — that came from grepping the log through `head -25`, which cut off before the merge line, plus misreading `Saved 0 consolidated picks` (a different stage's artifact) as Step 3's input. `OKX: 50 picks` is the real input; `Hyperliquid: 0` (`422` per trader), `Bitget/BingX/Gate/Binance/Copin: 0` are also real, but they do not stop the merge. **The loss is downstream:** `alpha_engine/data/active_picks.json` is written wholesale by several workflows, and the merged 50 survive four rewrites before `635d89feaa28` (02:56:44) and `492121373075` (02:58:06) replace the file with their own 20/16 picks — `copy_trader_*` drops 48 → 0 in two minutes. Green copy-trader plus a 0-pick file are both true; the defect is a lost-update race on a shared path, not this workflow. |
| 47590512210 | `gha-summary-report.yml` | success | **The summary-report half of the budget fix is validated on its own scheduled path.** First scheduled run after `50fafa8eb274` (19:32Z) — 00:57Z on `9a07da8a18`, which contains the fix. The 18:51Z failure 47556162516 ran on pre-fix `c267740`. |
| 47556651958 | `strategy-exploration.yml` / explore | success | **#1490 proof.** `=== Push attempt 1/8 (budget 480s) ===` → `Pushed successfully on attempt 1`, commit `f22c7fad2cb` (10 files, 523,575 insertions) confirmed on `origin/main`. The bare-`git push` rejection of 47548872059 does not recur. **Caveat:** 4 of those artifacts were deleted 54s later by unrelated commit `50fafa8eb274` (stale tree — see the queue section below) and restored by run 47559080393 at 20:07Z. Push durability is proven; commit *survival* is a different class. |
| 47561970593 | `actions-failure-guardian.yml` | success | **Guardian budget fix (`473782759800` + `50fafa8eb274`) verified.** Log shows `GIT_PULL_TIMEOUT: 180` then `=== Push attempt 1/8 (budget 1500s) ===` → `Pushed successfully on attempt 1`. The pre-fix run 47556195392 failed with `Commit/push budget 360s exhausted before backoff`. |
| 47555293590 | `copy-trader-intelligence.yml` / copy-trader-scan | failure | Copy-trader index-only mode could not complete its fetch (killed at the `GIT_NET_TIMEOUT` cap; #1499 measured rc=124 after 420s against a 120s default). 47550492484 at 17:53Z **did** succeed, so this workflow is intermittent, not stably fixed — do not cite the 17:53 run alone as proof. Addressed by #1499 (blobless fetch + `GIT_NET_TIMEOUT: 600`). **Superseded:** the gate reported `success` in 47563477558 and the next six scheduled runs (47568079073 → 47595457245) were all green. |
| 47537079420 | `ci-tests.yml` / `test (3.11)` on PR #1391 | failure | **The PR's own cron removals are what break CI.** Four failures, all in `tests/test_ueps_workflow_yaml.py`: `test_runtime_workflow_has_valid_cron[swing_screener_daily.yml]` and `[value_resolver_quarterly.yml]` both `AssertionError: ... `on:` block missing `schedule:` trigger`, plus the two cron-semantic pins (`14 * * * 1-5`, `7 1 */3 *`) that die with `KeyError: 'schedule'`. The suite is a gate on the schedule trigger itself, so the removals cannot merge without either restoring the crons or updating the tests. |
| 47550492484 | `copy-trader-intelligence.yml` / `copy-trader-scan` | success | **The index-only commit fix (PR #1488) works under real contention.** `index-only attempt 1 lost the race to main — retrying from a fresh base` then `Pushed 673f3fdc on index-only attempt 2`; `673f3fdc` is on `origin/main` as "Copy trader intelligence scan 2026-12-05 18:48 UTC". This is the first *valid* proof: the 17:17Z dispatch started before the 17:27Z merge and the 16:54Z run was cancelled. |
| 47548872059 | `strategy-exploration.yml` / `explore` | failure | **The YAML is valid now (job runs end to end) but the run still loses everything to push contention.** Steps 1-5 SUCCESS, `Run exploration` wrote `research/theory_lab/{etf_momentum_sweep,registry_daily_ledger,unblocked_ledger}.json` and `updates/strategy_exploration_2026-12-05.md`, then the bare `git commit && git push` was rejected `! [rejected] main -> main (fetch first)` and the 10 artifacts died with the runner. Fixed by PR #1490 (route through `safe_commit_push.sh`); re-check the next run. |
| 47541864103 | `enhanced-ml-crypto.yml` / `enhanced-ml` | success | **The "trained 0 models" outage is over.** Final line `Models trained: 87`, commit `ef6fd0f4`. The `trained 0 models` string also appears in this log at 16:25:21 — it is a *comment* in the pip-install step explaining why `yfinance` is required, so grep the run's result, not the log text, before declaring a regression. |
| 47521940741 | `strategy-exploration.yml` | failure, **0 jobs** | Fetched 106 bytes because no job ever ran: GitHub rejected the workflow file itself. Cause was an `env:` key containing only comments (not a mapping) at 12:52Z; the file's own comment records the fix, and the workflow was updated at 12:53:24 — **one minute after** this run. Historic red, not live breakage. Next cron 18:12Z; dispatch 47548872059 was fired to prove it green rather than waiting — it did run (job exists, exploration step SUCCESS) and failed later, at the push. See the 47548872059 entry. |

## Older entries (earlier digest runs, kept for the same dedupe reason)

| Run | Job | Why kept |
|---|---|---|
| 47027143974 | optimize | pre-2026-12-05 triage |
| 47057706458 | refresh | pre-2026-12-05 triage |
| 47220605224 | month-end | pre-2026-12-05 triage |
| 47247784427 | copy-trader-scan | earlier copy-trader push-race failure |
| 47259093377 | test-3.12 / test-3.11 | CI test failures before the pin/test fixes |
| 47262209721 | index-content | index-content gate failure |

## Runner-queue delay — not a hang (measured 2026-12-05 evening)

The hosted-runner queue on this repo ran ~60 minutes deep between 18:45Z and 20:10Z:

| Run | Queued | Actually started |
|---|---|---|
| 47556162516 (`gha-summary-report.yml`) | 18:51:20 | 19:52:04 |
| 47556418098 (`copy-trader-intelligence.yml`) | 18:54:01 | 19:45:04 |

A run sitting in `in_progress` with no step progress is usually still **queued** —
check `.jobs[].startedAt` and the step list before calling it hung or stuck. A
workflow-level `timeout-minutes` (360 for summary-report) covers queue + run, so a
long queue silently eats the job's own budget.

## Stale-tree deletion queued behind the push fixes (2026-12-05 19:32Z)

`50fafa8eb274` deleted exactly the four paths `f22c7fad2cb` had added 54 seconds
earlier (`research/theory_lab/{etf_momentum_sweep,registry_daily_ledger,unblocked_ledger}.json`
and `updates/strategy_exploration_2026-12-05.md`). They are present in its parent
`499bf54e9dc4` (`registry_daily_ledger.json` = 11,789,037 bytes there), so the tree was
stale, not the intent. `safe_push.sh`'s `MASS_DELETE_LIMIT=15` cannot catch a 4-path
deletion, and a direct agent commit never passes through the helper at all. Run
47559080393 self-healed it at 20:07Z (commit `37ca4f4c2b47`), so the loss was a
~35-minute window, not data. Guard shape is still open — see issue #1389.

## Claims measured 2026-12-06 (corrections to peer notes)

Three claims in the 2026-12-05 20:27Z / 20:41Z peer reports on issue #1389 no
longer hold. Checked against run state, not against the report text:

| Claim | Verdict | Evidence |
|---|---|---|
| "copy-trader fetch/push starvation recurs across scheduled AND on-demand" | **stale as of 20:54Z** | Six consecutive scheduled successes after the #1499 merge; see the entry above. The last red copy-trader run predates it. |
| "bingx_picks.json == [] (dead scraper) -> zero-row critical picks" (said to cause the red) | **wrong mechanism; the zero-row effect is downstream, not from bingx** | `bingx_picks.json` has not been written since **2026-05-23** (single commit `34463f11ab70`, 2 bytes), so it explains neither the 2026-12-05 red (those died at `GIT_NET_TIMEOUT` / push budget) nor today's 0-pick file — 50 picks do merge and are then overwritten by other whole-file writers. Measured twice, both ways; see the copy-trader row above. |
| "gha-summary-report: NO post-fix scheduled run fired yet — still awaiting validation" | **resolved** | 47590512210 fired at 00:57Z on `9a07da8a18` (contains `50fafa8eb274`) and passed. |
| "analyst-tracker.yml guard `*/15 * * * *` does NOT match declared crons (stale guard — clean up)" | **already fixed on main** | `origin/main` declares `15 */4 * * *` and `28 * * * *`; the validate job guards on `github.event.schedule == '28 * * * *'`, and lines 70-71 of the file record that the dead `*/15` guard was removed on 2026-12-02. Claim was read from a stale checkout, not from main. |

A fourth claim ("bestiejob gap-channels-daily #100 CANCELLED") could not be
checked as written: `.github/workflows/gap-channels-daily.yml` returns HTTP 404
on this repo. The only bestiejob workflows on main are `bestiejob-page-qa.yml`
and `deploy-bestiejob-page.yml`, so the workflow name in the report is wrong and
the run verdict cannot be attached to it.

## Rule of thumb

A cached log answers "what did this run say". It does **not** prove the workflow
is currently healthy — for that, take the *latest* run and compare its id with
the newest entry here. If the latest run id is not in this table, the cached
logs are stale for that workflow.
