# What the busiest jobs actually are (measured, not extrapolated from the export)

## The measurement

The corpus quotes the 2026-12 usage export. I re-measured from the API at 10:00Z and immediately hit a limit worth
stating: **800 runs is the page cap, and those 800 runs cover only 107 minutes** (oldest `08:13:08Z`). So the numbers below
describe a **107-minute window**, not a day. On this repo that is enough to see the shape.

| workflow | runs | ok | fail | cancelled | minutes | min/run |
|---|---|---|---|---|---|---|
| Conflict Marker Check | 85 | 78 | 0 | 7 | 51 | 0.6 |
| Protected Path Guard | 52 | 52 | 0 | 0 | 69 | 1.3 |
| CI Tests | 40 | 18 | 9 | 9 | 276 | 6.9 |
| Workflow lint (actionlint) | 30 | 28 | 0 | 2 | 24 | 0.8 |
| Secret Scan (M-043) | 28 | 26 | 1 | 0 | 61 | 2.2 |
| Tribunal Runtime Gate | 28 | 28 | 0 | 0 | 25 | 0.9 |
| No stale DB passwords | 28 | 23 | 0 | 5 | 35 | 1.2 |
| F821 undefined names | 28 | 24 | 0 | 4 | 18 | 0.6 |
| CI | 27 | 27 | 0 | 0 | 33 | 1.2 |
| DB Password Leak Guard | 25 | 25 | 0 | 0 | 16 | 0.6 |
| Schedule Guard Gate | 19 | 19 | 0 | 0 | 15 | 0.8 |
| Workflow PYTHONPATH Guard | 19 | 17 | 0 | 2 | 14 | 0.7 |
| guard-bare-git-add | 19 | 18 | 0 | 1 | 12 | 0.7 |

**The busiest jobs are not the crons.** They are the push/PR micro-guards: ~361 runs and ~340 runner-minutes inside 107
minutes, which is ~4.5k minutes/day at this rate. Each one is cheap in isolation (0.6-2.2 min) and expensive in aggregate.

## What was already right

All eleven micro-guards already carry `concurrency: group: ${{ github.workflow }}-${{ github.ref }}`, and most already
carry `paths:` filters — several added on 2026-12-09 with the same reasoning (a PR that changes no Python file cannot
change a Python-name check's verdict). Freqency here is driven by commit volume (~1,150/day), not by sloppy crons.

## The one that was not scoped

`tribunal-runtime-gate.yml` declared:

```yaml
'on':
  pull_request:
  workflow_dispatch:
```

No path filter, so **every** pull request ran it — and each run downloads a 26-34 MB live payload before it can assert
anything. 28 runs and 25 minutes of a 107-minute window.

Its verdict is a function of `tools/assert_tribunal_runs.py` plus `MODULE = "alpha_engine.audit3_tribunal"` and that
module's import closure. A PR touching none of that cannot change the answer. The trigger is now:

```yaml
  pull_request:
    paths:
      - 'tools/assert_tribunal_runs.py'
      - 'alpha_engine/**/*.py'
      - 'audit_trail/**/*.py'
      - '.github/workflows/tribunal-runtime-gate.yml'
```

Safe to skip: the active "protect main" ruleset requires no status checks (deletion + non_fast_forward only) — the same
reasoning recorded for `no-stale-db-passwords` and `protected-path-guard` on 2026-12-09.

## Verified

YAML re-parsed with a strict loader: `pull_request` now carries the four paths, `workflow_dispatch` is unfiltered, and the
job definition is unchanged. **Effect is measurable next window:** tribunal runs should drop to PRs that touch `alpha_engine/`
or `audit_trail/`, instead of all of them.
