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

## Rule of thumb

A cached log answers "what did this run say". It does **not** prove the workflow
is currently healthy — for that, take the *latest* run and compare its id with
the newest entry here. If the latest run id is not in this table, the cached
logs are stale for that workflow.
