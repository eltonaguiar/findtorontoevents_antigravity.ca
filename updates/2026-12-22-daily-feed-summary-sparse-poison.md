# daily-feed-summary poisoned the gx10 runner it shares

## What was wrong

This is my own regression. `#2516` added `sparse-checkout:` to
`.github/workflows/daily-feed-summary.yml` (with `sparse-checkout-cone-mode: false`, and a
file entry `.github/notify-failure.sh`). That workflow runs on
`${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`, and the repo variable is `gx10`, so
it executes on the **reused** self-hosted runners.

Measured runners, from the job API:

| run created | runner |
|---|---|
| 2026-12-21T14:11:51Z | `gx10-arm64-linux-2` |
| 2026-12-21T16:11:34Z | `gx10-arm64-linux-2` |
| 2026-12-21T18:12:55Z | `gx10-arm64-linux-3` |

A sparse checkout leaves two things in that workspace:

1. `core.sparseCheckout=true` (+ `core.sparseCheckoutCone`, `.git/info/sparse-checkout`)
2. `skip-worktree` bits in the index

A later job on the same runner that asks for a **full** checkout clears neither. Its
checkout exits 0 and its tree is silently short every path `daily-feed-summary` excluded
(`scripts`, `daily-feed`, `.github/scripts`, `.github/notify-failure.sh` — so the whole
repo except those). That is the same class as the `xiao mi mimo` / `arena.ai` findings and
it is what produced the missing-file and doubled-`PYTHONPATH` failures.

There is exactly **one other** gx10-reachable workflow with a sparse checkout:
`alpha-engine-daily-picks.yml`. The other 19 sparse-checkout workflows are all
`ubuntu-latest`/`ubuntu-24.04`, where the workspace is ephemeral and nothing carries over.

## What changed

A `Clear this job's sparse-checkout state` step with `if: always()`, placed after the work
steps and before the FTP deploy. It unsets `core.sparseCheckout`/`Cone`, removes
`.git/info/sparse-checkout`, and clears any `skip-worktree` bits.

Cleaning up at the end rather than only repairing at the start matters: it stops this job
from being a poisoner for every workflow that lands on that runner afterwards, including
workflows that will never carry a repair step of their own.

## Verification

Scratch repo, three tracked files, poisoned exactly as a sparse checkout leaves it:

```
BEFORE: sparse=true  skipwt=2  files=1/3
clearing core.sparseCheckout left by this job's sparse checkout
clearing 2 skip-worktree bit(s)
AFTER:  sparse=unset skipwt=0
```

Then the next job's plain `git checkout --force` on that cleaned workspace:
`files=3/3`, all three present. Without the step the same checkout leaves `1/3` and
reports no error.

- YAML parses; step order confirmed
  `['(uses)', 'Setup Python', 'Install dependencies', 'Generate daily feed summary',
   'Show summary preview', "Clear this job's sparse-checkout state",
   'Deploy to production via FTP', 'Commit summary (hourly only)',
   'Notify sandbox on failure']`.
- CRLF preserved, zero bare LF bytes.

## Note on scope

`#2545` fixes the receiving end in the shared `recover-workspace` action. This fixes the
producing end for this workflow. Both are needed: the action only runs in workflows that
invoke it, and 39 active workflows can reach gx10.
