# Least-privilege `permissions:` for GitHub Actions (2026-12-08)

## What changed

49 workflow files under `.github/workflows/` now declare an explicit, minimal
top-level `permissions:` block. No job logic, trigger, action pin, step or
command was changed. The diff is 149 added lines and 2 removed lines: every
added line is the `permissions:` header or `contents: read`, and the only
removed lines are two unnecessary `contents: write` grants.

Three classes were edited, lowest risk first:

### 1. Add `permissions: contents: read` where every job already scopes itself (20 files)

These workflows had no top-level `permissions:` but every job already declared
its own. GitHub replaces the workflow default entirely for a job that declares
`permissions:`, so adding a top-level block cannot change the token a job gets.
It only documents the floor and stops a future inherited default from granting
more than intended.

Files: `backfill-features.yml`, `backfill.yml`, `backtest-and-deploy.yml`,
`backup-verify.yml`, `breakout-arena.yml`, `crypto-ml-tracker.yml`,
`deploy-vetted-picks.yml`, `enhanced-ml-crypto.yml`,
`forward-signal-scanner.yml`, `funding-rate-collector.yml`, `gainer-predictor.yml`,
`gate-config-emit.yml`, `gha-scan-job.yml`, `kimi-goldmine-collector.yml`,
`meta-strategy.yml`, `ml-forward-test.yml`, `skyrocket-detector.yml`,
`spy-data-refresh.yml`, `swarm-janitor.yml`, `tv-strategy-scanner.yml`.

`gha-scan-job.yml` is the reusable commit-and-push job. Its job-level
`contents: write` still wins; the new top-level read is only the default for
callers that do not pass a job-level block.

### 2. Add `permissions: contents: read` to proven read-only workflows (27 files)

These had no `permissions:` anywhere, and no write path: no `git push`,
`git commit`, `safe_push.sh`, `safe_commit_push.sh`, writer action, `gh` write
call, `github-script` mutation, or `TOKEN_FOR_PUSH`. Their referenced scripts
were also inspected (55 blobs) and contain no push or GitHub API mutation.

Files: `cftc-cot-refresh.yml`, `clear-channel-command.yml`,
`closed-picks-command.yml`, `daily-miracle-scan.yml`,
`daily-picks-snapshot.yml`, `daily_runs.yml`, `deals-refresh.yml`,
`discord-token-selftest.yml`, `goldmine-tracker.yml`, `hierarchical-bayes.yml`,
`hoffman-tracker.yml`, `index-creator-content.yml`,
`insider-trades-refresh.yml`, `ml-health-monitor.yml`,
`news-video-healthcheck.yml`, `refresh-creator-updates.yml`,
`regime-detector.yml`, `schema-drift-audit.yml`, `sec-edgar-fetch.yml`,
`smart-money-tracker.yml`, `sports-forensics-weekly.yml`,
`strategy-health-report.yml`, `test-fast.yml`,
`torontoevent-goldmine-tracker.yml`, `weekly_score_quartile_spread.yml`,
`worldclass-intelligence.yml`, `worldclass-pipeline.yml`.

### 3. Remove an unnecessary `contents: write` (2 files)

* `torontoevent-deploy-riseoftheclaw.yml` publishes over FTP
  (`ftplib` + `FTPGODADDY*` secrets). The only git command is
  `git rm --cached tmp/fte_clone`, which touches the local index and is never
  pushed. `contents: read` is enough for checkout.
* `won-pnl-contradiction-backfill.yml` writes to MySQL and uploads a JSON
  artifact. It has no commit or push step at all.

## Why the rest were left alone

232 workflows with top-level `contents: write` actually commit or push data
(`safe_push.sh`, `safe_commit_push.sh`, `git commit`/`git push`,
`git-auto-commit-action`, `create-pull-request`, `github-script` contents
mutations, or a reusable workflow called with `commit-paths`). Narrowing those
without rewriting their push path would break the data pipeline, so they keep
`contents: write`.

Six workflows currently rely on the repository's default token because neither
the workflow nor the job declares `permissions:`. A top-level read would
silently break their push steps:

| Workflow | Pushing step |
| --- | --- |
| `benchmark-comparison.yml` | Commit benchmark results |
| `claude-gainer-tracker.yml` | Step 6: Commit results / Commit new model |
| `genome-evolution.yml` | Commit results |
| `overnight-mutations.yml` | Commit results |
| `torontoevent-backtest-and-deploy.yml` | Commit updated results |
| `weekly-strategy-scorecard.yml` | Commit scorecard |

These need a follow-up that moves `contents: write` to the job level, not a
top-level default.

## Verification

* `python` + PyYAML: all 420 active workflow files parse; for every edited file
  the parsed document with `permissions` removed is identical to the original,
  and `permissions.contents == read`.
* `actionlint -shellcheck= ` (1.7.12) on all 49 changed files: exit 0.
* `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py -q`:
  20 passed, 1 failed. The failure is pre-existing on the base commit:
  `backfill.yml` and `signal-recorder.yml` pin `actions/checkout@v6` /
  `actions/setup-python@v6` below the v7 floor. `signal-recorder.yml` is not
  touched by this change; the same failure reproduces with the branch stashed.
  It is reported here rather than fixed, to keep this PR permissions-only.

## Follow-ups (not in this PR)

1. Move `contents: write` from the workflow to the pushing job in the six
   default-token workflows above, then add a top-level read.
2. Rewrite the remaining 15 no-permissions workflows that contain deploy or
   upload vocabulary; they need a human read to prove they never push.
3. Consider a lint rule: a job that runs `git push` must declare
   `permissions: contents: write` itself, so the workflow default can stay read.
