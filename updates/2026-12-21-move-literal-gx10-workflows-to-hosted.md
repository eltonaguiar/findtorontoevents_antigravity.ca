# 2026-12-21 — Move the direct-gx10 workflows that do no FTP to GitHub-hosted runners

## What was wrong

Of the 456 workflow files on `main`, 24 name the self-hosted runner directly (`runs-on: [self-hosted, gx10]`, or a
label taken from an input) and never read `vars.ACTIONS_RUNNER_LABEL`, so the earlier move of 151 workflows
(`updates/2026-12-21-move-151-workflows-off-gx10.md`) did not reach them. Two of the 24 touch no file transfer
and no address that only gx10 can reach:

- `gha-log-archive.yml` (every 30 minutes) downloads run logs through the GitHub API with the job's own
  `GITHUB_TOKEN` and commits them under `gha_logs/`.
- `ops-log-audit.yml` (every 30 minutes, 3 shards) reads the repo's runs feed through the GitHub API and uploads
  a small JSON file as an artifact.

Neither reads a file that exists only on gx10. `gha-log-archive.yml` writes to `gha_logs/` inside the checkout
(`--outdir gha_logs`; state in `gha_logs/.archive_state.json`), which is tracked in git, and `ops-log-audit.yml`
writes `audit_shard_<n>.json` in the workspace. Both read only `api.github.com`.

The gx10 queue stood at 137 queued runs when this was written. Three recent `gha-log-archive.yml` runs were
cancelled while waiting for a runner, and its newest 17 failures in the last 100 runs were all commit-push
timeouts: the run is scheduled on a runner only when a slot frees, and by then the gap to `main` is larger than
the push budget.

## What changed

- `gha-log-archive.yml`: `runs-on: [self-hosted, gx10]` becomes `runs-on: ubuntu-latest`.
- `gha-log-archive.yml`: the `Recover stale runner workspace` step is removed. It repairs a reused self-hosted
  workspace and has nothing to do on a hosted runner, the same removal made in 15 of the 151 files moved earlier.
- `ops-log-audit.yml`: `runs-on: [self-hosted, gx10]` becomes `runs-on: ubuntu-latest`. Its comment
  "3 shards on the gx10 pool" and the `(self-hosted)` in its display name are left as they are: the name is a
  key in `GHACTIONS_LIVE/gha_quality.json` and `reports/gha_actions_summary.json`, so renaming it would break
  those reports.

Nothing else in either file changed. Line endings are unchanged (git stores LF for both).

## What was not moved, and why

The other 22 files stay on gx10:

- 12 deploys and 7 operations checks that log in to an FTP server (`lftp`, `curl -T ftp://`, Python `ftplib`, or
  a step that maps `secrets.FTP_*`). The owner's decision on 2026-12-21 is that a workflow which really uploads or
  probes over FTP stays on gx10 while it works.
- `ops-ftp-docroot-probe.yml` is one of those 7.
- `ops-db-egress-probe.yml` tests the login to `mysql.50webs.com` from gx10's own address. A hosted twin,
  `ops-db-egress-probe-hosted.yml`, already exists, so the gx10 probe is the comparison it measures against.
- `runner-smoke-test.yml` and `runner-smoke-test-linux.yml` exist to check that a self-hosted runner answers.
  Their only trigger is `workflow_dispatch`.

## How this was verified

Run on the branch, each with the same result on unmodified `main`:

- actionlint 1.7.7 over `.github/workflows/*.yml` with `-shellcheck=` and `.github/actionlint.yaml`: exit 0.
- `python -m pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py -q`: 22 passed.
- `python tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json --verify`:
  exit 0.
- `python tools/gha_stagger_minute_zero.py --verify`: exit 0.
- `python tools/gha_dead_endpoint_guard.py`: exit 0.
- `python scripts/schedule_guard_lint.py --root .`: exit 0.
- `python -m pytest tests/test_schedule_guard_invariant.py -q`: 38 passed.
- `python tools/check_workflow_pythonpath.py`: exit 0.
- `python tools/guard_bare_git_add.py`: exit 0.
- `python tests/test_protected_path_guard.py`: OK.
- Both files parse as YAML, and after the edit neither names `self-hosted`, `gx10` or `recover-workspace`.

Not yet verified: a run of either workflow on a GitHub-hosted runner. That is confirmed after the merge, one
`workflow_dispatch` run per workflow. `gha-log-archive.yml` runs every 30 minutes and its next scheduled run is the
first hosted run.
