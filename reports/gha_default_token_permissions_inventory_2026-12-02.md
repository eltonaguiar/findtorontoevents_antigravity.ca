# Workflows inheriting the repository default GITHUB_TOKEN permissions

Inventory for a follow-up least-privilege sweep. **No permissions were changed in this pass.**

- Generated: 2026-12-02 from `origin/main` (branch `fix/gha-static-hardening`).
- Files under `.github/workflows/*.yml`: 401. With a top-level `permissions:` block: 329. **Inheriting the default: 72** (the static review said 74; the count moved with `origin/main` since that review).
- Of those, **27 push to the repo** (`git push` / `safe_push.sh` / `peaceiris/actions-gh-pages`) — these are the priority for the sweep.
- 23 already declare `permissions:` on at least one job (the job block wins over the workflow default, so those are partly scoped already); the table notes where.
- "Inherits default" means: no top-level `permissions:` key, so the effective grant is the repository/org default (unknown statically — confirm it is "Read repository contents" in Settings → Actions → General → Workflow permissions, and that "Allow GitHub Actions to create and approve pull requests" is off).
- `vars.ACTIONS_RUNNER_LABEL` is used for runner routing only and has no bearing on permissions.

## Priority: workflows that push to the repo

| # | Workflow file | `name:` | Triggers | Job-level `permissions:` |
|---|---|---|---|---|
| 1 | `.github/workflows/backfill-features.yml` | Backfill OHLCV Features | schedule, workflow_dispatch | `backfill`=contents:write |
| 2 | `.github/workflows/backfill.yml` | Backfill Missing Audit Trail Sources | schedule, workflow_dispatch | `backfill`=contents:write |
| 3 | `.github/workflows/backtest-and-deploy.yml` | Run Backtests & Deploy Dashboards | schedule, push, workflow_dispatch | `backtest`=contents:write |
| 4 | `.github/workflows/benchmark-comparison.yml` | Benchmark Comparison  Daily | schedule, workflow_dispatch | — |
| 5 | `.github/workflows/breakout-arena.yml` | Breakout Arena  3 Approaches | schedule, workflow_dispatch | `scan-all`=contents:write |
| 6 | `.github/workflows/claude-gainer-tracker.yml` | Claude Code Gainer ML Tracker | schedule, workflow_dispatch | `predict-and-track`=contents:write; `weekly-retrain`=contents:write |
| 7 | `.github/workflows/crypto-ml-tracker.yml` | Crypto Gainer ML Live Tracker | schedule, workflow_dispatch | `predict-and-track`=contents:write |
| 8 | `.github/workflows/deploy-vetted-picks.yml` | Deploy Vetted Master-Picks | workflow_dispatch, schedule | `deploy-vetted-picks`=contents:write |
| 9 | `.github/workflows/enhanced-ml-crypto.yml` | Enhanced ML Crypto Train & Predict | schedule, workflow_dispatch | `enhanced-ml`=contents:write |
| 10 | `.github/workflows/forward-signal-scanner.yml` | Forward Signal Scanner | schedule, workflow_dispatch | `scan`=contents:write |
| 11 | `.github/workflows/funding-rate-collector.yml` | Funding-Rate Archive Collector | schedule, workflow_dispatch | `collect`=contents:write |
| 12 | `.github/workflows/gainer-predictor.yml` | Gainer Predictor Scanner | schedule, workflow_dispatch | `scan`=contents:write |
| 13 | `.github/workflows/gate-config-emit.yml` | Gate Config Emit | push, schedule, workflow_dispatch | `emit`=contents:write |
| 14 | `.github/workflows/genome-evolution.yml` | Strategy Genome Evolution | schedule, workflow_dispatch | — |
| 15 | `.github/workflows/gha-scan-job.yml` | GHA scan job (reusable) | workflow_call | `scan`=contents:write |
| 16 | `.github/workflows/h004-backtest.yml` | H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) | schedule, workflow_dispatch | `h004-backtest`=contents:write |
| 17 | `.github/workflows/kimi-goldmine-collector.yml` | KIMI Goldmine Data Collection | schedule, workflow_dispatch | `collect-and-update`=contents:write |
| 18 | `.github/workflows/meta-strategy.yml` | Meta-Strategy Permutation Engine | schedule, workflow_dispatch | `meta-strategy`=contents:write |
| 19 | `.github/workflows/ml-forward-test.yml` | ML Forward Test 1745 Models | schedule, workflow_dispatch | `forward-test`=contents:write |
| 20 | `.github/workflows/optimize-score-thresholds.yml` | Optimize Score Thresholds | schedule, workflow_dispatch | — |
| 21 | `.github/workflows/overnight-mutations.yml` | Overnight Mutations | workflow_dispatch, schedule | — |
| 22 | `.github/workflows/skyrocket-detector.yml` | Skyrocket Detector  Live Scanner | schedule, workflow_dispatch | `scan`=contents:write |
| 23 | `.github/workflows/spy-data-refresh.yml` | SPY 20d Return Refresh | schedule, workflow_dispatch | `refresh`=contents:write |
| 24 | `.github/workflows/swarm-janitor.yml` | swarm-janitor | schedule, workflow_dispatch | `janitor`=contents:write |
| 25 | `.github/workflows/torontoevent-backtest-and-deploy.yml` | [torontoevent.net] Run Backtests & Deploy Dashboards | schedule, push, workflow_dispatch | `backtest`=contents:write |
| 26 | `.github/workflows/tv-strategy-scanner.yml` | TradingView Strategy Scanner | schedule, workflow_dispatch | `scan`=contents:write |
| 27 | `.github/workflows/weekly-strategy-scorecard.yml` | Weekly Strategy Scorecard | schedule, workflow_dispatch | — |

