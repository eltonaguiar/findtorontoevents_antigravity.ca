# GHA per-workflow coverage ledger

Generated: 2026-12-04T02:25:16.404462+00:00  
Repo: `eltonaguiar/findtorontoevents_antigravity.ca`  
Registered workflows: **415**  
Ledger rows: **415**  
Not yet sampled: **0**

Window: last 30 days per workflow, up to 300 runs.

## Coverage by verdict

| Verdict | Count |
|---|---|
| `green-ish` | 163 |
| `always_green` | 129 |
| `some_failures` | 96 |
| `mostly_cancelled` | 8 |
| `NO_FILE_ON_MAIN` | 7 |
| `mostly_failing` | 6 |
| `NEVER_RAN` | 3 |
| `platform-managed` | 3 |

## Verdict definitions

- `always_green` — sample contained no failure/cancel/timeout.
- `some_failures` — at least one failed run, <50%.
- `mostly_failing` — >=50% of sampled runs failed.
- `mostly_cancelled` — >=35% cancelled (concurrency or supersede churn).
- `NEVER_RAN` — registered, file present, zero runs ever.
- `NO_FILE_ON_MAIN` — marked active but YAML absent from the working tree.
- `platform-managed` — `dynamic/...` workflow owned by GitHub.

## NO_FILE_ON_MAIN (7)

| Workflow | Runs | Last run | Failed steps (most recent) |
|---|---|---|---|
| `db-secret-scan.yml`<br>DB Secret Scan | 1 | 2026-06-05 06:57 | Block hardcoded DB passwords › Scan for hardcoded stocks password |
| `mermaid-test-deploy.yml`<br>Mermaid Test Deploy | 1 | 2026-11-14 18:23 | deploy › Deploy to GH Pages |
| `ops-arm64-fleet-validation.yml`<br>Ops - ARM64 fleet validation | 1 | 2026-11-26 08:23 | — |
| `ops-laptop-ssh-setup.yml`<br>Ops - laptop SSH setup | 2 | 2026-11-26 08:07 | elevate-and-install › Attempt 1 - schtasks highest run level, no password |
| `ops-laptop-ssh-tunnel.yml`<br>Ops - laptop sshd in WSL + reverse tunnel | 1 | 2026-11-26 08:14 | tunnel › Verify |
| `ops-laptop-wsl-addkey.yml`<br>Ops - laptop WSL authorise desktop key | 1 | 2026-11-26 08:15 | — |
| `ops-laptop-wsl-probe.yml`<br>Ops - laptop WSL probe | 1 | 2026-11-26 08:10 | — |

## NEVER_RAN (3)

| Workflow | Runs | Last run | Failed steps (most recent) |
|---|---|---|---|
| `_dynamic-runner-template.yml`<br>Dynamic Runner Template | 0 | never | — |
| `gha-scan-job.yml`<br>GHA scan job (reusable) | 0 | never | — |
| `resolver-step7-apply.yml`<br>Resolver Step 7 — active_picks_sync APPLY | 0 | never | — |

## mostly_failing (6)

| Workflow | Runs | Last run | Failed steps (most recent) |
|---|---|---|---|
| `clear-channel-command.yml`<br>Clear Channel Command | 1 | 2026-11-26 18:26 | clear-channel › Clear Channel |
| `deploy-fte-integrations.yml`<br>Deploy findtorontoevents.ca integrations page | 4 | 2026-11-26 22:45 | deploy › Upload integrations page to findtorontoevents.ca (50webs FTP); deploy › Upload integrations page to findtorontoevents.ca (50webs FTP) |
| `deploy-movies-status-oracle.yml`<br>Deploy MOVIESHOWS3 Status Oracle (one file) | 2 | 2026-12-02 09:17 | deploy › Assert the oracle contract on both hosts |
| `pod-equity-breakout-emit.yml`<br>POD-EQUITY-BREAKOUT emitter | 3 | 2026-11-27 01:41 | emit › Dry run (proves the signal rules still produce rows); emit › Dry run (proves the signal rules still produce rows) |
| `robust-edge-miner.yml`<br>robust-edge-miner | 100 | 2026-12-04 01:21 | mine › Alert if a ROBUST candidate appeared (fail-LOUD = good news, review now); mine › Alert if a ROBUST candidate appeared (fail-LOUD = good news, review now) |
| `sports-smoke-and-e2e.yml`<br>Sports endpoint smoke + Playwright | 200 | 2026-11-15 23:20 | smoke › Install Playwright (chromium only); smoke › Install Playwright (chromium only) |

## mostly_cancelled (8)

| Workflow | Runs | Last run | Failed steps (most recent) |
|---|---|---|---|
| `blacklist-reconciler.yml`<br>Blacklist Reconciler (cross-check vs live systems) | 100 | 2026-12-03 04:32 | — |
| `branch-large-file-dup-guard.yml`<br>Branch Large File Duplicate Guard | 200 | 2026-11-29 06:18 | detect-duplicate-large-blobs › Scan for duplicated large blobs across non-main branches |
| `discord-bot.yml`<br>Discord Bot  Persistent | 200 | 2026-12-04 00:54 | — |
| `operator-review-today.yml`<br>Operator Review — Manual Candidates daily snapshot | 100 | 2026-12-03 07:37 | — |
| `real_2hour_challenge.yml`<br>REAL 2-HOUR CHALLENGE - Live Market Data | 5 | 2026-11-26 08:27 | — |
| `rsi5070-forward-snapshot.yml`<br>rsi5070 Forward-Test Snapshot (Daily) | 100 | 2026-12-03 07:51 | — |
| `stocksunify2-pull.yml`<br>STOCKSUNIFY2 daily-stocks pull | 100 | 2026-12-03 13:24 | — |
| `swarm-pick-review.yml`<br>Swarm Pick Review (resolve + weekly + patterns + tournament promotion) | 100 | 2026-12-03 03:55 | — |

## Appendix — every sampled workflow

