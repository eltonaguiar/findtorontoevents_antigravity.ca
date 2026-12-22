# daily-feed-summary poisoned runner-b; proven on the host and fixed at the source

## What was wrong

`#2516` (mine) added `sparse-checkout:` to `.github/workflows/daily-feed-summary.yml` with
`sparse-checkout-cone-mode: false` and a file entry. That workflow runs on
`${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`, and the repo variable is `gx10`, so it
executes on the **reused** self-hosted runners where the workspace persists between jobs.

## Proven on the host, not inferred

SSH to `eaguiar2015@192.168.2.52` and inspected the actual workspaces:

```
runner-b  promisor=true  filter=blob:none  sparseCheckout=true   skipworktree=59772 / 59998
runner-c  promisor=true  filter=blob:none  sparseCheckout=unset  skipworktree=0
runner-3  promisor=true  filter=blob:none  sparseCheckout=true   skipworktree=0
```

`runner-b`'s `.git/info/sparse-checkout` contained **exactly** the four paths this workflow
declares:

```
scripts
daily-feed
.github/scripts
.github/notify-failure.sh

scripts
daily-feed
.github/scripts
.github/notify-failure.sh
```

That is the smoking gun: 59,772 of 59,998 tracked files were marked skip-worktree, and the four
paths excluded were precisely this job's sparse list.

File-level proof, same repo same commit, three runners:

| file | runner-b | runner-c | runner-3 |
|---|---|---|---|
| `tools/build_clean_ledger_v2.py` | **MISSING** | present | present |
| `signal_aggregator/data/buy_now_report.txt` | **MISSING** | present | present |
| `KIMI_FEB172026/README.md` | **MISSING** | present | present |
| `rapid_validation/api/run_validation.php` | **MISSING** | present | present |
| `alpha_engine/traditional_test_portfolios.py` | **MISSING** | present | present |

All five tracked in the index (`git ls-files --error-unmatch` succeeds). This is the mechanism
behind every "missing file that exists at HEAD" failure: **runner-b only**.

## Note on the earlier disagreement

The peer's SSH reading reported `core.sparseCheckout=false` and 0 skip-worktree flags. That was
correct for the runner they inspected (`runner-c`), which is why we disagreed. The state is
per-runner, not fleet-wide. Both observations were true; neither generalised.

## The fix

Remove the sparse checkout entirely rather than cleaning up after it. This job also runs
`git add` + `.github/scripts/safe_push.sh`, which a sparse tree actively breaks — so the sparse
checkout was fighting the workflow's own purpose.

Cost of a full checkout: one clone of ~60k files on a runner that already holds the objects.
Cost of poisoning the runner: every later job failing mysteriously on a missing file. Not close.

The previous version of this PR added an end-of-job cleanup step instead. That is inferior: it
repairs after the damage and only in the workflows that carry it. Removing the source of the
damage is strictly better.

## Verified on the live runners

Before the fix, on `runner-b`:

```
sparseCheckout=true   skipworktree=59772
```

Cleared sparse config + all 59,772 index bits (via a null-separated `git update-index` batch —
the plain `xargs` path choked on two Unicode filenames), then `git checkout --force -- .`:

```
sparseCheckout=unset  skipworktree=0
git status --porcelain | wc -l   -> 0
all 7 previously-missing files   -> PRESENT
python check of every tracked path -> 0 missing
```

Then the same on `gx10-runner-3` (which had `sparseCheckout=true` with `.github`/`genome`).

Final state of all three runners: `sparse=unset, skipwt=0`.

- YAML parses; checkout step now carries only `token`.
- CRLF preserved, zero bare LF bytes.