## Remaining workflows inheriting the default

| # | Workflow file | `name:` | Triggers | Job-level `permissions:` |
|---|---|---|---|---|
| 28 | `.github/workflows/_dynamic-runner-template.yml` | Dynamic Runner Template | workflow_call | — |
| 29 | `.github/workflows/alpha-engine-daily-picks.yml` | Alpha Engine  Daily Picks | schedule, workflow_dispatch | — |
| 30 | `.github/workflows/auto-shutdown-monitor.yml` | Auto-Shutdown Source Monitor | schedule, workflow_dispatch | — |
| 31 | `.github/workflows/backup-verify.yml` | Backup Restore Verification | schedule, workflow_dispatch | `backup-verify`=contents:read,issues:write |
| 32 | `.github/workflows/bt-backtest-trades-sync.yml` | bt_backtest_trades cross-DB sync (DRAFT) | workflow_dispatch, schedule | — |
| 33 | `.github/workflows/cftc-cot-refresh.yml` | CFTC COT Refresh | schedule, workflow_dispatch | — |
| 34 | `.github/workflows/clear-channel-command.yml` | Clear Channel Command | workflow_dispatch | — |
| 35 | `.github/workflows/closed-picks-command.yml` | Closed Picks Command | workflow_dispatch | — |
| 36 | `.github/workflows/conflict-marker-check.yml` | Conflict Marker Check | push, pull_request, workflow_dispatch | — |
| 37 | `.github/workflows/cross-db-audit.yml` | Cross-DB Strategy Consistency Audit | schedule, push, workflow_dispatch | — |
| 38 | `.github/workflows/daily-miracle-scan.yml` | Daily Miracle DayTrades Scan | schedule, workflow_dispatch | — |
| 39 | `.github/workflows/daily-picks-snapshot.yml` | Daily Picks Snapshot  Crypto, Forex & Stocks | schedule, workflow_dispatch | — |
| 40 | `.github/workflows/daily_runs.yml` | Daily Runs | schedule, workflow_dispatch | — |
| 41 | `.github/workflows/deals-refresh.yml` | Deals & Freebies  Verify & Refresh | schedule, workflow_dispatch | — |
| 42 | `.github/workflows/deploy-movieshows-all.yml` | Deploy MOVIESHOWS2 + MOVIESHOWS3 (All 3 Domains) | workflow_dispatch | — |
| 43 | `.github/workflows/deploy-movieshows3-hotfix.yml` | Deploy MOVIESHOWS3 Hotfix | workflow_dispatch | — |
| 44 | `.github/workflows/discord-token-selftest.yml` | Discord Token Selftest | workflow_dispatch | — |
| 45 | `.github/workflows/goldmine-tracker.yml` | Goldmine Tracker - Archive & Maintain | schedule, workflow_dispatch | — |
| 46 | `.github/workflows/hierarchical-bayes.yml` | Hierarchical Bayesian Edge Update | schedule, workflow_dispatch | — |
| 47 | `.github/workflows/hoffman-tracker.yml` | Hoffman IRB Strategy Tracker | schedule, workflow_dispatch | — |
| 48 | `.github/workflows/index-creator-content.yml` | Index All Creator Content | schedule, workflow_dispatch | — |
| 49 | `.github/workflows/insider-trades-refresh.yml` | Insider Trades Refresh | schedule, workflow_dispatch | — |
| 50 | `.github/workflows/ml-health-monitor.yml` | ML System Health Monitor | schedule, workflow_dispatch | — |
| 51 | `.github/workflows/mysql_dedup_fix.yml` | MySQL Dedup Fix | workflow_dispatch | — |
| 52 | `.github/workflows/news-video-healthcheck.yml` | 📺 News Video Health Check | schedule, workflow_dispatch | — |
| 53 | `.github/workflows/no-stale-db-passwords.yml` | No stale DB passwords | pull_request, push | — |
| 54 | `.github/workflows/refresh-creator-updates.yml` | Refresh Creator Updates | schedule, workflow_dispatch | — |
| 55 | `.github/workflows/regime-detector.yml` | Daily Regime Detection + Position Sizing | schedule, workflow_dispatch | — |
| 56 | `.github/workflows/schema-drift-audit.yml` | Schema Drift Audit | schedule, workflow_dispatch | — |
| 57 | `.github/workflows/schema-drift-watchdog.yml` | Schema Drift Watchdog | schedule, workflow_dispatch, push | — |
| 58 | `.github/workflows/sec-edgar-fetch.yml` | SEC EDGAR  Insider Trades & 13F Holdings | schedule, workflow_dispatch | — |
| 59 | `.github/workflows/simulation-picks-resolver.yml` | AI Hedge Fund Simulation — Weekly Pick Resolution | schedule, workflow_dispatch | — |
| 60 | `.github/workflows/smart-money-tracker.yml` | 🧠 Smart Money Intelligence | schedule, workflow_dispatch | — |
| 61 | `.github/workflows/sports-forensics-weekly.yml` | Sports Forensics Weekly | schedule, workflow_dispatch | — |
| 62 | `.github/workflows/strategy-health-report.yml` | Strategy Health Report | schedule, workflow_dispatch | — |
| 63 | `.github/workflows/taste-profile-scan.yml` | Taste Profile Scanner | workflow_dispatch, schedule | — |
| 64 | `.github/workflows/test-fast.yml` | Test Fast Variants | workflow_dispatch | — |
| 65 | `.github/workflows/torontoevent-goldmine-tracker.yml` | [torontoevent.net] Goldmine Tracker - Archive & Maintain | schedule, workflow_dispatch | — |
| 66 | `.github/workflows/track-quick-picks.yml` | Track Quick Pick Portfolios | schedule, workflow_dispatch | — |
| 67 | `.github/workflows/weekly-filter.yml` | Weekly Real-Money Filter | schedule, workflow_dispatch | — |
| 68 | `.github/workflows/weekly-stock-simulation.yml` | Weekly Exhaustive Stock Simulation | schedule, workflow_dispatch | — |
| 69 | `.github/workflows/weekly_score_quartile_spread.yml` | Weekly score quartile spread | schedule, workflow_dispatch | — |
| 70 | `.github/workflows/worldclass-intelligence.yml` | World-Class Intelligence  Daily Pipeline | schedule, workflow_dispatch | — |
| 71 | `.github/workflows/worldclass-pipeline.yml` | World-Class Algorithm Pipeline | schedule, workflow_dispatch | — |
| 72 | `.github/workflows/wsl-runner-manager.yml` | WSL Runner Manager | workflow_dispatch | — |

## Suggested sweep shape (not done here)

1. Read-only scanners, health checks, report builders → `permissions: { contents: read }`.
2. Anything that commits/pushes → `contents: write` only; add `actions: read` only where the job reads run/artifact metadata.
3. `pages: write` + `id-token: write` only for the actual Pages deploy job, never at workflow level when other jobs do not need it.
4. Goldens: `live_tracker.yml`, `fix-battleground.yml`, `deploy-bestiejob-page.yml` already declare explicit top-level permissions — copy their shape.
5. Verify per workflow by comparing the run log's token scopes after the change; a missing scope fails closed with a clear 403.
