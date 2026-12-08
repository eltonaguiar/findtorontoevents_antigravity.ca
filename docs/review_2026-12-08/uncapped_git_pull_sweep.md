# Uncapped `git pull` sweep in GitHub workflow commit steps (2026-12-08)

Follow-up to `cancelled_ops_triage.md` / PR #1644.

## The defect

A commit step that runs a bare `git pull` has no per-operation cap. When the fetch
stalls, the step consumes the whole job `timeout-minutes`, GitHub reports the run
`cancelled`, and the commit the job just made is discarded — the schedule silently
loses a slot. Two shapes were live in the fleet:

    git pull --rebase origin main || true
    git pull --rebase --no-recurse-submodules -X theirs origin main 2>/dev/null || {

Reproduce (before this sweep):

    grep -rnE '^[[:space:]]*git pull' .github/workflows/*.yml | grep -v timeout

## What changed

**43 redundant inline pulls deleted (40 files).** Every one sat immediately before a
call to `safe_push.sh` / `safe_commit_push.sh` in the same step. Those helpers already
pull under a cap: `safe_push.sh` uses `timeout "${GIT_NET_TIMEOUT}"` (90s) with 8
retries inside a `SAFE_PUSH_BUDGET_SEC` wall-clock budget, `safe_commit_push.sh` uses
`timeout -k 10 "${GIT_PULL_TIMEOUT:-75}"` with its own `MAX_TOTAL_SECONDS` budget.
The inline pull was pure duplication, and deleting it also removes a `set -e` failure
point that could kill the step before the helper got a chance to retry.

**36 inline pulls wrapped where the pull *is* the integration step (25 run blocks).**
These are the retry/recovery shapes (`git pull ... || { git rebase --abort; ... }`,
`if ! git pull ...; then`, stash/pop merge recovery, `git pull && git push && break`
one-liners) where deleting the line would delete real logic. They now read:

    timeout -k 10 "${GIT_PULL_TIMEOUT:-75}" git pull ...

`-k 10` matters: a bare `timeout N` only sends TERM, and git can keep running for
seconds while its children hold the pipe — the failure mode that made
`timeout 75 git pull ... | sed` unbounded on money-ready / mutation-lab.

`dynamic-alpha-engine.yml` is a PowerShell step that shells out to WSL, so its two
pulls use a literal `timeout -k 10 75` — `${GIT_PULL_TIMEOUT:-75}` would be eaten by
PowerShell's own variable expansion before bash ever saw it.

## Intentional exceptions (not commands)

* `sports-smoke-and-e2e.yml:138` — a `git pull` inside a Discord message's JavaScript
  template literal (emergency-revert instructions), never executed.
* `discord-bot.yml:43` — `echo "::warning::git pull failed; ..."`, message text.
* Comment lines in `alpha-quant-stack.yml`, `audit-dashboard.yml`,
  `copy-trader-intelligence.yml`, `kalshi-snapshot.yml`, `luxalgo-signals.yml`,
  `meta-strategy.yml`, `multi-asset-scanner.yml`, `realtime-challenge.yml`,
  `sleeve-daily.yml`, `forward-test-new-strategies.yml`, `gate-config-emit.yml`,
  `backtest-and-deploy.yml`, `deploy-riseoftheclaw.yml` that document the defect.

After the sweep, `grep -rnE '^[[:space:]]*git pull' .github/workflows/*.yml | grep -v timeout`
returns nothing.

## Regression guard

`tests/test_workflow_git_pull_timeout.py` parses every workflow, walks each bash
`run:` block, and fails on any `git pull` in a simple command that has no `timeout`.
It quotes out string literals first (so `echo "git pull failed"` and JS template
literals are not commands), skips PowerShell blocks, carries an `ALLOWED` allowlist
that fails when stale, and unit-tests the detector against both defect shapes and
both fix shapes — so it is provably able to see the bug it is guarding.

Verified against `origin/main` blobs before the fix: the detector flags
`alpha-gainer-capture.yml`, `sports-prediction-market-sync.yml`,
`signal-recorder.yml` and `strategy-perf-by-class-rebuild.yml`; on this branch it
returns zero offenders.
