# 2026-12-21 — Move 38 database workflows off the self-hosted gx10 runners to GitHub-hosted runners

## What was wrong

After `updates/2026-12-21-move-151-workflows-off-gx10.md`, 70 workflow files still read
`runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`. 44 of them pass a database secret to a step, and they were kept on gx10
for one reason: `.github/workflows/ops-db-egress-probe.yml` and issue #1917 record that `mysql.50webs.com` refuses GitHub-hosted
runners.

That record is out of date. `forward-observations-ingest.yml` run 50872187387 (2026-12-21T18:42Z, label `ubuntu-latest`, runner
GitHub Actions 1001267130) logged in to `mysql.50webs.com` with the stocks user at 18:43:39Z and read a 4,314-row table from it. The
same workflow succeeded at 06:52Z and 12:43Z. A GitHub-hosted runner reaches the database, so the database alone is no longer a reason
to stay on gx10.

## What changed

Each of the 44 files was read in full. 38 move:

- Every `runs-on` line that read the variable now names the runner directly: 51 lines in the 38 files.
  `sports-clv-closing-capture.yml` names `ubuntu-24.04`, the fallback its three lines already had; the rest name `ubuntu-latest`.
- In 6 of the moved files the `Recover stale runner workspace` step (`.github/actions/recover-workspace`) is removed. It repairs a
  persistent self-hosted workspace and has nothing to do on a GitHub-hosted runner.
- `cftc-cot-refresh.yml`: the comment on the `runs-on` line ("branch-scoped routing proof") is removed with the variable it described.

No job in the 44 had a time limit over 300 minutes, so none is lowered. Each file keeps the line endings it has in git.

## Which files were not moved, and why

6 files stay on gx10. Each deploys files over FTP from the same job that reads a database secret, and file transfer from a
GitHub-hosted runner is a separate question that this change does not answer:

| File | File transfer |
|---|---|
| `db-sync-to-mirror.yml` | `lftp` to the 50webs origin and to torontoevent.net (lines 103, 409, 542, 554) |
| `deploy-fc-api-hotfix.yml` | `ftplib` to the 50webs origin and to torontoevent.net (102, 156, 247, 299) |
| `incubator-pipeline.yml` | `ftplib` to the 50webs origin and to torontoevent.net (78, 101, 166, 187) |
| `kimi-feb172026-live.yml` | `lftp` mirror on the manual deploy modes (358, 381) |
| `rapid-validation-CLAUDECODE_Feb152026.yml` | `curl ftp://` to the 50webs origin (74, 99) |
| `torontoevent-rapid-validation.yml` | `curl ftp://` to torontoevent.net (108, 112) |

## Findings that affect how the moved files run

- `DB_PASSWORDS_JSON` is referenced by `battleground-mass-backtest.yml` (line 80) and `battleground-mass-backtest-part2.yml`
  (line 71) and is not in the repository's list of secret names. A secret that does not exist expands to an empty string, so the step
  does not fail there, on either runner. The same step passes `AUDIT_DB_PASS` from `secrets.MYSQL_PASSWORD`, which `tools/db_env.py`
  uses when the JSON is empty. No secret was created or changed.
- `mutation-lab.yml` passes `secrets.DB_HOST`, `DB_USER`, `DB_PASS` and `DB_NAME` to its scout job (lines 47-50). None of these
  names is in the repository's list of secret names, so they are empty on gx10 as well. Moving the file does not change what the scout
  job does.
- `clean-ledger-v2-rebuild.yml` (lines 67, 82) and `outcome-resolver.yml` (66, 86, 150, 151, 170, 197, 270) name a literal password as
  the last fallback. Both secrets in front of it exist, so the fallback is not reached.
- `ops-db-egress-probe.yml` still states that hosted runners are refused. This commit does not edit that file.

## How this was verified

Run on the edited tree and on unmodified `main`, each with the same result:

- actionlint 1.7.7 over `.github/workflows/*.yml` with `-shellcheck=`: exit 0, no findings.
- `python -m pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py -q`: 22 passed.
- `python tools/silent_continue_on_error.py --verify`: exit 0, same baseline notice as `main`.
- `python tools/gha_stagger_minute_zero.py --verify`: exit 0, 0 crons at minute 0.
- `python tools/gha_dead_endpoint_guard.py`: exit 0, 428 workflows, 0 references.
- `python scripts/schedule_guard_lint.py --root .`: exit 0, 428 scanned; `python -m pytest
  tests/test_schedule_guard_invariant.py -q`: 38 passed.
- `python tools/check_workflow_pythonpath.py`: exit 0, 0 violations. `python tools/guard_bare_git_add.py`: exit 0.
  `python tests/test_protected_path_guard.py`: OK.
- After the edit no moved file reads the variable or references `recover-workspace`, the 6 unmoved files are unchanged, and each
  changed file parses as YAML and keeps the line endings it has in git.

Not yet verified: a run of each moved workflow on a GitHub-hosted runner. That is confirmed after the merge, one run per workflow; a
workflow that fails on a hosted runner for a reason tied to the runner is moved back.
