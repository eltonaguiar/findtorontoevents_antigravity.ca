# GHA fixes — Discord silent mask, ETF commit timeout, Optimize 403

**Date:** 2026-12-04  
**Lane:** theorylab  
**Depends on:** #1387 merged (copy-trader visibility + actionlint)

## What was broken

| Workflow | Symptom | Evidence |
|----------|---------|----------|
| Discord Bot Persistent | `timeout … \|\| true` hid early crashes | hermes + theorylab silent audit |
| ETF Trend Forward Clock | `git-auto-commit-action` timed out 8m ×2 | runs 47220605224, 46988178185 |
| Optimize Score Thresholds | push HTTP 403 ×8 | run 47027143974 |

## What changed

1. **discord-bot.yml** — treat timeout rc 124 / 0 as success; any other rc fails the job; pull/restart emit `::warning` instead of silent `|| true`.
2. **etf-trend-forward-month-end.yml** — replace git-auto-commit-action with `safe_commit_push.sh` (contention-aware).
3. **optimize-score-thresholds.yml** — add `permissions: contents: write`; checkout with `GH_PAT || GITHUB_TOKEN`.

## Verify

- YAML loads; actionlint on PR.
- Workflow_dispatch Discord / Optimize after merge; ETF on next Tue–Sat cron or dispatch.
