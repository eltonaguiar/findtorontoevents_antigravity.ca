# GHA per-workflow coverage ledger

Generated: 2026-12-18T22:44:47.055761+00:00  
Repo: `eltonaguiar/findtorontoevents_antigravity.ca`  
Registered workflows: **445**  
Ledger rows: **76**  
Not yet sampled: **369**

Window: last 30 days per workflow, up to 300 runs.

## Coverage by verdict

| Verdict | Count |
|---|---|
| `some_failures` | 66 |
| `always_green` | 6 |
| `green-ish` | 3 |
| `NEVER_RAN` | 1 |

## Verdict definitions

- `always_green` — sample contained no failure/cancel/timeout.
- `some_failures` — at least one failed run, <50%.
- `mostly_failing` — >=50% of sampled runs failed.
- `mostly_cancelled` — >=35% cancelled (concurrency or supersede churn).
- `NEVER_RAN` — registered, file present, zero runs ever.
- `NO_FILE_ON_MAIN` — marked active but YAML absent from the working tree.
- `platform-managed` — `dynamic/...` workflow owned by GitHub.

## NEVER_RAN (1)

| Workflow | Runs | Last run | Failed steps (most recent) |
|---|---|---|---|
| `_schedule-fields.yml`<br>_schedule-fields (reusable) | 0 | never | — |

## Appendix — every sampled workflow

