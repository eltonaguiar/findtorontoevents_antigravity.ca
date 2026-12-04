# The digest can only see a window. This asks the question directly.

## The gap this closes

`gha-failure-digest.yml` reports the latest run of every workflow **it saw in the
last N runs**. That is a coverage statement: with even the widened 1,000-run
default (~10h at ~2,400 runs/day), a weekly cron that broke three weeks ago can
never appear, and "no recent failures" is a statement about ~10 hours, not health.

No window can fix that, because the answer to *"does every workflow have a current
conclusion?"* is per-workflow by definition.

## What this adds

`tools/gha_workflow_census.py` + `.github/workflows/gha-workflow-census.yml`
(6-hourly, `workflow_dispatch` too):

```
GET /repos/{o}/{r}/actions/workflows?per_page=100          5 calls
GET /repos/{o}/{r}/actions/workflows/{id}/runs?per_page=1  1 per workflow
```

~420 calls for 415 workflows — **~42% of the repository's 1,000/hr `GITHUB_TOKEN`
budget**, which is why it is 6-hourly and not part of the digest. It refuses to
start below `--min-quota 500` remaining rather than starving every other job on the
same token, and it records the measured cost in the output.

**GraphQL cannot do this cheaply** — I tried it first: `Repository.workflows` does
not exist in the schema (`undefinedField workflows`), so there is no nested
`runs(first:1)` shortcut and no way to avoid the per-workflow call. The 415 calls
are the honest price.

Output is `reports/gha_workflow_census.json`: every workflow with its state,
latest conclusion, age in days, run id/event/branch, plus `red_active` (failing,
not disabled) and `stale_active` (no run inside the threshold, not disabled).

## First live run, 2026-12-04 (measured, this account)

```
workflows: 415 (active 402, disabled 13) | api calls: 421 | quota 3251 -> 2751
conclusions: success=392, failure=8, in_progress=10, cancelled=1, queued=1, never_run=3
never run: 3 | stale (>14d, active): 6
```

Eight active failures, which the window-based digest could not all show:

| Workflow | Age | Trigger | Verdict |
|---|---|---|---|
| Strategy Genome Evolution | 0.01d | push on `fix/gha-commit-contention-and-silent-failures` | non-default-branch push — excluded by the digest filter, correctly |
| **Index All Creator Content** | 0.09d | **schedule on `main`** | the one genuinely recurring live red |
| Clear Channel Command | 7.48d | dispatch on `main` | stale red, inside no window |
| Ops - laptop sshd in WSL | 7.9d | push on `ops/laptop-ssh` | branch push |
| Ops - laptop SSH setup | 7.91d | push on `ops/laptop-ssh` | branch push |
| Won PNL Contradiction Backfill | 7.98d | dispatch on `verify/self-hosted-routing` | branch push |
| (+2 more, same shape) | | | |

And the stale list, which also **re-corrects the "334/334 workflows starved >14d"
claim** in the wrap plan: of 402 active workflows, **6** have no run in >14 days
(Copilot cloud agent 192d, `strategy_performance.json` no-regression guard 190d,
Dependency Graph 18.8d) and 3 have never run at all — not 334.

## Verification

- **Live run above**: 415 records, 421 API calls, 17.6s wall, quota measured
  3251 → 2751, exit 0.
- `tests/test_gha_workflow_census.py` — **10 passed**: never-run counts as stale
  (never running cannot mean current), all three `disabled_*` state variants are
  detected, `in_progress` is never reported as a failure, disabled reds stay out of
  `red_active`, stale ordering, and the workflow file is parsed to assert the cron
  is 6-hourly with `actions: read` only.
- Not yet observed in a real Actions run — the first scheduled fire is the proof of
  the commit step; the script itself ran live above with the same code.

## Non-goals

It makes no verdicts and closes nothing. It is a census: the digest decides what is
live-red, this decides whether the digest's blind spot still exists.
