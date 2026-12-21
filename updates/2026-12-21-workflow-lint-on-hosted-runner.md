# Workflow lint (actionlint) moved to GitHub-hosted runners (2026-12-21)

## What was wrong

`.github/workflows/workflow-lint.yml` is the `Workflow lint (actionlint)`
check that runs on every pull request touching a workflow file. Its
`runs-on` read `${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`, and
the repo variable `ACTIONS_RUNNER_LABEL` is `gx10`. The check therefore
queued on the self-hosted `gx10` pool, which is backlogged, and it was the
one check still waiting on every pull request opened on 2026-12-21.

The job has no file transfer and nothing else that needs `gx10`: it checks
out, downloads the pinned `actionlint` 1.7.7 binary from the tool's GitHub
release page and runs Python lint scripts.

## What changed

- `.github/workflows/workflow-lint.yml`, one `runs-on` line (line 60):
  `runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}` became
  `runs-on: ubuntu-latest`.
- The comment above the install step (lines 76-80) said the job runs on the
  self-hosted `gx10` pool. It now says the job runs on GitHub-hosted
  `ubuntu-latest` (x86_64), and that the `arm64` branch of the asset `case`
  is kept for any self-hosted ARM64 caller.
- No trigger, step, `case` logic, pinned `actionlint` version or file list
  changed. `.github/actionlint.yaml` is untouched: it still declares the
  `gx10` label, which the FTP workflows that stay on `gx10` still use, and
  `tests/test_workflow_lint_gate.py` asserts that it does.
- The repo variable `ACTIONS_RUNNER_LABEL` is untouched.

## How it was verified

- The install step's shell was extracted from the workflow file and run in
  WSL Ubuntu on x86_64: it downloaded `actionlint` 1.7.7 (`linux_amd64`)
  and `./actionlint --version` printed `1.7.7`.
- Repo gates on the branch and on unmodified `main` as the control, all
  exit 0 on both: `actionlint` 1.7.7 (`-no-color -shellcheck=` over
  `.github/workflows/*.yml`), `tests/test_workflow_lint_gate.py`,
  `tests/test_action_pin_baseline.py`,
  `tools/silent_continue_on_error.py --verify`,
  `tools/gha_stagger_minute_zero.py --verify`,
  `tools/gha_dead_endpoint_guard.py`, `scripts/schedule_guard_lint.py --root .`,
  `tests/test_schedule_guard_invariant.py`,
  `tools/check_workflow_pythonpath.py`, `tools/guard_bare_git_add.py`,
  `tests/test_protected_path_guard.py`.
- The actionlint check on this pull request's own head commit still ran on
  `gx10`, because the workflow file on `main` kept the variable until the
  merge. The first run on `main` after the merge is the one that shows the
  hosted runner.