| # | Path | State | File | Runs | Window | Last run | Age(h) | Conclusions |
|---|---|---|---|---|---|---|---|---|
| 1 | `.github/workflows/2hour_challenge.yml` | active | present | 100 | 21 | 2026-12-18 12:17 | 10.3 | cancelled=1,failure=4,success=95 |
| 2 | `.github/workflows/_schedule-fields.yml` | active | present | 0 | 0 | never | — | — |
| 3 | `.github/workflows/ab_analysis.yml` | active | present | 100 | 49 | 2026-12-18 05:20 | 17.2 | failure=2,success=98 |
| 4 | `.github/workflows/academic-strategies-daily.yml` | active | present | 100 | 35 | 2026-12-18 13:15 | 9.3 | failure=2,success=98 |
| 5 | `.github/workflows/actions-failure-guardian.yml` | active | present | 300 | 300 | 2026-12-18 22:21 | 0.2 | failure=6,success=294 |
| 6 | `.github/workflows/adaptive-trust-tuner.yml` | active | present | 100 | 63 | 2026-12-18 12:21 | 10.2 | cancelled=1,success=99 |
| 7 | `.github/workflows/ai-leaderboard-freshness.yml` | active | present | 100 | 35 | 2026-12-18 04:52 | 17.7 | failure=2,success=98 |
| 8 | `.github/workflows/ai-leaderboard-refresh.yml` | disabled_manually | present | 6 | 1 | 2026-11-26 08:23 | 542.2 | success=6 |
| 9 | `.github/workflows/ai-model-portfolios-daily.yml` | active | present | 100 | 28 | 2026-12-17 22:57 | 23.6 | failure=3,success=97 |
| 10 | `.github/workflows/ai-tournament-pipeline.yml` | disabled_manually | present | 29 | 1 | 2026-12-08 16:06 | 246.5 | skipped=1,success=28 |
| 11 | `.github/workflows/ai-tournament-price-tracker.yml` | active | present | 100 | 34 | 2026-12-17 23:43 | 22.8 | failure=2,success=98 |
| 12 | `.github/workflows/algorithm-competition-refresh.yml` | disabled_manually | present | 9 | 6 | 2026-12-06 10:43 | 299.8 | success=9 |
| 13 | `.github/workflows/alpha-engine-daily-picks.yml` | active | present | 100 | 35 | 2026-12-18 22:17 | 0.3 | failure=3,queued=1,success=96 |
| 14 | `.github/workflows/alpha-engine-etf.yml` | active | present | 200 | 124 | 2026-12-18 18:29 | 4.1 | cancelled=2,failure=2,success=196 |
| 15 | `.github/workflows/alpha-engine-fast.yml` | active | present | 300 | 300 | 2026-12-18 22:09 | 0.4 | cancelled=2,failure=18,in_progress=1,pending=1,success=278 |
| 16 | `.github/workflows/alpha-engine-live.yml` | active | present | 300 | 300 | 2026-12-18 22:25 | 0.1 | cancelled=13,failure=25,in_progress=1,success=261 |
| 17 | `.github/workflows/alpha-equity-breakout.yml` | active | present | 100 | 27 | 2026-12-17 22:55 | 23.6 | failure=2,success=98 |
| 18 | `.github/workflows/alpha-gainer-capture.yml` | active | present | 300 | 300 | 2026-12-18 22:12 | 0.4 | cancelled=53,pending=2,success=245 |
| 19 | `.github/workflows/alpha-quant-stack.yml` | active | present | 300 | 300 | 2026-12-18 06:24 | 16.1 | failure=2,success=298 |
| 20 | `.github/workflows/alpha-trend-catcher.yml` | active | present | 200 | 185 | 2026-12-18 20:11 | 2.5 | failure=2,queued=1,success=197 |
| 21 | `.github/workflows/alpha-verify-predictions.yml` | active | present | 300 | 300 | 2026-12-18 22:11 | 0.5 | failure=4,pending=1,queued=1,success=294 |
| 22 | `.github/workflows/alpha-weekly-validation.yml` | active | present | 34 | 8 | 2026-12-14 06:54 | 111.7 | failure=2,success=32 |
| 23 | `.github/workflows/analyst-tracker.yml` | active | present | 300 | 300 | 2026-12-18 20:16 | 2.4 | cancelled=3,failure=8,success=289 |
| 24 | `.github/workflows/anti-overfit-gate.yml` | active | present | 54 | 54 | 2026-12-18 05:43 | 16.9 | cancelled=2,failure=2,success=50 |
| 25 | `.github/workflows/asset-class-freshness-watchdog.yml` | active | present | 100 | 50 | 2026-12-18 13:19 | 9.3 | failure=2,success=98 |
| 26 | `.github/workflows/asterdex-paper-trading.yml` | active | present | 300 | 300 | 2026-12-18 22:15 | 0.4 | failure=3,success=297 |
| 27 | `.github/workflows/audit-dashboard.yml` | active | present | 300 | 240 | 2026-12-18 20:14 | 2.4 | cancelled=10,failure=18,in_progress=1,success=271 |
| 28 | `.github/workflows/audit-drift-telemetry.yml` | active | present | 300 | 300 | 2026-12-18 18:45 | 3.9 | failure=2,success=298 |
| 29 | `.github/workflows/audit-frontend-manifest.yml` | active | present | 200 | 130 | 2026-12-18 17:45 | 4.9 | cancelled=1,failure=2,success=197 |
| 30 | `.github/workflows/audit-hourly-update.yml` | active | present | 300 | 300 | 2026-12-18 22:22 | 0.3 | cancelled=15,failure=5,pending=2,success=278 |
| 31 | `.github/workflows/audit-impact-tracker.yml` | active | present | 200 | 123 | 2026-12-18 18:15 | 4.4 | cancelled=1,failure=3,success=196 |
| 32 | `.github/workflows/audit3-denylist-watchdog.yml` | active | present | 300 | 300 | 2026-12-18 21:49 | 0.8 | failure=2,success=298 |
| 33 | `.github/workflows/audit3-evidence.yml` | active | present | 10 | 10 | 2026-12-14 05:48 | 112.8 | failure=2,success=8 |
| 34 | `.github/workflows/audit3-health.yml` | active | present | 65 | 65 | 2026-12-18 17:24 | 5.2 | failure=2,success=63 |
| 35 | `.github/workflows/audit3-ledger.yml` | active | present | 152 | 152 | 2026-12-18 18:29 | 4.2 | cancelled=2,failure=2,success=148 |
| 36 | `.github/workflows/audit4-page.yml` | active | present | 17 | 17 | 2026-12-15 21:17 | 73.3 | failure=1,success=16 |
| 37 | `.github/workflows/auto-retire-daily.yml` | active | present | 100 | 36 | 2026-12-18 09:12 | 13.4 | failure=2,success=98 |
| 38 | `.github/workflows/auto-shutdown-monitor.yml` | active | present | 100 | 37 | 2026-12-18 08:16 | 14.4 | cancelled=1,failure=8,success=91 |
| 39 | `.github/workflows/automated-reporting.yml` | active | present | 100 | 44 | 2026-12-18 08:44 | 13.9 | cancelled=1,failure=5,success=94 |
| 40 | `.github/workflows/autonomous_trading.yml` | active | present | 200 | 193 | 2026-12-18 20:44 | 1.9 | cancelled=1,failure=5,in_progress=1,success=193 |
| 41 | `.github/workflows/baby-strat-forward-paper.yml` | active | present | 300 | 300 | 2026-12-18 22:28 | 0.2 | cancelled=14,failure=8,pending=1,queued=1,success=276 |
| 42 | `.github/workflows/backfill-features.yml` | active | present | 100 | 34 | 2026-12-18 04:37 | 18.0 | failure=2,success=98 |
| 43 | `.github/workflows/backfill.yml` | active | present | 300 | 300 | 2026-12-18 22:37 | 0.0 | cancelled=15,failure=27,pending=2,success=256 |
| 44 | `.github/workflows/backtest-and-deploy.yml` | active | present | 200 | 188 | 2026-12-18 20:57 | 1.7 | cancelled=1,failure=4,queued=1,success=194 |
| 45 | `.github/workflows/backtest-trades-import.yml` | active | present | 34 | 34 | 2026-12-18 05:11 | 17.4 | failure=10,success=24 |
| 46 | `.github/workflows/backup-verify.yml` | active | present | 10 | 7 | 2026-12-15 06:53 | 87.8 | failure=2,success=8 |
| 47 | `.github/workflows/battleground-mass-backtest-part2.yml` | disabled_manually | present | 3 | 2 | 2026-11-26 08:24 | 542.2 | success=3 |
| 48 | `.github/workflows/battleground-mass-backtest.yml` | disabled_manually | present | 5 | 5 | 2026-11-26 08:24 | 542.2 | success=5 |
| 49 | `.github/workflows/benchmark-comparison.yml` | active | present | 100 | 36 | 2026-12-18 07:29 | 15.2 | failure=2,success=98 |
| 50 | `.github/workflows/bestiejob-page-qa.yml` | active | present | 28 | 28 | 2026-12-15 16:22 | 78.3 | failure=2,success=26 |
| 51 | `.github/workflows/beta-portfolio-refresh.yml` | active | present | 10 | 6 | 2026-12-09 10:44 | 227.9 | failure=2,success=8 |
| 52 | `.github/workflows/blacklist-reconciler.yml` | active | present | 100 | 36 | 2026-12-18 04:23 | 18.3 | failure=3,success=97 |
| 53 | `.github/workflows/bond-agent.yml` | active | present | 100 | 27 | 2026-12-18 14:04 | 8.6 | failure=2,success=98 |
| 54 | `.github/workflows/branch-large-file-dup-guard.yml` | active | present | 100 | 21 | 2026-12-18 17:45 | 4.9 | cancelled=11,failure=3,in_progress=2,success=84 |
| 55 | `.github/workflows/breakout-arena.yml` | active | present | 300 | 300 | 2026-12-18 21:53 | 0.8 | cancelled=13,failure=2,queued=1,success=284 |
| 56 | `.github/workflows/bt-backtest-trades-sync.yml` | active | present | 37 | 10 | 2026-12-13 04:33 | 138.1 | failure=2,success=35 |
| 57 | `.github/workflows/buy-now-analysis.yml` | active | present | 200 | 125 | 2026-12-18 18:35 | 4.1 | failure=5,success=195 |
| 58 | `.github/workflows/cftc-cot-refresh.yml` | active | present | 31 | 10 | 2026-12-12 12:43 | 153.9 | failure=2,success=29 |
| 59 | `.github/workflows/check-streamer-status.yml` | active | present | 300 | 300 | 2026-12-18 20:54 | 1.7 | cancelled=1,failure=24,queued=1,success=274 |
| 60 | `.github/workflows/ci-tests.yml` | active | present | 300 | 300 | 2026-12-18 20:20 | 2.3 | cancelled=12,failure=62,success=226 |
| 61 | `.github/workflows/ci.yml` | active | present | 300 | 300 | 2026-12-18 22:32 | 0.1 | success=300 |
| 62 | `.github/workflows/claude-gainer-ml-live.yml` | active | present | 300 | 300 | 2026-12-18 22:24 | 0.2 | cancelled=3,failure=3,pending=1,success=293 |
| 63 | `.github/workflows/claude-gainer-short-term.yml` | active | present | 300 | 300 | 2026-12-18 20:45 | 1.9 | cancelled=3,failure=5,queued=1,success=291 |
| 64 | `.github/workflows/claude-gainer-tracker.yml` | active | present | 300 | 228 | 2026-12-18 20:10 | 2.5 | cancelled=6,failure=12,queued=1,success=281 |
| 65 | `.github/workflows/claudes-test-portfolios.yml` | active | present | 300 | 300 | 2026-12-18 22:21 | 0.3 | cancelled=43,failure=4,pending=1,queued=1,success=251 |
| 66 | `.github/workflows/clean-ledger-v2-rebuild.yml` | active | present | 85 | 85 | 2026-12-18 18:10 | 4.5 | failure=5,success=80 |
| 67 | `.github/workflows/clear-channel-command.yml` | disabled_manually | present | 5 | 5 | 2026-12-08 22:18 | 240.3 | failure=2,success=3 |
| 68 | `.github/workflows/closed-picks-command.yml` | disabled_manually | present | 8 | 8 | 2026-11-26 18:26 | 532.2 | cancelled=2,failure=3,success=3 |
| 69 | `.github/workflows/coinglass-scanner.yml` | active | present | 300 | 300 | 2026-12-18 22:34 | 0.1 | cancelled=11,failure=12,pending=1,queued=1,success=275 |
| 70 | `.github/workflows/commodities-agent.yml` | active | present | 100 | 49 | 2026-12-18 20:32 | 2.1 | failure=2,queued=1,success=97 |
| 71 | `.github/workflows/conflict-marker-check.yml` | active | present | 300 | 300 | 2026-12-18 22:32 | 0.1 | cancelled=18,success=282 |
| 72 | `.github/workflows/consensus-outcome-tracker.yml` | active | present | 300 | 300 | 2026-12-18 22:36 | 0.0 | cancelled=45,failure=5,pending=1,queued=1,success=248 |
| 73 | `.github/workflows/contested-pick-checker.yml` | active | present | 300 | 300 | 2026-12-18 22:31 | 0.1 | cancelled=16,failure=5,pending=2,success=277 |
| 74 | `.github/workflows/continuous-improvement-monitor.yml` | active | present | 300 | 300 | 2026-12-18 22:12 | 0.4 | cancelled=4,failure=5,queued=1,success=290 |
| 75 | `.github/workflows/conviction-picks.yml` | active | present | 300 | 300 | 2026-12-18 21:54 | 0.7 | cancelled=15,failure=6,queued=1,success=278 |
| 76 | `.github/workflows/copy-trader-forward-test.yml` | active | present | 300 | 300 | 2026-12-18 22:36 | 0.0 | cancelled=17,failure=6,pending=1,queued=1,success=275 |

