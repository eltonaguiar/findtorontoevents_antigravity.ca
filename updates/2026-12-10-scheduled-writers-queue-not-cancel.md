# 32 scheduled workflows still cancelled their own in-flight predecessor

**Date:** 2026-12-10
**Found in:** run 48594029358 (the actionlint install verification on #2086), step *workflows should queue, not cancel (advisory)*:

```
scheduled workflows: 337
still cancel-in-progress: true -> 32
```

## Why it matters

`cancel-in-progress: true` on a **scheduled** workflow means the next fire kills the run already executing —
mid-write for a data pipeline. GitHub files that run as `cancelled`, a conclusion every triage in this repo treats
as noise, and the file the run was writing stays half-written. The repo already encodes this policy in
`tools/gha_queue_scheduled_runs.py` ("queuing is the correct behaviour for a writer; cancelling is correct for a
superseded CI run on a push"), but the gate that enforces it is **advisory** — so the estate drifted back to 32.

## Change

Ran the repository's own rewriter (`python3 tools/gha_queue_scheduled_runs.py`): 337 scheduled workflows scanned,
**32 files / 32 lines changed**, each one the value of `cancel-in-progress:` inside a file whose `on:` declares
`schedule`. Nothing else touched — rewriter is line-level and idempotent, so the diff is `2 +-` per file.

```
audit-drift-telemetry  audit3-health  ci-tests  cross-db-audit  deals-refresh  full-site-js-errors
gha-queue-audit  guard-bare-git-add  hyro-daily  insider-trades-refresh  live-monitor-refresh
ml-health-monitor  news-video-healthcheck  pick-data-quality-gate  riseoftheclaw-weekly-backtest
schema-drift-audit  schema-drift-watchdog  sec-edgar-fetch  secret-scan  simulation-picks-resolver
smart-money-tracker  stale-branch-cleanup  taste-profile-scan  torontoevent-deploy-riseoftheclaw
torontoevent-rapid-validation  torontoevent-spike-scanner  tv-paper-tpsl-watchdog  update-creator-news
validate-hf-asset-class  worldclass-intelligence  worldclass-pipeline  zero-job-run-guard
```

## Verification

```
$ python3 tools/gha_queue_scheduled_runs.py --verify
scheduled workflows: 337
still cancel-in-progress: true -> 0
$ python3 -m pytest tests/test_concurrency_queue_policy.py tests/test_workflow_lint_gate.py -q
15 passed
```

## Left alone, deliberately

The gate stays **advisory** rather than hard-fail. Turning it into a blocking check is a policy change (it would
fail any push that adds a scheduled workflow with `cancel-in-progress: true`), and the owner has not asked for
that; flipping it here would be exactly the kind of unrequested gate-tightening that gets reverted.

Separate finding, not fixed here: `tests/test_concurrency_queue_lint.py` imports `scripts/concurrency_queue_lint.py`,
which does not exist on `main` — the module is missing, so that test cannot be collected. It is unrelated to this
change and needs its own decision (restore the script or delete the test).
