# GitHub Actions expected-cadence audit

- Observed at: `2026-12-02T03:32:25+00:00` (census age 4146s)
- Census: `/tmp/wf_census.tsv`
- Workflows: 411

| state | count |
|---|---|
| disabled | 11 |
| not_scheduled | 61 |
| no_observed_run | 0 |
| late | 1 |
| failed | 0 |
| unexpectedly_skipped | 0 |
| needs_review | 23 |
| healthy | 305 |
| github_managed | 3 |
| orphan_census_record | 7 |

## late (1)

| workflow | reason |
|---|---|
| `meme-scanner-v2.yml` | no run for 17 min against a 10 min cadence (deadline 15 min) |

## orphan_census_record (7)

| workflow | reason |
|---|---|
| `db-secret-scan.yml` | census reports runs, but no YAML exists in the repo - deleted-but-enabled, or a stale census record |
| `mermaid-test-deploy.yml` | census reports runs, but no YAML exists in the repo - deleted-but-enabled, or a stale census record |
| `ops-arm64-fleet-validation.yml` | census reports runs, but no YAML exists in the repo - deleted-but-enabled, or a stale census record |
| `ops-laptop-ssh-setup.yml` | census reports runs, but no YAML exists in the repo - deleted-but-enabled, or a stale census record |
| `ops-laptop-ssh-tunnel.yml` | census reports runs, but no YAML exists in the repo - deleted-but-enabled, or a stale census record |
| `ops-laptop-wsl-addkey.yml` | census reports runs, but no YAML exists in the repo - deleted-but-enabled, or a stale census record |
| `ops-laptop-wsl-probe.yml` | census reports runs, but no YAML exists in the repo - deleted-but-enabled, or a stale census record |

## needs_review (23)

| workflow | reason |
|---|---|
| `alpha-engine-fast.yml` | latest run is 'in_progress', not finished |
| `audit-dashboard.yml` | latest run is 'in_progress', not finished |
| `audit-drift-telemetry.yml` | latest run came from 'push', so cron health is unverified (expected fires every 360 min) |
| `backtest-trades-import.yml` | latest run came from 'workflow_dispatch', so cron health is unverified (expected fires every 1440 min) |
| `backup-verify.yml` | latest run came from 'workflow_dispatch', so cron health is unverified (expected fires every 44640 min) |
| `copy-trader-intelligence.yml` | latest run is 'in_progress', not finished |
| `cross-aggregator.yml` | latest run is 'in_progress', not finished |
| `db-sync-to-mirror.yml` | latest run came from 'workflow_dispatch', so cron health is unverified (expected fires every 1440 min) |
| `deploy-findcryptopairs-ftp.yml` | latest run came from 'workflow_run', so cron health is unverified (expected fires every 360 min) |
| `discord-bot.yml` | latest run is 'in_progress', not finished |
| `etf-bond-scanner.yml` | latest run was cancelled with no cancel-in-progress - correlate against newer runs before treating as a defect |
| `etf-trend-forward-month-end.yml` | latest run was cancelled with no cancel-in-progress - correlate against newer runs before treating as a defect |
| `fetch-movies-v3.yml` | latest run came from 'workflow_dispatch', so cron health is unverified (expected fires every 1440 min) |
| `forward-observations-ingest.yml` | latest run came from 'workflow_dispatch', so cron health is unverified (expected fires every 360 min) |
| `gate-config-emit.yml` | latest run came from 'workflow_dispatch', so cron health is unverified (expected fires every 1440 min) |
| `genome-daily-pipeline.yml` | latest run is 'in_progress', not finished |
| `poc-picks-checkpoint.yml` | cron expression could not be interpreted |
| `provenance-verify.yml` | latest run came from 'push', so cron health is unverified (expected fires every 60 min) |
| `qa-market-validation.yml` | latest run is 'in_progress', not finished |
| `secret-scan.yml` | latest run is 'in_progress', not finished |
| `sign-coherence-gate.yml` | latest run came from 'workflow_dispatch', so cron health is unverified (expected fires every 1440 min) |
| `torontoevent-deploy-riseoftheclaw.yml` | latest run came from 'push', so cron health is unverified (expected fires every 60 min) |
| `value_resolver_quarterly.yml` | cron expression could not be interpreted |
