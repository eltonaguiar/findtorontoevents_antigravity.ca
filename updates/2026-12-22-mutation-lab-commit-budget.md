# 2026-12-22 — Mutation Lab: promote commit step exhausted the default 360 s push budget

## Symptom

`Mutation Lab — Strategy Evolution Pipeline` (`.github/workflows/mutation-lab.yml`) run
`51176023300` (schedule, 2026-12-22T21:35:52Z) failed in the `promote` job, step
`Commit picks`:

```
##[warning]blobless fetch of origin/main failed after 120s (cap 120s): trying rebase pull
##[warning]rebase pull failed rc=124 after 75s (cap 75s): trying merge strategy
##[warning]merge pull failed rc=124 after 75s (cap 75s): no integrate strategy left
! [rejected]        HEAD -> main (fetch first)
Push failed on attempt 1...
...
##[error]Commit/push budget 360s exhausted before backoff; aborting
```

The previous and following scheduled runs succeeded (18:36Z success, next at 00:36Z).

## Root cause

`promote` calls `.github/scripts/safe_commit_push.sh` without overrides, so it uses the helper's
default `MAX_TOTAL_SECONDS=360`. During the 21:53-22:03Z window `main` was receiving a commit
every few seconds (Mutation Lab's own `Commit picks` started at 21:54:43Z and the blobless fetch
alone hit its 120 s cap; `git pull --rebase` and the merge fallback each hit their 75 s cap), so
the budget was gone before a push could integrate. This is the exact contention class the helper
and `updates/2026-12-04-gha-commit-contention-core.md` describe.

## Change

`.github/workflows/mutation-lab.yml`, `Commit picks` step:

```yaml
env:
  TOKEN_FOR_PUSH: ${{ secrets.GH_PAT || github.token }}
  GH_PAT: ${{ secrets.GH_PAT }}
  MAX_TOTAL_SECONDS: "900"
```

The `promote` job has `timeout-minutes: 20`, so 900 s fits with headroom. Other contended
writers in this repo use the same convention (e.g. `picks-now-refresh.yml` 480 s, `orbit` 600 s,
`copy-trader-intelligence.yml` 2400 s).

## Verification

- `actionlint .github/workflows/mutation-lab.yml` → exit 0, no findings.
- YAML parses; the step env only adds `TOKEN_FOR_PUSH`, `GH_PAT`, `MAX_TOTAL_SECONDS` to the
  existing step.
- Live check: the next scheduled Mutation Lab run (every 3 hours at :36) or a
  `workflow_dispatch` should complete `Commit picks` green.
