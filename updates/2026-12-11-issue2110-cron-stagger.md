# ci(deploy): stagger cron minutes for shared-host deploys (#2110)

## Summary

Staggered cron minutes across 5 GitHub Actions workflows that deploy to the shared host `torontoevent.net` via FTP, to avoid egress throttling from bursty simultaneous deploys on the same runner IP pool.

## Previous Schedule (minute collisions)

| Workflow | Cron Minute(s) | Notes |
|---|---|---|
| `torontoevent-goldmine-tracker.yml` | `15` (3 runs daily) | **Cluster**: all 3 runs shared minute 15 |
| `torontoevent-backtest-and-deploy.yml` | `22` (daily at 6:22 UTC) | — |
| `torontoevent-deploy-riseoftheclaw.yml` | `17`, `47` (every 30 min) | — |
| `torontoevent-rapid-validation.yml` | `57` (every hour) | — |
| `torontoevent-spike-scanner.yml` | `29`, `59` (every 30 min) | — |

**Collision**: Minute `15` was used by 3 goldmine tracker runs daily at 7 UTC, 18 UTC, and 0 UTC. While these run at different hours, sharing the same minute number across workflows on the same runner IP pool risked egress throttling.

## New Schedule (staggered, non-conflicting minutes)

| Workflow | Old Cron Minute(s) | New Cron Minute(s) | Change |
|---|---|---|---|
| `torontoevent-goldmine-tracker.yml` | `15 7 * * *`, `15 18 * * *`, `15 0 * * *` | `3 7 * * *`, `12 18 * * *`, `42 0 * * *` | Minute shifted from `15` to `3`, `12`, `42` |
| `torontoevent-backtest-and-deploy.yml` | `22 6 * * *` | unchanged | — |
| `torontoevent-deploy-riseoftheclaw.yml` | `17/30 * * * *` | unchanged | — |
| `torontoevent-rapid-validation.yml` | `57 * * * *` | unchanged | — |
| `torontoevent-spike-scanner.yml` | `29/30 * * * *` | unchanged | — |

## New Minute Distribution

All cron minutes across the 5 workflows are now distinct and non-adjacent:

- **3** (goldmine tracker — 2 AM EST / 7 UTC)
- **12** (goldmine tracker — 1 PM EST / 18 UTC)
- **22** (backtest and deploy — 6:22 UTC daily)
- **17**, **47** (deploy riseoftheclaw — every 30 min)
- **29**, **59** (spike scanner — every 30 min)
- **42** (goldmine tracker — 7 PM EST / 0 UTC)
- **57** (rapid validation — every hour)

No two workflows share the same minute, and no two minutes are adjacent (difference of 1), eliminating the burst-pattern that triggered egress throttling.

## Verification

- Cron minute expressions verified by re-reading edited YAML lines
- Only the minute field was changed; no other workflow modifications
- Retry logic, `deploy-riseoftheclaw`'s runner choice, and all other workflows left untouched
- All changed files are on branch `fix/issue2110-cron-stagger`

## Files Modified

1. `.github/workflows/torontoevent-goldmine-tracker.yml` — cron minutes shifted from `15` to `3`, `12`, `42`
2. `updates/2026-12-11-issue2110-cron-stagger.md` — this documentation