## Not yet sampled

- `.github/workflows/copy-trader-intelligence.yml`
- `.github/workflows/copytrader-tracker.yml`
- `.github/workflows/correlation-monitor.yml`
- `.github/workflows/cross-aggregator.yml`
- `.github/workflows/cross-db-audit.yml`
- `.github/workflows/crypto-intraday-sim.yml`
- `.github/workflows/crypto-ml-edge.yml`
- `.github/workflows/crypto-ml-tracker.yml`
- `.github/workflows/crypto-ohlcv-refresh.yml`
- `.github/workflows/crypto-smart-picks.yml`
- `.github/workflows/crypto-test-portfolios.yml`
- `.github/workflows/crypto-winner-scan.yml`
- `.github/workflows/daily-feed-summary.yml`
- `.github/workflows/daily-miracle-scan.yml`
- `.github/workflows/daily-picks-snapshot.yml`
- `.github/workflows/daily-prices-yf-refresh.yml`
- `.github/workflows/daily-scrutiny-engine.yml`
- `.github/workflows/daily-top-picks-filter.yml`
- `.github/workflows/daily_runs.yml`
- `.github/workflows/darwin-evolution.yml`
- `.github/workflows/dashboard-pick-trader.yml`
- `.github/workflows/data-pipeline-test.yml`
- `.github/workflows/db-backup-email.yml`
- `.github/workflows/db-credentials-test.yml`
- `.github/workflows/db-freshness-guardian.yml`
- `.github/workflows/db-password-leak-guard.yml`
- `.github/workflows/db-secret-scan.yml`
- `.github/workflows/db-sync-bidirectional.yml`
- `.github/workflows/db-sync-to-mirror.yml`
- `.github/workflows/deals-refresh.yml`
- `.github/workflows/decile-separation-test.yml`
- `.github/workflows/deploy-alpha-dashboard.yml`
- `.github/workflows/deploy-battleground-ftp.yml`
- `.github/workflows/deploy-bestiejob-page.yml`
- `.github/workflows/deploy-competition-to-site.yml`
- `.github/workflows/deploy-fc-api-env-godaddy.yml`
- `.github/workflows/deploy-fc-api-hotfix.yml`
- `.github/workflows/deploy-fc-frontend.yml`
- `.github/workflows/deploy-findcryptopairs-ftp.yml`
- `.github/workflows/deploy-friendtracker.yml`
- `.github/workflows/deploy-fte-events-json.yml`
- `.github/workflows/deploy-fte-index.yml`
- `.github/workflows/deploy-fte-integrations.yml`
- `.github/workflows/deploy-health-watchdog.yml`
- `.github/workflows/deploy-movies-status-oracle.yml`
- `.github/workflows/deploy-movieshows-all.yml`
- `.github/workflows/deploy-movieshows2.yml`
- `.github/workflows/deploy-movieshows3-hotfix.yml`
- `.github/workflows/deploy-penny-backend.yml`
- `.github/workflows/deploy-php-snapshot.yml`
- `.github/workflows/deploy-riseoftheclaw.yml`
- `.github/workflows/deploy-vetted-picks.yml`
- `.github/workflows/discord-bot.yml`
- `.github/workflows/discord-heartbeat.yml`
- `.github/workflows/discord_status.yml`
- `.github/workflows/dispatch-registry-changed.yml`
- `.github/workflows/dna-mutation-cycle.yml`
- `.github/workflows/dna_strategy_pipeline.yml`
- `.github/workflows/dxy-state-update.yml`
- `.github/workflows/dynamic-alpha-engine.yml`
- `.github/workflows/dynamic-universe.yml`
- `.github/workflows/edge-decay-check.yml`
- `.github/workflows/edge-stability-daily.yml`
- `.github/workflows/edge-stability-refresh.yml`
- `.github/workflows/ema-retracement-scan.yml`
- `.github/workflows/enhanced-ml-crypto.yml`
- `.github/workflows/eq-forward-tracker.yml`
- `.github/workflows/equities-agent.yml`
- `.github/workflows/etf-agent.yml`
- `.github/workflows/etf-bond-scanner.yml`
- `.github/workflows/etf-forward-tracker.yml`
- `.github/workflows/etf-trend-forward-month-end.yml`
- `.github/workflows/f821-gate.yml`
- `.github/workflows/fast-stocks-competition.yml`
- `.github/workflows/fc-crypto-pro.yml`
- `.github/workflows/feature-signals-hourly.yml`
- `.github/workflows/feature-stability-check.yml`
- `.github/workflows/feed-health.yml`
- `.github/workflows/fetch-movies-v3.yml`
- `.github/workflows/fetch-movies.yml`
- `.github/workflows/fix-battleground.yml`
- `.github/workflows/fix-ghost-cards.yml`
- `.github/workflows/fix-survival.yml`
- `.github/workflows/forex-agent.yml`
- `.github/workflows/forex-smart-picks.yml`
- `.github/workflows/forward-benchmark-ledger.yml`
- `.github/workflows/forward-ledger-sync.yml`
- `.github/workflows/forward-observations-ingest.yml`
- `.github/workflows/forward-signal-scanner.yml`
- `.github/workflows/forward-test-new-strategies.yml`
- `.github/workflows/forward-tracking-v2.yml`
- `.github/workflows/forward_test.yml`
- `.github/workflows/fred-macro-refresh.yml`
- `.github/workflows/full-site-js-errors.yml`
- `.github/workflows/full-suite-timing.yml`
- `.github/workflows/funding-rate-collector.yml`
- `.github/workflows/futures-agent.yml`
- `.github/workflows/fx-cost-overlap.yml`
- `.github/workflows/gainer-predictor.yml`
- `.github/workflows/gate-config-emit.yml`
- `.github/workflows/genome-daily-pipeline.yml`
- `.github/workflows/genome-evolution.yml`
- `.github/workflows/genome-price-integrity-guard.yml`
- `.github/workflows/gha-failure-digest.yml`
- `.github/workflows/gha-health-audit.yml`
- `.github/workflows/gha-job-census.yml`
- `.github/workflows/gha-log-archive.yml`
- `.github/workflows/gha-quality-framework.yml`
- `.github/workflows/gha-queue-audit.yml`
- `.github/workflows/gha-scan-job.yml`
- `.github/workflows/gha-skipped-run-gate.yml`
- `.github/workflows/gha-stale-workflows-audit.yml`
- `.github/workflows/gha-summary-report.yml`
- `.github/workflows/gha-workflow-audit.yml`
- `.github/workflows/gha-workflow-census.yml`
- `.github/workflows/ghcopilot-paper-monitor.yml`
- `.github/workflows/goldmine-tracker.yml`
- `.github/workflows/growth-stock-screener-daily.yml`
- `.github/workflows/guard-bare-git-add.yml`
- `.github/workflows/guard-ops-workflows.yml`
- `.github/workflows/h004-backtest.yml`
- `.github/workflows/h103-forward-logger.yml`
- `.github/workflows/h323-equity-forward-driver.yml`
- `.github/workflows/hc-parity.yml`
- `.github/workflows/hierarchical-bayes.yml`
- `.github/workflows/hindsight-learner.yml`
- `.github/workflows/hoffman-tracker.yml`
- `.github/workflows/honest-kill-switch.yml`
- `.github/workflows/hourly-master-picks.yml`
- `.github/workflows/hub-sync.yml`
- `.github/workflows/hypothesis-registry-guard.yml`
- `.github/workflows/hyro-bridge-regen.yml`
- `.github/workflows/hyro-daily.yml`
- `.github/workflows/incidents-enhancements-nightly.yml`
- `.github/workflows/incubator-pipeline.yml`
- `.github/workflows/incubator-strategies.yml`
- `.github/workflows/index-creator-content.yml`
- `.github/workflows/insider-trades-refresh.yml`
- `.github/workflows/kalshi-snapshot.yml`
- `.github/workflows/kimi-feb172026-live.yml`
- `.github/workflows/kimi-fetch-movies.yml`
- `.github/workflows/kimi-goldmine-collector.yml`
- `.github/workflows/literal-secret-ratchet.yml`
- `.github/workflows/live-monitor-refresh.yml`
- `.github/workflows/live_spike_trading.yml`
- `.github/workflows/live_tracker.yml`
- `.github/workflows/live_trading.yml`
- `.github/workflows/live_trading_canada.yml`
- `.github/workflows/low-score-tracker.yml`
- `.github/workflows/luxalgo-signals.yml`
- `.github/workflows/macd-rsi-m048-shadow-daily.yml`
- `.github/workflows/market_beating.yml`
- `.github/workflows/masking-policy-lint.yml`
- `.github/workflows/master-automation-scheduler.yml`
- `.github/workflows/master-picks-health.yml`
- `.github/workflows/measure-test-costs.yml`
- `.github/workflows/mega-mutation-tracker.yml`
- `.github/workflows/meme-scanner-v2.yml`
- `.github/workflows/meme-scanner.yml`
- `.github/workflows/mercury2-retrain.yml`
- `.github/workflows/mercury2-scan.yml`
- `.github/workflows/mermaid-test-deploy.yml`
- `.github/workflows/meta-strategy.yml`
- `.github/workflows/mirror-site.yml`
- `.github/workflows/missed-opportunity-scan.yml`
- `.github/workflows/ml-battleground-f.yml`
- `.github/workflows/ml-battleground-retrain.yml`
- `.github/workflows/ml-feedback-loop.yml`
- `.github/workflows/ml-feedback-retrain.yml`
- `.github/workflows/ml-forward-test.yml`
- `.github/workflows/ml-gatekeeper-train-ab.yml`
- `.github/workflows/ml-health-monitor.yml`
- `.github/workflows/ml-model-autotraining.yml`
- `.github/workflows/ml-monthly-retrain.yml`
- `.github/workflows/ml-staleness-watchdog.yml`
- `.github/workflows/ml-strategy-reviver.yml`
- `.github/workflows/model-picks-emission.yml`
- `.github/workflows/momentum-catcher.yml`
- `.github/workflows/momentum-scanner.yml`
- `.github/workflows/momentum-tracker.yml`
- `.github/workflows/money-ready-registry-gate.yml`
- `.github/workflows/money-ready-snapshot.yml`
- `.github/workflows/monthly-calibrator-refit.yml`
- `.github/workflows/monthly-tournament.yml`
- `.github/workflows/multi-asset-scanner.yml`
- `.github/workflows/mutation-analysis-report.yml`
- `.github/workflows/mutation-lab.yml`
- `.github/workflows/mutation-lifecycle-runner.yml`
- `.github/workflows/mysql-stale-picks-resolver.yml`
- `.github/workflows/mysql-trading-sync.yml`
- `.github/workflows/mysql_dedup_fix.yml`
- `.github/workflows/news-video-healthcheck.yml`
- `.github/workflows/no-stale-db-passwords.yml`
- `.github/workflows/non-crypto-ab-test.yml`
- `.github/workflows/now-scanner.yml`
- `.github/workflows/obi-snapshot.yml`
- `.github/workflows/operator-review-today.yml`
- `.github/workflows/ops-arm64-fleet-validation.yml`
- `.github/workflows/ops-db-egress-probe.yml`
- `.github/workflows/ops-ftp-docroot-probe.yml`
- `.github/workflows/ops-ftp-docroot-test.yml`
- `.github/workflows/ops-ftp-locate.yml`
- `.github/workflows/ops-ftp-matrix.yml`
- `.github/workflows/ops-ftp-names.yml`
- `.github/workflows/ops-ftp-php-test.yml`
- `.github/workflows/ops-htaccess-audit.yml`
- `.github/workflows/ops-laptop-ssh-setup.yml`
- `.github/workflows/ops-laptop-ssh-tunnel.yml`
- `.github/workflows/ops-laptop-wsl-addkey.yml`
- `.github/workflows/ops-laptop-wsl-probe.yml`
- `.github/workflows/ops-log-audit.yml`
- `.github/workflows/optimize-score-thresholds.yml`
- `.github/workflows/outcome-resolver.yml`
- `.github/workflows/overnight-mutations.yml`
- `.github/workflows/panel-filename-guard.yml`
- `.github/workflows/paper-pilot-daily.yml`
- `.github/workflows/pead-shadow-collector.yml`
- `.github/workflows/peer-claim-verification.yml`
- `.github/workflows/penny-skyrocket-runner.yml`
- `.github/workflows/penny-stock-picks.yml`
- `.github/workflows/php52-compat-lint.yml`
- `.github/workflows/php52-gate.yml`
- `.github/workflows/pick-data-quality-gate.yml`
- `.github/workflows/pick-flow-snapshot-fast.yml`
- `.github/workflows/pick-funnel-nightly.yml`
- `.github/workflows/pick-monitor-30min.yml`
- `.github/workflows/picks-now-live-pnl.yml`
- `.github/workflows/picks-now-refresh.yml`
- `.github/workflows/picks_dispatch.yml`
- `.github/workflows/poc-picks-checkpoint.yml`
- `.github/workflows/pod-emission-audit.yml`
- `.github/workflows/pod-equity-breakout-emit.yml`
- `.github/workflows/pod-h201-forward-clock.yml`
- `.github/workflows/polymarket-signals.yml`
- `.github/workflows/populate-alpha-macro-daily.yml`
- `.github/workflows/portfolio-tracker.yml`
- `.github/workflows/portfolio-trackers.yml`
- `.github/workflows/pre-spike-scan.yml`
- `.github/workflows/prediction-market-agents.yml`
- `.github/workflows/prediction-quality-tracker.yml`
- `.github/workflows/prereg-denominator-guard.yml`
- `.github/workflows/protected-path-guard.yml`
- `.github/workflows/proven-strategies-scanner.yml`
- `.github/workflows/provenance-verify.yml`
- `.github/workflows/qa-market-validation.yml`
- `.github/workflows/quan-engine-live.yml`
- `.github/workflows/quant-auditor-deep-nightly.yml`
- `.github/workflows/quant-auditor-fast-pr.yml`
- `.github/workflows/queue-probe-max.yml`
- `.github/workflows/queue-probe-single.yml`
- `.github/workflows/queue-reaper-selftest.yml`
- `.github/workflows/quick-guess-ml.yml`
- `.github/workflows/rapid-validation-CLAUDECODE_Feb152026.yml`
- `.github/workflows/real_2hour_challenge.yml`
- `.github/workflows/realtime-challenge.yml`
- `.github/workflows/recommended-portfolio.yml`
- `.github/workflows/refresh-creator-updates.yml`
- `.github/workflows/refresh-top-movies.yml`
- `.github/workflows/regime-detector.yml`
- `.github/workflows/regime-terminal.yml`
- `.github/workflows/research-orchestrator.yml`
- `.github/workflows/resolver-step5-6-backfill.yml`
- `.github/workflows/resolver-step7-apply.yml`
- `.github/workflows/riseoftheclaw-weekly-backtest.yml`
- `.github/workflows/robust-edge-miner.yml`
- `.github/workflows/rsi5070-forward-snapshot.yml`
- `.github/workflows/runner-smoke-test-linux.yml`
- `.github/workflows/runner-smoke-test.yml`
- `.github/workflows/schedule-guard-gate.yml`
- `.github/workflows/schema-drift-audit.yml`
- `.github/workflows/schema-drift-watchdog.yml`
- `.github/workflows/scrape-events.yml`
- `.github/workflows/sec-edgar-fetch.yml`
- `.github/workflows/secret-rotation-check.yml`
- `.github/workflows/secret-rotation-reminder.yml`
- `.github/workflows/secret-scan.yml`
- `.github/workflows/self_optimizing_trading.yml`
- `.github/workflows/send-accountability-reminders.yml`
- `.github/workflows/sidecar-status-update.yml`
- `.github/workflows/sign-coherence-gate.yml`
- `.github/workflows/signal-engine.yml`
- `.github/workflows/signal-integrator.yml`
- `.github/workflows/signal-quality-monitor.yml`
- `.github/workflows/signal-recorder.yml`
- `.github/workflows/signal_tracking.yml`
- `.github/workflows/simulation-picks-resolver.yml`
- `.github/workflows/skyrocket-detector.yml`
- `.github/workflows/sleeve-daily.yml`
- `.github/workflows/smart-money-tracker.yml`
- `.github/workflows/smart-picks-tracker.yml`
- `.github/workflows/social-prediction-tracker.yml`
- `.github/workflows/social_investigation.yml`
- `.github/workflows/specialized-scanners.yml`
- `.github/workflows/spike-scanner.yml`
- `.github/workflows/sports-betting-refresh.yml`
- `.github/workflows/sports-clv-closing-capture.yml`
- `.github/workflows/sports-data-snapshots.yml`
- `.github/workflows/sports-forensics-weekly.yml`
- `.github/workflows/sports-prediction-market-sync.yml`
- `.github/workflows/sports-smoke-and-e2e.yml`
- `.github/workflows/spy-data-refresh.yml`
- `.github/workflows/stale-branch-cleanup.yml`
- `.github/workflows/statistical_validation.yml`
- `.github/workflows/stock-picks-writer.yml`
- `.github/workflows/stocks-daily-stocksunify.yml`
- `.github/workflows/stocks-daily.yml`
- `.github/workflows/stocksunify2-ledger-port.yml`
- `.github/workflows/stocksunify2-pull.yml`
- `.github/workflows/strategy-exploration.yml`
- `.github/workflows/strategy-forward-tester.yml`
- `.github/workflows/strategy-funnel-hourly.yml`
- `.github/workflows/strategy-health-monitor.yml`
- `.github/workflows/strategy-health-report.yml`
- `.github/workflows/strategy-hub-db-publish.yml`
- `.github/workflows/strategy-perf-by-class-rebuild.yml`
- `.github/workflows/strategy-performance-no-regression.yml`
- `.github/workflows/strategy-tribunal.yml`
- `.github/workflows/sustained-gainer-scan.yml`
- `.github/workflows/swarm-janitor.yml`
- `.github/workflows/swarm-pick-review.yml`
- `.github/workflows/swarm-sync-v2.yml`
- `.github/workflows/swing_screener_daily.yml`
- `.github/workflows/system-health-check.yml`
- `.github/workflows/taste-profile-scan.yml`
- `.github/workflows/test-fast.yml`
- `.github/workflows/test-portfolios.yml`
- `.github/workflows/top-gainers-scan.yml`
- `.github/workflows/torontoevent-algorithm-refresh.yml`
- `.github/workflows/torontoevent-backtest-and-deploy.yml`
- `.github/workflows/torontoevent-deploy-competition.yml`
- `.github/workflows/torontoevent-deploy-live-monitor.yml`
- `.github/workflows/torontoevent-deploy-riseoftheclaw.yml`
- `.github/workflows/torontoevent-goldmine-tracker.yml`
- `.github/workflows/torontoevent-rapid-validation.yml`
- `.github/workflows/torontoevent-spike-scanner.yml`
- `.github/workflows/traditional-test-portfolios.yml`
- `.github/workflows/tribunal-runtime-gate.yml`
- `.github/workflows/tv-paper-tpsl-watchdog.yml`
- `.github/workflows/tv-strategy-scanner.yml`
- `.github/workflows/ueps-pick-runner.yml`
- `.github/workflows/ueps_smoke_tests.yml`
- `.github/workflows/universe-expander.yml`
- `.github/workflows/update-creator-news.yml`
- `.github/workflows/validate-hf-asset-class.yml`
- `.github/workflows/validation-gates.yml`
- `.github/workflows/value_resolver_quarterly.yml`
- `.github/workflows/value_screener_weekly.yml`
- `.github/workflows/verification-tests.yml`
- `.github/workflows/verified-pilot-daily.yml`
- `.github/workflows/volatile-alt-scanner.yml`
- `.github/workflows/walk-forward-backtest.yml`
- `.github/workflows/walkforward-gate.yml`
- `.github/workflows/weekly-filter.yml`
- `.github/workflows/weekly-scorecard.yml`
- `.github/workflows/weekly-strategy-scorecard.yml`
- `.github/workflows/weekly_score_quartile_spread.yml`
- `.github/workflows/what-worked-insights.yml`
- `.github/workflows/winner-pattern-scanner.yml`
- `.github/workflows/won-pnl-contradiction-backfill.yml`
- `.github/workflows/workflow-lint.yml`
- `.github/workflows/workflow-pythonpath-guard.yml`
- `.github/workflows/worldclass-intelligence.yml`
- `.github/workflows/worldclass-pipeline.yml`
- `.github/workflows/wsl-runner-manager.yml`
- `.github/workflows/zero-job-run-guard.yml`
- `dynamic/copilot-swe-agent/copilot`
- `dynamic/dependabot/dependabot-updates`
- `dynamic/dependabot/update-graph`
- `dynamic/pages/pages-build-deployment`
