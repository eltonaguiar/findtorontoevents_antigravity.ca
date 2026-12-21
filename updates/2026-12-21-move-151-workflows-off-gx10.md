# 2026-12-21 — Move 151 workflows off the self-hosted gx10 runners to GitHub-hosted runners

## What was wrong

The majority of this repo's jobs ran on three self-hosted `gx10` runners. Counted with a YAML parser over the 427
workflow files on `main` (477 jobs): 253 jobs read `runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`,
23 are written as `[self-hosted, gx10]` and 2 take a gx10 label from an input, against 189 on a literal
`ubuntu-latest` / `ubuntu-24.04`. That is 278 of 477 jobs (58%) on gx10.

The repo variable `ACTIONS_RUNNER_LABEL` was set to `gx10` on 2026-12-17T13:12Z, which is what routes the 253
jobs there. The gx10 queue was over 100 runs deep for most of 2026-12-21. In a sample of 119 completed jobs that day
(13:37 to 19:37 UTC), 66 of 72 GitHub-hosted jobs succeeded and 18 of 47 gx10 jobs succeeded, with 16 cancelled.

The gx10 runners exist because `.github/workflows/ops-db-egress-probe.yml` records that `mysql.50webs.com`
rejects GitHub-hosted runners with error 1045: the MySQL grant is tied to client addresses and hosted-runner
addresses rotate (issue #1917). That reason applies to workflows that reach the database. It does not apply to a
workflow that never does.

## What changed

For 151 workflow files, every `runs-on` line that read the variable now names a GitHub-hosted runner directly:

```
runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}   ->   runs-on: ubuntu-latest
```

- 164 `runs-on` lines replaced across the 151 files. Three files fell back to `ubuntu-24.04`; one of them,
  `sports-betting-refresh.yml`, now names `ubuntu-24.04` because it runs Playwright chromium.
- In 15 of the files the `Recover stale runner workspace` step (`.github/actions/recover-workspace`) is removed.
  It repairs a persistent self-hosted workspace and has nothing to do on a GitHub-hosted runner, which starts
  from a clean checkout.
- `master-automation-scheduler.yml` and `overnight-mutations.yml`: one job each had `timeout-minutes: 360`,
  which is the maximum for a GitHub-hosted job. Both are lowered to 330 so a job that runs to its limit is not
  cut off by the platform limit first.
- In `update-creator-news.yml` a comment on the `runs-on` line ("branch-scoped routing proof") is removed with
  the variable it described.

Nothing else in those files changed. The repo variable `ACTIONS_RUNNER_LABEL` is not changed by this commit and
stays `gx10`.

## Which files were not moved, and why

Of the 221 files that read the variable, 70 keep it:

- 44 pass a database secret to a step. They stay on gx10 until a login to the MySQL host is shown to succeed
  from a GitHub-hosted runner.
- 22 pass no database secret but use file transfer or name a gx10-only path. They stay.
- 4 pass no database secret but reach the MySQL host through a script with hard-coded defaults, so on a hosted
  runner they would hit the address restriction without a secret to explain it:
  `darwin-evolution.yml`, `worldclass-intelligence.yml`, `worldclass-pipeline.yml`, `academic-strategies-daily.yml`.

## How the 151 were chosen

Each of the 155 candidates (no database secret, no file transfer, no gx10-only path) was read file by file and its
invoked scripts traced for: a MySQL reach without a secret, runner-local state (`/home/...`, `/mnt/...`, a gitignored
database file read on the runner's disk), `docker` or `services:`, a job time limit over 300 minutes, and a
Python pin unavailable on hosted runners. The per-file verdicts are in the pull request that carries this note.

Not traced: imports made dynamically inside function bodies. A moved workflow that still reaches MySQL that way
would fail on a hosted runner and be moved back.

## How this was verified

Run on the edited tree, each with the same result on unmodified `main`:

- actionlint 1.7.7 over `.github/workflows/*.yml` with `-shellcheck=`: exit 0, no findings.
- `python -m pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py -q`: 22 passed.
- `tools/silent_continue_on_error.py --verify`: exit 0, same baseline notice as `main`.
- `tools/gha_stagger_minute_zero.py --verify`: exit 0, 0 crons at minute 0.
- `tools/gha_dead_endpoint_guard.py`: exit 0, 427 workflows, 0 references.
- `scripts/schedule_guard_lint.py --root .`: exit 0, 427 scanned, 0 findings; its invariant test: 38 passed.
- `tools/check_workflow_pythonpath.py`: exit 0, 0 violations. `tools/guard_bare_git_add.py`: exit 0.
- `tests/test_protected_path_guard.py`: OK.
- Every changed file parses as YAML and keeps the line endings it has in git.
- After the edit, no moved file still reads the variable or references `recover-workspace`, and the 70 unmoved
  files are unchanged.

Not yet verified: a run of each moved workflow on a GitHub-hosted runner. That is confirmed after the merge, one
run per workflow; a workflow that fails on a hosted runner for a reason tied to the runner is moved back.
