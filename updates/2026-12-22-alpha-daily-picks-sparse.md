# Remove the second (and last) gx10 sparse-checkout poisoner

## Context

Two workflows are both gx10-reachable and use `sparse-checkout:`. Only two:

| workflow | sparse list | runs-on |
|---|---|---|
| `daily-feed-summary.yml` | `scripts`, `daily-feed`, `.github/scripts`, `.github/notify-failure.sh` | `ACTIONS_RUNNER_LABEL` = gx10 |
| `alpha-engine-daily-picks.yml` | `.github`, `alpha_engine` | `ACTIONS_RUNNER_LABEL` = gx10 |

The other 19 workflows that use `sparse-checkout:` are `ubuntu-latest`/`ubuntu-24.04`, where the
workspace is ephemeral and nothing carries over to a later job.

## Why this one matters

Measured on `gx10-c9b9` over SSH:

```
runner-b  sparseCheckout=true   skipworktree=59772 / 59998   sparse list = daily-feed-summary's
runner-c  sparseCheckout=unset  skipworktree=0
runner-3  sparseCheckout=true   skipworktree=0               sparse list = this file's
```

So each gx10-reachable sparse workflow had poisoned a different runner. `runner-3`'s
`.git/info/sparse-checkout` held `.github` and `genome` — `.github` is this file's entry;
`genome` was stale from an earlier job.

## The fix

Remove the sparse checkout. This job needs `.github` and `alpha_engine`, but a full checkout is
one clone on a runner that already holds the objects, whereas a sparse one poisons every later
job on that runner.

## Alternative that was tested and rejected

A third-party soak test (arena.ai) modelled an end-of-job cleanup hook and concluded it closed
the class completely (`26 -> 0` full checkouts with missing files). That result is real but it
models the hook as running in the *same* shared workspace for every job. The hook only helps
jobs that carry it; removing the sparse checkout helps every job on the runner regardless. Both
belong, but the source removal is the one that does not depend on adoption.

Note on that test's other finding: it also flagged `_schedule-fields.yml` as a poisoner. That
workflow is `runs-on: ubuntu-latest`, so it cannot poison a gx10 workspace. It was modelled
against a shared scratch workspace, which is the right method for the mechanism but the wrong
conclusion for the fleet.

## Verification

- YAML parses.
- CRLF preserved, zero bare LF bytes.
- The live state on both poisoned runners has already been cleared (`sparse=unset`,
  `skipwt=0`), and all five previously-failing operations were re-run directly in `runner-b`'s
  workspace and now pass.