| # | Path | State | File | Runs | Window | Last run | Age(h) | Conclusions |
|---|---|---|---|---|---|---|---|---|
| 1 | `.github/workflows/2hour_challenge.yml` | active | present | 100 | 29 | 2026-12-03 12:27 | 13.4 | cancelled=15,success=85 |
| 2 | `.github/workflows/_dynamic-runner-template.yml` | active | present | 0 | 0 | never | — | — |
| 3 | `.github/workflows/ab_analysis.yml` | active | present | 100 | 38 | 2026-12-03 05:29 | 20.4 | success=100 |
| 4 | `.github/workflows/academic-strategies-daily.yml` | active | present | 100 | 37 | 2026-12-03 13:24 | 12.4 | cancelled=28,failure=1,success=71 |
| 5 | `.github/workflows/actions-failure-guardian.yml` | active | present | 300 | 300 | 2026-12-04 01:39 | 0.2 | failure=1,success=299 |
| 6 | `.github/workflows/adaptive-trust-tuner.yml` | active | present | 100 | 63 | 2026-12-04 01:02 | 0.8 | success=100 |
| 7 | `.github/workflows/ai-leaderboard-freshness.yml` | active | present | 100 | 32 | 2026-12-03 04:56 | 20.9 | success=100 |
| 8 | `.github/workflows/ai-leaderboard-refresh.yml` | disabled_manually | present | 6 | 1 | 2026-11-26 08:23 | 185.4 | success=6 |
| 9 | `.github/workflows/ai-model-portfolios-daily.yml` | active | present | 100 | 25 | 2026-12-03 22:57 | 2.9 | success=100 |
| 10 | `.github/workflows/ai-tournament-pipeline.yml` | disabled_manually | present | 56 | 0 | 2026-06-04 13:12 | 4380.6 | cancelled=4,failure=24,success=28 |
| 11 | `.github/workflows/ai-tournament-price-tracker.yml` | active | present | 100 | 33 | 2026-12-03 23:44 | 2.1 | cancelled=7,success=93 |
| 12 | `.github/workflows/algorithm-competition-refresh.yml` | active | present | 9 | 8 | 2026-11-29 10:42 | 111.1 | failure=1,success=8 |
| 13 | `.github/workflows/alpha-engine-daily-picks.yml` | active | present | 100 | 37 | 2026-12-03 22:23 | 3.5 | failure=4,success=96 |
| 14 | `.github/workflows/alpha-engine-etf.yml` | active | present | 200 | 123 | 2026-12-04 01:15 | 0.6 | cancelled=1,failure=1,success=198 |
| 15 | `.github/workflows/alpha-engine-fast.yml` | active | present | 300 | 300 | 2026-12-04 01:33 | 0.3 | cancelled=2,in_progress=1,success=297 |
| 16 | `.github/workflows/alpha-engine-live.yml` | active | present | 300 | 300 | 2026-12-04 01:14 | 0.6 | cancelled=66,failure=3,in_progress=1,success=230 |
| 17 | `.github/workflows/alpha-equity-breakout.yml` | active | present | 100 | 25 | 2026-12-03 22:56 | 2.9 | success=100 |
| 18 | `.github/workflows/alpha-gainer-capture.yml` | active | present | 300 | 300 | 2026-12-04 01:35 | 0.2 | success=300 |
| 19 | `.github/workflows/alpha-quant-stack.yml` | active | present | 300 | 300 | 2026-12-04 01:50 | 0.0 | success=300 |
| 20 | `.github/workflows/alpha-trend-catcher.yml` | active | present | 200 | 183 | 2026-12-04 00:54 | 0.9 | success=200 |
| 21 | `.github/workflows/alpha-verify-predictions.yml` | active | present | 300 | 300 | 2026-12-04 00:55 | 0.9 | cancelled=1,failure=1,success=298 |
| 22 | `.github/workflows/alpha-weekly-validation.yml` | active | present | 32 | 8 | 2026-11-30 06:46 | 91.1 | cancelled=2,success=30 |
| 23 | `.github/workflows/analyst-tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:43 | 0.1 | success=300 |
| 24 | `.github/workflows/anti-overfit-gate.yml` | active | present | 23 | 23 | 2026-12-03 05:50 | 20.0 | cancelled=2,failure=3,success=18 |
| 25 | `.github/workflows/asset-class-freshness-watchdog.yml` | active | present | 100 | 34 | 2026-12-03 13:27 | 12.4 | success=100 |
| 26 | `.github/workflows/asterdex-paper-trading.yml` | active | present | 300 | 300 | 2026-12-04 01:36 | 0.2 | cancelled=3,skipped=2,success=295 |
| 27 | `.github/workflows/audit-dashboard.yml` | active | present | 300 | 300 | 2026-12-04 01:00 | 0.8 | cancelled=60,failure=1,in_progress=1,success=238 |
| 28 | `.github/workflows/audit-drift-telemetry.yml` | active | present | 300 | 300 | 2026-12-04 01:21 | 0.5 | cancelled=6,failure=1,success=293 |
| 29 | `.github/workflows/audit-frontend-manifest.yml` | active | present | 100 | 87 | 2026-12-03 07:48 | 18.0 | cancelled=4,success=96 |
| 30 | `.github/workflows/audit-hourly-update.yml` | active | present | 300 | 300 | 2026-12-04 01:40 | 0.2 | cancelled=1,success=299 |
| 31 | `.github/workflows/audit-impact-tracker.yml` | active | present | 200 | 123 | 2026-12-04 01:19 | 0.5 | failure=2,success=198 |
| 32 | `.github/workflows/audit3-denylist-watchdog.yml` | active | present | 300 | 300 | 2026-12-04 01:22 | 0.5 | success=300 |
| 33 | `.github/workflows/audit3-evidence.yml` | active | present | 7 | 7 | 2026-11-30 05:44 | 92.1 | failure=1,success=6 |
| 34 | `.github/workflows/audit3-health.yml` | active | present | 34 | 34 | 2026-12-03 17:29 | 8.3 | failure=1,success=33 |
| 35 | `.github/workflows/audit3-ledger.yml` | active | present | 96 | 96 | 2026-12-04 01:15 | 0.6 | cancelled=7,failure=1,success=88 |
| 36 | `.github/workflows/auto-retire-daily.yml` | active | present | 100 | 34 | 2026-12-03 09:20 | 16.5 | success=100 |
| 37 | `.github/workflows/auto-shutdown-monitor.yml` | active | present | 100 | 33 | 2026-12-03 08:26 | 17.4 | success=100 |
| 38 | `.github/workflows/automated-reporting.yml` | active | present | 100 | 38 | 2026-12-03 08:15 | 17.6 | success=100 |
| 39 | `.github/workflows/autonomous_trading.yml` | active | present | 200 | 124 | 2026-12-04 01:21 | 0.5 | success=200 |
| 40 | `.github/workflows/baby-strat-forward-paper.yml` | active | present | 300 | 300 | 2026-12-04 01:42 | 0.1 | cancelled=1,in_progress=1,success=298 |
| 41 | `.github/workflows/backfill-features.yml` | active | present | 100 | 33 | 2026-12-03 04:46 | 21.1 | failure=1,success=99 |
| 42 | `.github/workflows/backfill.yml` | active | present | 300 | 300 | 2026-12-04 01:19 | 0.5 | cancelled=1,failure=1,success=298 |
| 43 | `.github/workflows/backtest-and-deploy.yml` | active | present | 200 | 172 | 2026-12-03 20:04 | 5.8 | success=200 |
| 44 | `.github/workflows/backtest-trades-import.yml` | active | present | 16 | 16 | 2026-12-03 05:50 | 20.0 | failure=7,success=9 |
| 45 | `.github/workflows/backup-verify.yml` | active | present | 7 | 6 | 2026-11-26 08:24 | 185.4 | success=7 |
| 46 | `.github/workflows/battle_test.yml` | disabled_manually | present | 100 | 0 | 2026-06-13 01:39 | 4176.2 | success=100 |
| 47 | `.github/workflows/battleground-mass-backtest-part2.yml` | disabled_manually | present | 3 | 2 | 2026-11-26 08:24 | 185.4 | success=3 |
| 48 | `.github/workflows/battleground-mass-backtest.yml` | active | present | 5 | 5 | 2026-11-26 08:24 | 185.4 | success=5 |
| 49 | `.github/workflows/benchmark-comparison.yml` | active | present | 100 | 33 | 2026-12-03 07:37 | 18.2 | success=100 |
| 50 | `.github/workflows/bestiejob-page-qa.yml` | active | present | 13 | 13 | 2026-12-01 12:23 | 61.4 | cancelled=1,success=12 |
| 51 | `.github/workflows/beta-portfolio-refresh.yml` | active | present | 8 | 4 | 2026-12-01 06:34 | 67.3 | success=8 |
| 52 | `.github/workflows/blacklist-reconciler.yml` | active | present | 100 | 34 | 2026-12-03 04:32 | 21.3 | cancelled=78,success=22 |
| 53 | `.github/workflows/bond-agent.yml` | active | present | 100 | 26 | 2026-12-03 14:07 | 11.7 | cancelled=1,success=99 |
| 54 | `.github/workflows/branch-large-file-dup-guard.yml` | active | present | 200 | 145 | 2026-11-29 06:18 | 115.5 | cancelled=197,failure=1,success=2 |
| 55 | `.github/workflows/breakout-arena.yml` | active | present | 300 | 300 | 2026-12-04 01:23 | 0.5 | success=300 |
| 56 | `.github/workflows/bt-backtest-trades-sync.yml` | active | present | 33 | 8 | 2026-11-29 04:29 | 117.4 | success=33 |
| 57 | `.github/workflows/buy-now-analysis.yml` | active | present | 200 | 123 | 2026-12-04 01:19 | 0.5 | cancelled=1,success=199 |
| 58 | `.github/workflows/cftc-cot-refresh.yml` | active | present | 27 | 8 | 2026-11-28 12:37 | 133.2 | success=27 |
| 59 | `.github/workflows/check-streamer-status.yml` | active | present | 300 | 300 | 2026-12-04 01:22 | 0.5 | cancelled=1,success=299 |
| 60 | `.github/workflows/ci-tests.yml` | active | present | 300 | 300 | 2026-12-04 01:46 | 0.1 | cancelled=55,failure=42,in_progress=1,success=202 |
| 61 | `.github/workflows/ci.yml` | active | present | 300 | 300 | 2026-12-04 01:53 | -0.0 | failure=37,success=263 |
| 62 | `.github/workflows/claude-gainer-ml-live.yml` | active | present | 300 | 300 | 2026-12-04 01:41 | 0.2 | success=300 |
| 63 | `.github/workflows/claude-gainer-short-term.yml` | active | present | 300 | 300 | 2026-12-04 01:53 | -0.0 | success=300 |
| 64 | `.github/workflows/claude-gainer-tracker.yml` | active | present | 300 | 218 | 2026-12-04 01:08 | 0.7 | cancelled=1,failure=1,success=298 |
| 65 | `.github/workflows/claudes-test-portfolios.yml` | active | present | 300 | 300 | 2026-12-04 01:55 | -0.1 | cancelled=4,failure=1,in_progress=1,success=294 |
| 66 | `.github/workflows/clean-ledger-v2-rebuild.yml` | active | present | 24 | 24 | 2026-12-04 01:14 | 0.6 | success=24 |
| 67 | `.github/workflows/clear-channel-command.yml` | active | present | 1 | 1 | 2026-11-26 18:26 | 175.4 | failure=1 |
| 68 | `.github/workflows/closed-picks-command.yml` | active | present | 8 | 8 | 2026-11-26 18:26 | 175.4 | cancelled=2,failure=3,success=3 |
| 69 | `.github/workflows/coinglass-scanner.yml` | active | present | 300 | 300 | 2026-12-04 01:48 | 0.0 | success=300 |
| 70 | `.github/workflows/commodities-agent.yml` | active | present | 100 | 46 | 2026-12-03 20:37 | 5.2 | success=100 |
| 71 | `.github/workflows/conflict-marker-check.yml` | active | present | 300 | 300 | 2026-12-04 01:21 | 0.5 | cancelled=8,success=292 |
| 72 | `.github/workflows/consensus-outcome-tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:33 | 0.3 | success=300 |
| 73 | `.github/workflows/contested-pick-checker.yml` | active | present | 300 | 300 | 2026-12-04 01:43 | 0.1 | success=300 |
| 74 | `.github/workflows/continuous-improvement-monitor.yml` | active | present | 300 | 300 | 2026-12-04 00:58 | 0.9 | success=300 |
| 75 | `.github/workflows/conviction-picks.yml` | active | present | 300 | 300 | 2026-12-04 01:56 | -0.1 | cancelled=1,success=299 |
| 76 | `.github/workflows/copy-trader-forward-test.yml` | active | present | 300 | 300 | 2026-12-04 01:50 | 0.0 | cancelled=1,success=299 |
| 77 | `.github/workflows/copy-trader-intelligence.yml` | active | present | 300 | 300 | 2026-12-04 01:57 | -0.1 | cancelled=2,failure=19,in_progress=1,pending=1,success=277 |
| 78 | `.github/workflows/copytrader-tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:20 | 0.5 | cancelled=1,success=299 |
| 79 | `.github/workflows/correlation-monitor.yml` | active | present | 200 | 120 | 2026-12-04 01:21 | 0.5 | success=200 |
| 80 | `.github/workflows/cross-aggregator.yml` | active | present | 300 | 300 | 2026-12-04 01:53 | -0.0 | success=300 |
| 81 | `.github/workflows/cross-db-audit.yml` | active | present | 100 | 33 | 2026-12-03 06:32 | 19.3 | success=100 |
| 82 | `.github/workflows/crypto-intraday-sim.yml` | active | present | 300 | 300 | 2026-12-04 01:53 | -0.0 | cancelled=3,failure=1,success=296 |
| 83 | `.github/workflows/crypto-ml-tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:54 | -0.1 | success=300 |
| 84 | `.github/workflows/crypto-ohlcv-refresh.yml` | active | present | 200 | 181 | 2026-12-04 01:23 | 0.5 | cancelled=1,success=199 |
| 85 | `.github/workflows/crypto-smart-picks.yml` | active | present | 300 | 300 | 2026-12-04 01:20 | 0.5 | success=300 |
| 86 | `.github/workflows/crypto-test-portfolios.yml` | active | present | 200 | 181 | 2026-12-04 01:16 | 0.6 | cancelled=1,success=199 |
| 87 | `.github/workflows/crypto-winner-scan.yml` | active | present | 200 | 127 | 2026-12-04 00:13 | 1.6 | success=200 |
| 88 | `.github/workflows/daily-feed-summary.yml` | active | present | 300 | 300 | 2026-12-04 01:20 | 0.5 | cancelled=1,failure=2,success=297 |
| 89 | `.github/workflows/daily-miracle-scan.yml` | active | present | 100 | 25 | 2026-12-03 23:08 | 2.7 | success=100 |
| 90 | `.github/workflows/daily-picks-snapshot.yml` | active | present | 100 | 29 | 2026-12-03 22:15 | 3.6 | success=100 |
| 91 | `.github/workflows/daily-prices-yf-refresh.yml` | active | present | 19 | 19 | 2026-12-03 08:45 | 17.1 | success=19 |
| 92 | `.github/workflows/daily-scrutiny-engine.yml` | active | present | 100 | 32 | 2026-12-03 07:50 | 18.0 | cancelled=1,success=99 |
| 93 | `.github/workflows/daily-stock-refresh.yml` | active | present | 100 | 47 | 2026-12-03 22:44 | 3.1 | success=100 |
| 94 | `.github/workflows/daily-top-picks-filter.yml` | active | present | 200 | 182 | 2026-12-04 01:13 | 0.6 | cancelled=4,success=196 |
| 95 | `.github/workflows/daily_runs.yml` | active | present | 100 | 32 | 2026-12-04 01:00 | 0.8 | failure=1,success=99 |
| 96 | `.github/workflows/darwin-evolution.yml` | active | present | 300 | 300 | 2026-12-04 01:55 | -0.1 | cancelled=1,in_progress=1,success=298 |
| 97 | `.github/workflows/dashboard-pick-trader.yml` | active | present | 300 | 300 | 2026-12-04 01:51 | -0.0 | cancelled=4,success=296 |
| 98 | `.github/workflows/data-pipeline-test.yml` | active | present | 200 | 124 | 2026-12-04 00:55 | 0.9 | cancelled=1,failure=1,success=198 |
| 99 | `.github/workflows/db-backup-email.yml` | active | present | 100 | 32 | 2026-12-03 04:45 | 21.1 | cancelled=1,success=99 |
| 100 | `.github/workflows/db-credentials-test.yml` | active | present | 5 | 5 | 2026-11-26 05:45 | 188.1 | success=5 |
| 101 | `.github/workflows/db-freshness-guardian.yml` | active | present | 300 | 300 | 2026-12-04 01:35 | 0.2 | cancelled=1,success=299 |
| 102 | `.github/workflows/db-password-leak-guard.yml` | active | present | 300 | 300 | 2026-12-04 01:21 | 0.5 | cancelled=8,success=292 |
| 103 | `.github/workflows/db-secret-scan.yml` | disabled_manually | missing_file | 1 | 0 | 2026-06-05 06:57 | 4362.9 | failure=1 |
| 104 | `.github/workflows/db-sync-bidirectional.yml` | active | present | 100 | 33 | 2026-12-03 08:51 | 17.0 | cancelled=2,success=98 |
| 105 | `.github/workflows/db-sync-to-mirror.yml` | active | present | 100 | 43 | 2026-12-03 07:13 | 18.6 | cancelled=5,failure=15,success=80 |
| 106 | `.github/workflows/deals-refresh.yml` | active | present | 40 | 9 | 2026-12-01 14:46 | 59.1 | success=40 |
| 107 | `.github/workflows/decile-separation-test.yml` | active | present | 100 | 33 | 2026-12-03 07:06 | 18.7 | cancelled=1,success=99 |
| 108 | `.github/workflows/deploy-alpha-dashboard.yml` | active | present | 6 | 5 | 2026-11-26 17:11 | 176.7 | success=6 |
| 109 | `.github/workflows/deploy-battleground-ftp.yml` | active | present | 300 | 300 | 2026-12-04 01:29 | 0.4 | cancelled=3,skipped=5,success=292 |
| 110 | `.github/workflows/deploy-bestiejob-page.yml` | active | present | 5 | 5 | 2026-11-26 08:25 | 185.4 | cancelled=1,success=4 |
| 111 | `.github/workflows/deploy-competition-to-site.yml` | active | present | 300 | 300 | 2026-12-04 01:57 | -0.1 | skipped=3,success=297 |
| 112 | `.github/workflows/deploy-fc-api-env-godaddy.yml` | active | present | 4 | 4 | 2026-11-26 08:25 | 185.4 | success=4 |
| 113 | `.github/workflows/deploy-fc-api-hotfix.yml` | active | present | 4 | 4 | 2026-11-26 08:25 | 185.4 | success=4 |
| 114 | `.github/workflows/deploy-fc-frontend.yml` | active | present | 7 | 5 | 2026-11-26 17:11 | 176.6 | success=7 |
| 115 | `.github/workflows/deploy-findcryptopairs-ftp.yml` | active | present | 300 | 300 | 2026-12-04 01:54 | -0.1 | cancelled=2,success=298 |
| 116 | `.github/workflows/deploy-friendtracker.yml` | active | present | 6 | 5 | 2026-11-26 16:56 | 176.9 | success=6 |
| 117 | `.github/workflows/deploy-fte-events-json.yml` | active | present | 100 | 64 | 2026-12-03 05:12 | 20.6 | cancelled=1,success=99 |
| 118 | `.github/workflows/deploy-fte-index.yml` | active | present | 100 | 66 | 2026-12-03 05:12 | 20.6 | cancelled=4,success=96 |
| 119 | `.github/workflows/deploy-fte-integrations.yml` | active | present | 4 | 4 | 2026-11-26 22:45 | 171.1 | failure=2,success=2 |
| 120 | `.github/workflows/deploy-movies-status-oracle.yml` | active | present | 2 | 2 | 2026-12-02 09:17 | 40.6 | failure=1,success=1 |
| 121 | `.github/workflows/deploy-movieshows-all.yml` | active | present | 200 | 124 | 2026-12-04 01:28 | 0.4 | failure=4,success=196 |
| 122 | `.github/workflows/deploy-movieshows2.yml` | active | present | 2 | 2 | 2026-11-26 08:03 | 185.8 | success=2 |
| 123 | `.github/workflows/deploy-movieshows3-hotfix.yml` | active | present | 8 | 8 | 2026-11-26 07:45 | 186.1 | success=8 |
| 124 | `.github/workflows/deploy-riseoftheclaw.yml` | active | present | 300 | 300 | 2026-12-04 01:57 | -0.1 | cancelled=2,failure=23,success=275 |
| 125 | `.github/workflows/deploy-vetted-picks.yml` | active | present | 200 | 181 | 2026-12-04 01:21 | 0.5 | cancelled=1,success=199 |
| 126 | `.github/workflows/discord-bot.yml` | active | present | 200 | 191 | 2026-12-04 00:54 | 0.9 | cancelled=79,failure=1,in_progress=1,pending=1,success=118 |
| 127 | `.github/workflows/discord-heartbeat.yml` | active | present | 200 | 184 | 2026-12-04 00:59 | 0.9 | cancelled=1,success=199 |
| 128 | `.github/workflows/discord-token-selftest.yml` | active | present | 6 | 4 | 2026-11-26 08:25 | 185.4 | success=6 |
| 129 | `.github/workflows/discord_status.yml` | active | present | 300 | 300 | 2026-12-04 01:50 | 0.0 | cancelled=2,success=298 |
| 130 | `.github/workflows/dna-mutation-cycle.yml` | active | present | 100 | 33 | 2026-12-03 05:23 | 20.4 | failure=1,success=99 |
| 131 | `.github/workflows/dna_strategy_pipeline.yml` | active | present | 200 | 133 | 2026-12-04 01:16 | 0.6 | cancelled=68,failure=18,success=114 |
| 132 | `.github/workflows/dxy-state-update.yml` | active | present | 100 | 25 | 2026-12-03 13:57 | 11.9 | cancelled=2,success=98 |
| 133 | `.github/workflows/dynamic-alpha-engine.yml` | active | present | 300 | 300 | 2026-12-04 01:14 | 0.6 | cancelled=36,success=264 |
| 134 | `.github/workflows/dynamic-universe.yml` | active | present | 300 | 300 | 2026-12-04 01:01 | 0.8 | cancelled=5,failure=1,success=294 |
| 135 | `.github/workflows/edge-decay-check.yml` | active | present | 100 | 24 | 2026-12-03 07:24 | 18.4 | success=100 |
| 136 | `.github/workflows/edge-stability-daily.yml` | active | present | 100 | 28 | 2026-12-04 01:40 | 0.2 | success=100 |
| 137 | `.github/workflows/edge-stability-refresh.yml` | active | present | 100 | 38 | 2026-12-04 00:15 | 1.6 | cancelled=17,failure=4,success=79 |
| 138 | `.github/workflows/ema-retracement-scan.yml` | active | present | 300 | 300 | 2026-12-04 01:54 | -0.1 | cancelled=1,failure=1,success=298 |
| 139 | `.github/workflows/enhanced-ml-crypto.yml` | active | present | 300 | 300 | 2026-12-04 01:20 | 0.5 | cancelled=1,failure=1,success=298 |
| 140 | `.github/workflows/equities-agent.yml` | active | present | 100 | 49 | 2026-12-03 21:20 | 4.5 | cancelled=1,success=99 |
| 141 | `.github/workflows/etf-agent.yml` | active | present | 100 | 27 | 2026-12-03 14:35 | 11.2 | cancelled=2,failure=1,success=97 |
| 142 | `.github/workflows/etf-bond-scanner.yml` | active | present | 100 | 47 | 2026-12-03 14:41 | 11.1 | cancelled=1,success=99 |
| 143 | `.github/workflows/etf-trend-forward-month-end.yml` | active | present | 10 | 10 | 2026-12-03 22:45 | 3.1 | cancelled=1,failure=2,success=7 |
| 144 | `.github/workflows/fast-stocks-competition.yml` | disabled_manually | present | 3 | 3 | 2026-11-26 18:26 | 175.4 | failure=1,success=2 |
| 145 | `.github/workflows/fc-crypto-pro.yml` | active | present | 300 | 300 | 2026-12-04 01:23 | 0.5 | cancelled=2,failure=1,success=297 |
| 146 | `.github/workflows/feature-signals-hourly.yml` | active | present | 100 | 94 | 2026-12-04 01:15 | 0.6 | success=100 |
| 147 | `.github/workflows/feature-stability-check.yml` | active | present | 33 | 9 | 2026-11-30 06:46 | 91.1 | cancelled=2,failure=1,success=30 |
| 148 | `.github/workflows/feed-health.yml` | active | present | 300 | 300 | 2026-12-04 01:51 | -0.0 | cancelled=1,success=299 |
| 149 | `.github/workflows/fetch-movies-v3.yml` | active | present | 100 | 33 | 2026-12-03 07:24 | 18.4 | cancelled=3,failure=1,success=96 |
| 150 | `.github/workflows/fetch-movies.yml` | active | present | 100 | 4 | 2026-11-26 07:43 | 186.1 | cancelled=2,failure=1,success=97 |
| 151 | `.github/workflows/fix-battleground.yml` | active | present | 11 | 8 | 2026-11-27 00:08 | 169.7 | failure=1,success=10 |
| 152 | `.github/workflows/fix-ghost-cards.yml` | active | present | 5 | 5 | 2026-11-26 08:26 | 185.4 | cancelled=1,success=4 |
| 153 | `.github/workflows/forex-agent.yml` | active | present | 95 | 63 | 2026-12-04 01:15 | 0.6 | cancelled=2,failure=1,success=92 |
| 154 | `.github/workflows/forex-smart-picks.yml` | active | present | 100 | 61 | 2026-12-03 14:21 | 11.5 | success=100 |
| 155 | `.github/workflows/forward-benchmark-ledger.yml` | active | present | 22 | 22 | 2026-12-03 08:56 | 16.9 | success=22 |
| 156 | `.github/workflows/forward-ledger-sync.yml` | active | present | 8 | 8 | 2026-12-03 05:46 | 20.1 | success=8 |
| 157 | `.github/workflows/forward-observations-ingest.yml` | active | present | 48 | 48 | 2026-12-04 01:20 | 0.5 | success=48 |
| 158 | `.github/workflows/forward-signal-scanner.yml` | active | present | 300 | 300 | 2026-12-04 01:21 | 0.5 | cancelled=3,failure=1,success=296 |
| 159 | `.github/workflows/forward-test-new-strategies.yml` | active | present | 100 | 97 | 2026-12-04 01:21 | 0.5 | cancelled=2,success=98 |
| 160 | `.github/workflows/forward-tracking-v2.yml` | active | present | 300 | 300 | 2026-12-04 01:42 | 0.1 | cancelled=3,success=297 |
| 161 | `.github/workflows/forward_test.yml` | active | present | 200 | 119 | 2026-12-04 01:20 | 0.5 | cancelled=1,success=199 |
| 162 | `.github/workflows/fred-macro-refresh.yml` | active | present | 200 | 122 | 2026-12-04 01:25 | 0.4 | success=200 |
| 163 | `.github/workflows/funding-rate-collector.yml` | active | present | 100 | 35 | 2026-12-04 01:21 | 0.5 | cancelled=1,failure=1,success=98 |
| 164 | `.github/workflows/futures-agent.yml` | active | present | 100 | 52 | 2026-12-03 23:00 | 2.8 | cancelled=1,success=99 |
| 165 | `.github/workflows/fx-cost-overlap.yml` | active | present | 45 | 45 | 2026-12-03 16:02 | 9.8 | cancelled=1,success=44 |
| 166 | `.github/workflows/gainer-predictor.yml` | active | present | 300 | 300 | 2026-12-04 01:47 | 0.1 | success=300 |
| 167 | `.github/workflows/gate-config-emit.yml` | active | present | 100 | 40 | 2026-12-03 05:11 | 20.7 | failure=6,success=94 |
| 168 | `.github/workflows/genome-daily-pipeline.yml` | active | present | 300 | 246 | 2026-12-04 00:52 | 1.0 | cancelled=2,failure=1,success=297 |
| 169 | `.github/workflows/genome-evolution.yml` | active | present | 32 | 9 | 2026-11-29 06:49 | 115.0 | cancelled=1,failure=1,success=30 |
| 170 | `.github/workflows/gha-failure-digest.yml` | active | present | 96 | 96 | 2026-12-04 01:20 | 0.5 | failure=1,success=95 |
| 171 | `.github/workflows/gha-health-audit.yml` | active | present | 111 | 111 | 2026-12-04 01:20 | 0.5 | cancelled=2,success=109 |
| 172 | `.github/workflows/gha-quality-framework.yml` | active | present | 34 | 34 | 2026-12-04 01:01 | 0.8 | failure=3,success=31 |
| 173 | `.github/workflows/gha-queue-audit.yml` | active | present | 112 | 112 | 2026-12-04 01:04 | 0.8 | cancelled=1,success=111 |
| 174 | `.github/workflows/gha-scan-job.yml` | active | present | 0 | 0 | never | — | — |
| 175 | `.github/workflows/gha-stale-workflows-audit.yml` | active | present | 100 | 34 | 2026-12-03 05:23 | 20.4 | failure=1,success=99 |
| 176 | `.github/workflows/gha-summary-report.yml` | active | present | 200 | 121 | 2026-12-04 01:22 | 0.5 | success=200 |
| 177 | `.github/workflows/gha-workflow-audit.yml` | active | present | 3 | 3 | 2026-12-03 06:39 | 19.2 | success=3 |
| 178 | `.github/workflows/ghcopilot-paper-monitor.yml` | active | present | 300 | 300 | 2026-12-04 01:40 | 0.2 | failure=3,success=297 |
| 179 | `.github/workflows/goldmine-tracker.yml` | active | present | 100 | 92 | 2026-12-04 01:19 | 0.5 | success=100 |
| 180 | `.github/workflows/growth-stock-screener-daily.yml` | active | present | 100 | 25 | 2026-12-03 14:41 | 11.2 | cancelled=1,success=99 |
| 181 | `.github/workflows/guard-ops-workflows.yml` | active | present | 27 | 27 | 2026-12-02 18:06 | 31.7 | cancelled=3,success=24 |
| 182 | `.github/workflows/h004-backtest.yml` | active | present | 31 | 7 | 2026-11-30 06:35 | 91.3 | success=31 |
| 183 | `.github/workflows/h103-forward-logger.yml` | active | present | 13 | 8 | 2026-12-01 14:34 | 59.3 | cancelled=3,failure=2,success=8 |
| 184 | `.github/workflows/hc-parity.yml` | active | present | 8 | 8 | 2026-11-30 15:57 | 81.9 | success=8 |
| 185 | `.github/workflows/hierarchical-bayes.yml` | active | present | 100 | 34 | 2026-12-03 02:39 | 23.2 | cancelled=1,success=99 |
| 186 | `.github/workflows/hindsight-learner.yml` | active | present | 300 | 300 | 2026-12-04 01:37 | 0.2 | cancelled=2,failure=1,success=297 |
| 187 | `.github/workflows/hoffman-tracker.yml` | active | present | 200 | 124 | 2026-12-04 01:01 | 0.8 | failure=1,success=199 |
| 188 | `.github/workflows/honest-kill-switch.yml` | active | present | 100 | 64 | 2026-12-04 01:22 | 0.5 | cancelled=1,failure=1,success=98 |
| 189 | `.github/workflows/hourly-master-picks.yml` | active | present | 300 | 300 | 2026-12-04 01:54 | -0.1 | cancelled=1,success=299 |
| 190 | `.github/workflows/hub-sync.yml` | active | present | 300 | 300 | 2026-12-04 01:33 | 0.3 | cancelled=2,success=298 |
| 191 | `.github/workflows/hyro-bridge-regen.yml` | active | present | 100 | 32 | 2026-12-03 05:39 | 20.2 | success=100 |
| 192 | `.github/workflows/hyro-daily.yml` | active | present | 100 | 33 | 2026-12-03 13:11 | 12.7 | success=100 |
| 193 | `.github/workflows/incidents-enhancements-nightly.yml` | active | present | 100 | 39 | 2026-12-03 04:57 | 20.9 | cancelled=4,success=96 |
| 194 | `.github/workflows/incubator-pipeline.yml` | active | present | 100 | 33 | 2026-12-03 07:06 | 18.7 | cancelled=3,failure=1,success=96 |
| 195 | `.github/workflows/incubator-strategies.yml` | active | present | 300 | 300 | 2026-12-04 01:23 | 0.5 | cancelled=2,failure=1,success=297 |
| 196 | `.github/workflows/index-creator-content.yml` | active | present | 100 | 32 | 2026-12-03 03:56 | 21.9 | cancelled=1,success=99 |
| 197 | `.github/workflows/insider-trades-refresh.yml` | active | present | 29 | 9 | 2026-11-30 12:10 | 85.7 | cancelled=1,failure=1,success=27 |
| 198 | `.github/workflows/kalshi-snapshot.yml` | active | present | 67 | 67 | 2026-12-04 01:13 | 0.6 | cancelled=6,failure=1,success=60 |
| 199 | `.github/workflows/kimi-feb172026-live.yml` | active | present | 300 | 300 | 2026-12-04 01:19 | 0.5 | cancelled=3,success=297 |
| 200 | `.github/workflows/kimi-fetch-movies.yml` | active | present | 100 | 5 | 2026-11-26 07:40 | 186.2 | cancelled=1,failure=3,success=96 |
| 201 | `.github/workflows/kimi-goldmine-collector.yml` | active | present | 300 | 300 | 2026-12-04 00:56 | 0.9 | cancelled=1,success=299 |
| 202 | `.github/workflows/live-monitor-refresh.yml` | active | present | 300 | 300 | 2026-12-04 01:53 | -0.0 | cancelled=1,success=299 |
| 203 | `.github/workflows/live_spike_trading.yml` | active | present | 300 | 300 | 2026-12-04 01:20 | 0.5 | failure=1,success=299 |
| 204 | `.github/workflows/live_tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:41 | 0.2 | cancelled=2,success=298 |
| 205 | `.github/workflows/live_trading.yml` | active | present | 200 | 119 | 2026-12-04 00:29 | 1.3 | cancelled=1,success=199 |
| 206 | `.github/workflows/live_trading_canada.yml` | active | present | 200 | 118 | 2026-12-04 01:01 | 0.8 | cancelled=1,success=199 |
| 207 | `.github/workflows/low-score-tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:37 | 0.2 | cancelled=2,success=298 |
| 208 | `.github/workflows/luxalgo-signals.yml` | active | present | 300 | 300 | 2026-12-04 01:51 | -0.0 | cancelled=3,success=297 |
| 209 | `.github/workflows/macd-rsi-m048-shadow-daily.yml` | active | present | 100 | 33 | 2026-12-03 23:27 | 2.4 | success=100 |
| 210 | `.github/workflows/market_beating.yml` | active | present | 300 | 267 | 2026-12-04 01:22 | 0.5 | cancelled=2,failure=53,success=245 |
| 211 | `.github/workflows/masking-policy-lint.yml` | active | present | 300 | 300 | 2026-12-04 01:21 | 0.5 | cancelled=9,failure=6,success=285 |
| 212 | `.github/workflows/master-automation-scheduler.yml` | active | present | 300 | 300 | 2026-12-04 01:36 | 0.2 | cancelled=11,success=289 |
| 213 | `.github/workflows/master-picks-health.yml` | active | present | 200 | 184 | 2026-12-04 01:23 | 0.5 | cancelled=1,success=199 |
| 214 | `.github/workflows/mega-mutation-tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:50 | -0.0 | cancelled=4,success=296 |
| 215 | `.github/workflows/meme-scanner-v2.yml` | active | present | 300 | 300 | 2026-12-04 01:56 | -0.1 | cancelled=5,success=295 |
| 216 | `.github/workflows/meme-scanner.yml` | active | present | 300 | 300 | 2026-12-04 00:43 | 1.1 | cancelled=1,success=299 |
| 217 | `.github/workflows/mercury2-retrain.yml` | active | present | 33 | 9 | 2026-11-29 02:38 | 119.2 | cancelled=1,success=32 |
| 218 | `.github/workflows/mercury2-scan.yml` | active | present | 300 | 300 | 2026-12-04 01:54 | -0.1 | cancelled=1,success=299 |
| 219 | `.github/workflows/mermaid-test-deploy.yml` | disabled_manually | missing_file | 1 | 1 | 2026-11-14 18:23 | 463.4 | failure=1 |
| 220 | `.github/workflows/meta-strategy.yml` | active | present | 300 | 300 | 2026-12-04 01:39 | 0.2 | cancelled=5,success=295 |
| 221 | `.github/workflows/mirror-site.yml` | active | present | 100 | 81 | 2026-12-04 01:14 | 0.6 | cancelled=9,failure=19,success=72 |
| 222 | `.github/workflows/missed-opportunity-scan.yml` | active | present | 300 | 300 | 2026-12-04 01:40 | 0.2 | cancelled=2,success=298 |
| 223 | `.github/workflows/ml-battleground-f.yml` | active | present | 300 | 300 | 2026-12-04 01:47 | 0.0 | cancelled=5,success=295 |
| 224 | `.github/workflows/ml-battleground-retrain.yml` | active | present | 100 | 32 | 2026-12-03 04:38 | 21.2 | cancelled=1,success=99 |
| 225 | `.github/workflows/ml-feedback-loop.yml` | active | present | 200 | 122 | 2026-12-04 01:06 | 0.7 | cancelled=1,success=199 |
| 226 | `.github/workflows/ml-feedback-retrain.yml` | active | present | 100 | 63 | 2026-12-04 01:01 | 0.8 | cancelled=1,success=99 |
| 227 | `.github/workflows/ml-forward-test.yml` | active | present | 200 | 182 | 2026-12-04 01:23 | 0.5 | cancelled=1,success=199 |
| 228 | `.github/workflows/ml-gatekeeper-train-ab.yml` | active | present | 100 | 33 | 2026-12-03 19:44 | 6.1 | cancelled=2,success=98 |
| 229 | `.github/workflows/ml-health-monitor.yml` | active | present | 200 | 125 | 2026-12-04 01:15 | 0.6 | cancelled=1,success=199 |
| 230 | `.github/workflows/ml-model-autotraining.yml` | active | present | 200 | 121 | 2026-12-04 01:19 | 0.5 | cancelled=1,success=199 |
| 231 | `.github/workflows/ml-monthly-retrain.yml` | active | present | 10 | 4 | 2026-12-01 04:57 | 68.9 | cancelled=1,success=9 |
| 232 | `.github/workflows/ml-staleness-watchdog.yml` | active | present | 100 | 37 | 2026-12-03 13:45 | 12.1 | success=100 |
| 233 | `.github/workflows/ml-strategy-reviver.yml` | active | present | 300 | 300 | 2026-12-04 00:51 | 1.0 | cancelled=2,success=298 |
| 234 | `.github/workflows/model-picks-emission.yml` | active | present | 24 | 24 | 2026-12-04 01:41 | 0.1 | success=24 |
| 235 | `.github/workflows/momentum-catcher.yml` | active | present | 300 | 300 | 2026-12-04 01:52 | -0.0 | success=300 |
| 236 | `.github/workflows/momentum-scanner.yml` | active | present | 200 | 182 | 2026-12-04 01:21 | 0.5 | cancelled=3,success=197 |
| 237 | `.github/workflows/momentum-tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:56 | -0.1 | cancelled=1,success=299 |
| 238 | `.github/workflows/money-ready-registry-gate.yml` | active | present | 300 | 300 | 2026-12-02 11:59 | 37.9 | cancelled=8,success=292 |
| 239 | `.github/workflows/money-ready-snapshot.yml` | active | present | 100 | 33 | 2026-12-03 07:07 | 18.7 | success=100 |
| 240 | `.github/workflows/monthly-calibrator-refit.yml` | active | present | 10 | 4 | 2026-12-01 07:48 | 66.0 | success=10 |
| 241 | `.github/workflows/monthly-tournament.yml` | active | present | 10 | 4 | 2026-12-01 07:07 | 66.7 | cancelled=1,success=9 |
| 242 | `.github/workflows/multi-asset-scanner.yml` | active | present | 300 | 300 | 2026-12-04 01:53 | -0.1 | cancelled=2,success=298 |
| 243 | `.github/workflows/mutation-analysis-report.yml` | active | present | 31 | 7 | 2026-11-30 06:37 | 91.2 | success=31 |
| 244 | `.github/workflows/mutation-lab.yml` | active | present | 300 | 239 | 2026-12-04 01:19 | 0.5 | success=300 |
| 245 | `.github/workflows/mutation-lifecycle-runner.yml` | active | present | 100 | 32 | 2026-12-03 05:26 | 20.4 | cancelled=1,success=99 |
| 246 | `.github/workflows/mysql-stale-picks-resolver.yml` | active | present | 100 | 32 | 2026-12-03 04:38 | 21.2 | cancelled=1,success=99 |
| 247 | `.github/workflows/mysql-trading-sync.yml` | active | present | 300 | 300 | 2026-12-04 01:58 | -0.1 | cancelled=2,success=298 |
| 248 | `.github/workflows/mysql_dedup_fix.yml` | active | present | 5 | 5 | 2026-11-26 08:26 | 185.4 | success=5 |
| 249 | `.github/workflows/news-video-healthcheck.yml` | active | present | 60 | 14 | 2026-12-03 15:18 | 10.5 | cancelled=1,success=59 |
| 250 | `.github/workflows/no-stale-db-passwords.yml` | active | present | 300 | 300 | 2026-12-04 01:21 | 0.5 | cancelled=26,success=274 |
| 251 | `.github/workflows/non-crypto-ab-test.yml` | active | present | 100 | 90 | 2026-12-04 01:37 | 0.2 | cancelled=2,success=98 |
| 252 | `.github/workflows/now-scanner.yml` | active | present | 300 | 300 | 2026-12-04 01:51 | -0.0 | success=300 |
| 253 | `.github/workflows/obi-snapshot.yml` | active | present | 300 | 300 | 2026-12-04 01:52 | -0.0 | cancelled=1,success=299 |
| 254 | `.github/workflows/operator-review-today.yml` | active | present | 100 | 34 | 2026-12-03 07:37 | 18.2 | cancelled=78,success=22 |
| 255 | `.github/workflows/ops-arm64-fleet-validation.yml` | active | missing_file | 1 | 1 | 2026-11-26 08:23 | 185.4 | success=1 |
| 256 | `.github/workflows/ops-ftp-docroot-probe.yml` | active | present | 2 | 2 | 2026-11-26 09:37 | 184.2 | success=2 |
| 257 | `.github/workflows/ops-ftp-docroot-test.yml` | active | present | 1 | 1 | 2026-11-26 19:21 | 174.5 | success=1 |
| 258 | `.github/workflows/ops-ftp-locate.yml` | active | present | 2 | 2 | 2026-11-26 09:46 | 184.1 | success=2 |
| 259 | `.github/workflows/ops-ftp-matrix.yml` | active | present | 1 | 1 | 2026-11-26 09:39 | 184.2 | success=1 |
| 260 | `.github/workflows/ops-ftp-names.yml` | active | present | 1 | 1 | 2026-11-26 19:28 | 174.4 | success=1 |
| 261 | `.github/workflows/ops-ftp-php-test.yml` | active | present | 2 | 2 | 2026-11-26 19:24 | 174.4 | success=2 |
| 262 | `.github/workflows/ops-htaccess-audit.yml` | active | present | 1 | 1 | 2026-11-26 19:31 | 174.3 | success=1 |
| 263 | `.github/workflows/ops-laptop-ssh-setup.yml` | active | missing_file | 2 | 2 | 2026-11-26 08:07 | 185.7 | failure=1,success=1 |
| 264 | `.github/workflows/ops-laptop-ssh-tunnel.yml` | active | missing_file | 1 | 1 | 2026-11-26 08:14 | 185.6 | failure=1 |
| 265 | `.github/workflows/ops-laptop-wsl-addkey.yml` | active | missing_file | 1 | 1 | 2026-11-26 08:15 | 185.6 | success=1 |
| 266 | `.github/workflows/ops-laptop-wsl-probe.yml` | active | missing_file | 1 | 1 | 2026-11-26 08:10 | 185.7 | success=1 |
| 267 | `.github/workflows/ops-log-audit.yml` | active | present | 300 | 300 | 2026-12-04 01:52 | -0.0 | failure=2,success=298 |
| 268 | `.github/workflows/optimize-score-thresholds.yml` | active | present | 100 | 33 | 2026-12-03 03:22 | 22.5 | failure=1,success=99 |
| 269 | `.github/workflows/outcome-resolver.yml` | active | present | 300 | 300 | 2026-12-04 01:54 | -0.1 | cancelled=3,failure=1,success=296 |
| 270 | `.github/workflows/overnight-mutations.yml` | active | present | 30 | 7 | 2026-11-28 02:56 | 142.9 | cancelled=1,success=29 |
| 271 | `.github/workflows/paper-pilot-daily.yml` | active | present | 100 | 34 | 2026-12-03 13:43 | 12.1 | success=100 |
| 272 | `.github/workflows/parquet-ingest.yml` | active | present | 200 | 182 | 2026-12-04 01:19 | 0.5 | cancelled=1,success=199 |
| 273 | `.github/workflows/pead-shadow-collector.yml` | active | present | 35 | 20 | 2026-12-03 22:20 | 3.5 | failure=1,success=34 |
| 274 | `.github/workflows/peer-claim-verification.yml` | active | present | 16 | 16 | 2026-11-30 06:46 | 91.1 | cancelled=1,success=15 |
| 275 | `.github/workflows/penny-skyrocket-runner.yml` | active | present | 100 | 25 | 2026-12-03 14:45 | 11.1 | cancelled=1,startup_failure=1,success=98 |
| 276 | `.github/workflows/penny-stock-picks.yml` | active | present | 100 | 25 | 2026-12-03 12:29 | 13.3 | cancelled=1,success=99 |
| 277 | `.github/workflows/php52-compat-lint.yml` | active | present | 9 | 9 | 2026-11-26 08:00 | 185.8 | success=9 |
| 278 | `.github/workflows/php52-gate.yml` | active | present | 16 | 16 | 2026-12-01 12:23 | 61.4 | success=16 |
| 279 | `.github/workflows/pick-data-quality-gate.yml` | active | present | 100 | 33 | 2026-12-03 13:33 | 12.3 | cancelled=1,success=99 |
| 280 | `.github/workflows/pick-flow-snapshot-fast.yml` | disabled_manually | present | 9 | 1 | 2026-11-26 08:27 | 185.4 | success=9 |
| 281 | `.github/workflows/pick-funnel-nightly.yml` | active | present | 100 | 32 | 2026-12-03 04:47 | 21.0 | success=100 |
| 282 | `.github/workflows/pick-monitor-30min.yml` | active | present | 300 | 300 | 2026-12-04 01:15 | 0.6 | cancelled=2,success=298 |
| 283 | `.github/workflows/picks-now-live-pnl.yml` | active | present | 300 | 300 | 2026-12-04 01:41 | 0.2 | cancelled=3,failure=3,success=294 |
| 284 | `.github/workflows/picks-now-refresh.yml` | active | present | 100 | 92 | 2026-12-03 18:40 | 7.2 | cancelled=7,failure=1,success=92 |
| 285 | `.github/workflows/picks_dispatch.yml` | active | present | 200 | 118 | 2026-12-04 01:15 | 0.6 | cancelled=1,success=199 |
| 286 | `.github/workflows/poc-picks-checkpoint.yml` | active | present | 5 | 3 | 2026-11-26 08:27 | 185.4 | success=5 |
| 287 | `.github/workflows/pod-emission-audit.yml` | active | present | 30 | 30 | 2026-12-03 15:21 | 10.5 | failure=4,success=26 |
| 288 | `.github/workflows/pod-equity-breakout-emit.yml` | active | present | 3 | 3 | 2026-11-27 01:41 | 168.2 | failure=2,success=1 |
| 289 | `.github/workflows/pod-h201-forward-clock.yml` | active | present | 14 | 14 | 2026-12-03 22:28 | 3.4 | failure=4,success=10 |
| 290 | `.github/workflows/polymarket-signals.yml` | active | present | 300 | 300 | 2026-12-04 01:50 | -0.0 | success=300 |
| 291 | `.github/workflows/populate-alpha-macro-daily.yml` | active | present | 100 | 33 | 2026-12-03 21:15 | 4.6 | success=100 |
| 292 | `.github/workflows/portfolio-tracker.yml` | active | present | 207 | 207 | 2026-12-04 01:35 | 0.3 | cancelled=10,success=197 |
| 293 | `.github/workflows/portfolio-trackers.yml` | active | present | 300 | 300 | 2026-12-04 01:55 | -0.1 | cancelled=1,failure=1,success=298 |
| 294 | `.github/workflows/pre-spike-scan.yml` | active | present | 100 | 69 | 2026-12-03 14:37 | 11.2 | success=100 |
| 295 | `.github/workflows/prediction-market-agents.yml` | active | present | 300 | 300 | 2026-12-04 01:01 | 0.8 | cancelled=1,success=299 |
| 296 | `.github/workflows/prediction-quality-tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:50 | -0.0 | cancelled=3,success=297 |
| 297 | `.github/workflows/proven-strategies-scanner.yml` | active | present | 300 | 300 | 2026-12-04 01:23 | 0.5 | cancelled=2,success=298 |
| 298 | `.github/workflows/provenance-verify.yml` | active | present | 300 | 300 | 2026-12-04 01:57 | -0.1 | cancelled=8,success=292 |
| 299 | `.github/workflows/prune-strategy-performance.yml` | active | present | 100 | 33 | 2026-12-03 03:23 | 22.4 | cancelled=1,success=99 |
| 300 | `.github/workflows/qa-market-validation.yml` | active | present | 300 | 300 | 2026-12-04 01:37 | 0.2 | cancelled=13,failure=58,success=229 |
| 301 | `.github/workflows/quan-engine-live.yml` | active | present | 300 | 300 | 2026-12-04 01:54 | -0.1 | success=300 |
| 302 | `.github/workflows/quant-auditor-deep-nightly.yml` | active | present | 100 | 32 | 2026-12-03 07:01 | 18.8 | success=100 |
| 303 | `.github/workflows/quant-auditor-fast-pr.yml` | active | present | 100 | 65 | 2026-12-01 11:47 | 62.0 | cancelled=4,success=96 |
| 304 | `.github/workflows/quick-guess-ml.yml` | active | present | 300 | 300 | 2026-12-04 01:37 | 0.2 | cancelled=3,success=297 |
| 305 | `.github/workflows/rapid-validation-CLAUDECODE_Feb152026.yml` | active | present | 200 | 181 | 2026-12-04 01:10 | 0.7 | cancelled=2,success=198 |
| 306 | `.github/workflows/real_2hour_challenge.yml` | active | present | 5 | 5 | 2026-11-26 08:27 | 185.4 | cancelled=2,success=3 |
| 307 | `.github/workflows/realtime-challenge.yml` | active | present | 300 | 300 | 2026-12-04 02:11 | -0.4 | success=300 |
| 308 | `.github/workflows/recommended-portfolio.yml` | active | present | 300 | 300 | 2026-12-04 01:52 | -0.0 | cancelled=1,success=299 |
| 309 | `.github/workflows/refresh-creator-updates.yml` | active | present | 100 | 34 | 2026-12-03 02:52 | 23.0 | cancelled=3,success=97 |
| 310 | `.github/workflows/refresh-top-movies.yml` | active | present | 200 | 122 | 2026-12-04 01:21 | 0.5 | cancelled=1,success=199 |
| 311 | `.github/workflows/regime-detector.yml` | active | present | 100 | 29 | 2026-12-03 20:39 | 5.2 | cancelled=1,success=99 |
| 312 | `.github/workflows/regime-terminal.yml` | active | present | 300 | 300 | 2026-12-04 01:51 | -0.0 | failure=4,success=296 |
| 313 | `.github/workflows/research-orchestrator.yml` | active | present | 31 | 8 | 2026-11-28 06:35 | 139.2 | success=31 |
| 314 | `.github/workflows/resolver-step5-6-backfill.yml` | active | present | 1 | 1 | 2026-11-26 02:13 | 191.6 | success=1 |
| 315 | `.github/workflows/resolver-step7-apply.yml` | active | present | 0 | 0 | never | — | — |
| 316 | `.github/workflows/riseoftheclaw-weekly-backtest.yml` | active | present | 31 | 7 | 2026-11-29 03:41 | 118.2 | cancelled=1,success=30 |
| 317 | `.github/workflows/robust-edge-miner.yml` | active | present | 100 | 44 | 2026-12-04 01:21 | 0.5 | failure=53,success=47 |
| 318 | `.github/workflows/rsi5070-forward-snapshot.yml` | active | present | 100 | 33 | 2026-12-03 07:51 | 18.0 | cancelled=78,success=22 |
| 319 | `.github/workflows/runner-smoke-test-linux.yml` | active | present | 8 | 8 | 2026-11-26 22:56 | 170.9 | cancelled=1,success=7 |
| 320 | `.github/workflows/runner-smoke-test.yml` | active | present | 25 | 25 | 2026-11-26 20:47 | 173.1 | cancelled=1,failure=6,success=18 |
| 321 | `.github/workflows/schema-drift-audit.yml` | active | present | 100 | 34 | 2026-12-03 03:50 | 22.0 | failure=1,success=99 |
| 322 | `.github/workflows/schema-drift-watchdog.yml` | active | present | 100 | 39 | 2026-12-03 09:56 | 15.9 | success=100 |
| 323 | `.github/workflows/scrape-events.yml` | active | present | 100 | 62 | 2026-12-03 05:05 | 20.8 | cancelled=1,success=99 |
| 324 | `.github/workflows/sec-edgar-fetch.yml` | active | present | 100 | 29 | 2026-12-03 13:10 | 12.7 | cancelled=1,success=99 |
| 325 | `.github/workflows/secret-rotation-reminder.yml` | active | present | 11 | 5 | 2026-12-01 09:23 | 64.4 | failure=1,success=10 |
| 326 | `.github/workflows/secret-scan.yml` | active | present | 300 | 300 | 2026-12-04 02:15 | -0.4 | cancelled=19,in_progress=1,success=280 |
| 327 | `.github/workflows/self_optimizing_trading.yml` | active | present | 200 | 125 | 2026-12-04 01:01 | 0.8 | cancelled=1,failure=1,success=198 |
| 328 | `.github/workflows/send-accountability-reminders.yml` | active | present | 300 | 300 | 2026-12-04 01:40 | 0.2 | cancelled=2,failure=2,success=296 |
| 329 | `.github/workflows/sidecar-status-update.yml` | active | present | 200 | 179 | 2026-12-04 01:19 | 0.5 | cancelled=1,success=199 |
| 330 | `.github/workflows/sign-coherence-gate.yml` | active | present | 100 | 31 | 2026-12-03 04:46 | 21.1 | cancelled=33,failure=38,success=29 |
| 331 | `.github/workflows/signal-engine.yml` | active | present | 300 | 300 | 2026-12-04 01:51 | -0.0 | success=300 |
| 332 | `.github/workflows/signal-integrator.yml` | active | present | 300 | 300 | 2026-12-04 01:41 | 0.2 | cancelled=1,success=299 |
| 333 | `.github/workflows/signal-quality-monitor.yml` | active | present | 300 | 300 | 2026-12-04 01:36 | 0.2 | cancelled=1,success=299 |
| 334 | `.github/workflows/signal-recorder.yml` | active | present | 300 | 300 | 2026-12-04 01:50 | -0.0 | cancelled=4,in_progress=1,success=295 |
| 335 | `.github/workflows/signal_tracking.yml` | active | present | 300 | 266 | 2026-12-04 01:20 | 0.5 | cancelled=2,failure=54,success=244 |
| 336 | `.github/workflows/simulation-picks-resolver.yml` | active | present | 29 | 7 | 2026-11-28 23:32 | 122.3 | success=29 |
| 337 | `.github/workflows/skyrocket-detector.yml` | active | present | 300 | 300 | 2026-12-04 01:33 | 0.3 | cancelled=1,success=299 |
| 338 | `.github/workflows/sleeve-daily.yml` | active | present | 19 | 19 | 2026-12-03 22:26 | 3.4 | success=19 |
| 339 | `.github/workflows/smart-money-tracker.yml` | active | present | 100 | 29 | 2026-12-03 11:11 | 14.7 | cancelled=3,success=97 |
| 340 | `.github/workflows/smart-picks-tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:40 | 0.2 | cancelled=2,success=298 |
| 341 | `.github/workflows/social-prediction-tracker.yml` | active | present | 300 | 300 | 2026-12-04 01:23 | 0.5 | cancelled=2,success=298 |
| 342 | `.github/workflows/social_investigation.yml` | active | present | 100 | 33 | 2026-12-03 12:43 | 13.1 | cancelled=1,success=99 |
| 343 | `.github/workflows/specialized-scanners.yml` | active | present | 200 | 182 | 2026-12-04 01:47 | 0.0 | cancelled=1,success=199 |
| 344 | `.github/workflows/spike-scanner.yml` | active | present | 300 | 300 | 2026-12-04 01:15 | 0.6 | cancelled=2,success=298 |
| 345 | `.github/workflows/sports-betting-refresh.yml` | disabled_manually | present | 100 | 62 | 2026-11-16 00:20 | 433.5 | success=100 |
| 346 | `.github/workflows/sports-data-snapshots.yml` | disabled_manually | present | 300 | 300 | 2026-11-16 00:31 | 433.3 | success=300 |
| 347 | `.github/workflows/sports-forensics-weekly.yml` | disabled_manually | present | 23 | 1 | 2026-11-09 06:45 | 595.1 | success=23 |
| 348 | `.github/workflows/sports-prediction-market-sync.yml` | disabled_manually | present | 100 | 24 | 2026-11-15 20:08 | 437.7 | success=100 |
| 349 | `.github/workflows/sports-smoke-and-e2e.yml` | disabled_manually | present | 200 | 191 | 2026-11-15 23:20 | 434.5 | cancelled=3,failure=177,success=20 |
| 350 | `.github/workflows/spy-data-refresh.yml` | active | present | 100 | 32 | 2026-12-03 07:03 | 18.8 | success=100 |
| 351 | `.github/workflows/stale-branch-cleanup.yml` | active | present | 10 | 10 | 2026-11-30 06:52 | 91.0 | success=10 |
| 352 | `.github/workflows/statistical_validation.yml` | active | present | 100 | 33 | 2026-12-04 01:14 | 0.6 | cancelled=1,success=99 |
| 353 | `.github/workflows/stock-picks-writer.yml` | active | present | 10 | 10 | 2026-12-03 13:41 | 12.1 | success=10 |
| 354 | `.github/workflows/stocks-daily-stocksunify.yml` | active | present | 100 | 25 | 2026-12-03 21:40 | 4.2 | success=100 |
| 355 | `.github/workflows/stocks-daily.yml` | active | present | 100 | 25 | 2026-12-03 21:46 | 4.1 | cancelled=1,success=99 |
| 356 | `.github/workflows/stocksunify2-pull.yml` | active | present | 100 | 34 | 2026-12-03 13:24 | 12.4 | cancelled=77,success=23 |
| 357 | `.github/workflows/strategy-forward-tester.yml` | active | present | 300 | 300 | 2026-12-04 01:22 | 0.5 | cancelled=1,success=299 |
| 358 | `.github/workflows/strategy-funnel-hourly.yml` | active | present | 300 | 300 | 2026-12-04 01:45 | 0.1 | cancelled=1,success=299 |
| 359 | `.github/workflows/strategy-health-monitor.yml` | active | present | 200 | 182 | 2026-12-04 01:19 | 0.5 | cancelled=1,success=199 |
| 360 | `.github/workflows/strategy-health-report.yml` | active | present | 100 | 33 | 2026-12-03 08:56 | 16.9 | cancelled=1,success=99 |
| 361 | `.github/workflows/strategy-hub-db-publish.yml` | active | present | 1 | 1 | 2026-12-04 01:42 | 0.1 | success=1 |
| 362 | `.github/workflows/strategy-perf-by-class-rebuild.yml` | active | present | 100 | 33 | 2026-12-03 13:32 | 12.3 | cancelled=2,success=98 |
| 363 | `.github/workflows/strategy-performance-no-regression.yml` | active | present | 1 | 0 | 2026-05-27 20:09 | 4565.7 | success=1 |
| 364 | `.github/workflows/strategy-tribunal.yml` | active | present | 27 | 7 | 2026-11-27 14:57 | 154.9 | success=27 |
| 365 | `.github/workflows/sustained-gainer-scan.yml` | active | present | 300 | 300 | 2026-12-04 01:57 | -0.1 | success=300 |
| 366 | `.github/workflows/swarm-janitor.yml` | active | present | 100 | 32 | 2026-12-03 04:25 | 21.4 | success=100 |
| 367 | `.github/workflows/swarm-pick-review.yml` | active | present | 100 | 33 | 2026-12-03 03:55 | 21.9 | cancelled=50,success=50 |
| 368 | `.github/workflows/swarm-sync-v2.yml` | active | present | 300 | 300 | 2026-12-04 01:51 | -0.0 | success=300 |
| 369 | `.github/workflows/swing_screener_daily.yml` | active | present | 100 | 25 | 2026-12-03 14:24 | 11.4 | success=100 |
| 370 | `.github/workflows/system-health-check.yml` | active | present | 300 | 300 | 2026-12-04 01:20 | 0.5 | cancelled=1,success=299 |
| 371 | `.github/workflows/taste-profile-scan.yml` | active | present | 31 | 7 | 2026-11-29 03:44 | 118.1 | cancelled=1,success=30 |
| 372 | `.github/workflows/test-fast.yml` | active | present | 5 | 5 | 2026-11-26 08:28 | 185.4 | cancelled=1,success=4 |
| 373 | `.github/workflows/test-portfolios.yml` | active | present | 300 | 300 | 2026-12-04 01:38 | 0.2 | cancelled=2,success=298 |
| 374 | `.github/workflows/top-gainers-scan.yml` | active | present | 300 | 300 | 2026-12-03 19:39 | 6.2 | cancelled=1,success=299 |
| 375 | `.github/workflows/torontoevent-algorithm-refresh.yml` | active | present | 8 | 7 | 2026-11-29 11:00 | 110.8 | cancelled=1,success=7 |
| 376 | `.github/workflows/torontoevent-backtest-and-deploy.yml` | active | present | 300 | 300 | 2026-12-04 02:14 | -0.4 | cancelled=1,failure=1,success=298 |
| 377 | `.github/workflows/torontoevent-deploy-competition.yml` | active | present | 300 | 300 | 2026-12-04 01:41 | 0.1 | cancelled=3,skipped=3,success=294 |
| 378 | `.github/workflows/torontoevent-deploy-live-monitor.yml` | active | present | 7 | 5 | 2026-11-26 16:58 | 176.9 | cancelled=1,success=6 |
| 379 | `.github/workflows/torontoevent-deploy-riseoftheclaw.yml` | active | present | 300 | 300 | 2026-12-04 02:14 | -0.4 | cancelled=13,success=287 |
| 380 | `.github/workflows/torontoevent-goldmine-tracker.yml` | active | present | 100 | 92 | 2026-12-04 01:02 | 0.8 | cancelled=1,success=99 |
| 381 | `.github/workflows/torontoevent-rapid-validation.yml` | active | present | 300 | 300 | 2026-12-04 02:00 | -0.2 | cancelled=1,success=299 |
| 382 | `.github/workflows/torontoevent-spike-scanner.yml` | active | present | 300 | 300 | 2026-12-04 02:11 | -0.3 | success=300 |
| 383 | `.github/workflows/track-quick-picks.yml` | active | present | 100 | 29 | 2026-12-03 23:59 | 1.9 | cancelled=1,success=99 |
| 384 | `.github/workflows/traditional-test-portfolios.yml` | active | present | 100 | 90 | 2026-12-04 01:54 | -0.1 | cancelled=1,success=99 |
| 385 | `.github/workflows/tribunal-runtime-gate.yml` | active | present | 300 | 300 | 2026-12-04 02:15 | -0.4 | cancelled=12,success=288 |
| 386 | `.github/workflows/tv-paper-tpsl-watchdog.yml` | active | present | 300 | 300 | 2026-12-04 02:08 | -0.3 | success=300 |
| 387 | `.github/workflows/tv-strategy-scanner.yml` | active | present | 200 | 182 | 2026-12-04 01:14 | 0.6 | cancelled=1,success=199 |
| 388 | `.github/workflows/ueps-pick-runner.yml` | active | present | 200 | 182 | 2026-12-04 01:21 | 0.5 | cancelled=3,success=197 |
| 389 | `.github/workflows/ueps_smoke_tests.yml` | active | present | 15 | 10 | 2026-12-04 00:35 | 1.2 | cancelled=1,success=14 |
| 390 | `.github/workflows/universe-expander.yml` | active | present | 200 | 182 | 2026-12-04 01:14 | 0.6 | cancelled=1,success=199 |
| 391 | `.github/workflows/update-creator-news.yml` | active | present | 300 | 300 | 2026-12-04 01:19 | 0.5 | cancelled=2,failure=1,success=297 |
| 392 | `.github/workflows/validate-hf-asset-class.yml` | active | present | 100 | 32 | 2026-12-03 06:56 | 18.9 | success=100 |
| 393 | `.github/workflows/validation-gates.yml` | active | present | 63 | 63 | 2026-12-03 17:13 | 8.6 | cancelled=7,failure=29,success=27 |
| 394 | `.github/workflows/value_resolver_quarterly.yml` | active | present | 5 | 3 | 2026-11-26 08:29 | 185.4 | success=5 |
| 395 | `.github/workflows/value_screener_weekly.yml` | active | present | 32 | 8 | 2026-11-30 06:49 | 91.0 | cancelled=2,success=30 |
| 396 | `.github/workflows/verification-tests.yml` | active | present | 92 | 92 | 2026-12-04 01:13 | 0.6 | cancelled=11,failure=7,success=74 |
| 397 | `.github/workflows/verified-pilot-daily.yml` | active | present | 30 | 30 | 2026-12-03 07:07 | 18.7 | cancelled=3,failure=5,success=22 |
| 398 | `.github/workflows/volatile-alt-scanner.yml` | active | present | 300 | 300 | 2026-12-04 01:41 | 0.2 | failure=1,success=299 |
| 399 | `.github/workflows/walk-forward-backtest.yml` | active | present | 32 | 8 | 2026-11-29 08:20 | 113.5 | cancelled=1,failure=1,success=30 |
| 400 | `.github/workflows/walkforward-gate.yml` | active | present | 300 | 206 | 2026-12-02 12:50 | 37.0 | cancelled=21,success=279 |
| 401 | `.github/workflows/weekly-filter.yml` | active | present | 33 | 8 | 2026-11-30 06:31 | 91.3 | cancelled=2,success=31 |
| 402 | `.github/workflows/weekly-scorecard.yml` | active | present | 5 | 5 | 2026-11-30 06:39 | 91.2 | failure=1,success=4 |
| 403 | `.github/workflows/weekly-stock-simulation.yml` | active | present | 30 | 6 | 2026-11-29 06:57 | 114.9 | success=30 |
| 404 | `.github/workflows/weekly-strategy-scorecard.yml` | active | present | 30 | 6 | 2026-11-29 00:39 | 121.2 | success=30 |
| 405 | `.github/workflows/weekly_score_quartile_spread.yml` | active | present | 7 | 7 | 2026-11-30 14:52 | 83.0 | success=7 |
| 406 | `.github/workflows/what-worked-insights.yml` | active | present | 200 | 180 | 2026-12-04 01:22 | 0.5 | cancelled=2,success=198 |
| 407 | `.github/workflows/winner-pattern-scanner.yml` | active | present | 300 | 300 | 2026-12-04 01:56 | -0.1 | cancelled=1,success=299 |
| 408 | `.github/workflows/won-pnl-contradiction-backfill.yml` | active | present | 4 | 4 | 2026-11-26 06:16 | 187.6 | failure=1,success=3 |
| 409 | `.github/workflows/workflow-lint.yml` | active | present | 19 | 19 | 2026-12-04 02:15 | -0.4 | cancelled=1,failure=6,success=12 |
| 410 | `.github/workflows/worldclass-intelligence.yml` | active | present | 100 | 28 | 2026-12-03 11:34 | 14.3 | cancelled=2,success=98 |
| 411 | `.github/workflows/worldclass-pipeline.yml` | active | present | 100 | 31 | 2026-12-03 20:47 | 5.0 | cancelled=1,success=99 |
| 412 | `.github/workflows/wsl-runner-manager.yml` | active | present | 1 | 1 | 2026-11-26 07:15 | 186.6 | success=1 |
| 413 | `dynamic/copilot-swe-agent/copilot` | active | platform_managed | 0 | 0 | never | — | — |
| 414 | `dynamic/dependabot/update-graph` | active | platform_managed | 0 | 0 | never | — | — |
| 415 | `dynamic/pages/pages-build-deployment` | active | platform_managed | 0 | 0 | never | — | — |
