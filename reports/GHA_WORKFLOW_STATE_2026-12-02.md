# GitHub Actions — per-workflow state, 2026-12-02

**403 live workflows** on `origin/main`. The API returns 413 records: 403 live + 7 tombstones (deleted files whose records persist) + 3 `dynamic/*` (Dependabot, Pages, Copilot — not files). Every live workflow has an API record; none are invisible.

Log text is read from the API ZIP because `gh run view --log` returns 0 bytes on this host.
**233 of 403 live workflows have real log text**; the rest are stated as gaps, not passes.

| verdict (live only) | workflows |
|---|---|
| LOG_READ | 189 |
| NOT_SWEPT | 118 |
| PARTLY_SKIPPED | 45 |
| NOT_SCANNED | 28 |
| LOG_UNAVAILABLE | 15 |
| NO_RUN | 3 |
| no_jobs | 3 |
| FAILED_STEP | 2 |

latest conclusion (live only): success 281, no run 111, in_progress 5, pending 2, cancelled 2, failure 2

## Workflows needing action

| workflow | latest | streak | runs | verdict | failed steps | skipped | errors | warnings | log |
|---|---|---|---|---|---|---|---|---|---|
| Clear Channel Command | failure | — | 0 | FAILED_STEP | Clear Channel | 1 | 0 | 0 | 26553 ch |
| gha-quality-framework | failure | 1x failure | 1 | FAILED_STEP | Gate on NEW blocking violations (basel | 2 | 0 | 0 | 60170 ch |
| Forward-Test New Strategies Tracker | success | — | 0 | PARTLY_SKIPPED | — | 2 | 1 | 1 | 26769 ch |
| Meta-Strategy Permutation Engine | success | 1x success | 1 | PARTLY_SKIPPED | — | 9 | 1 | 0 | 67531 ch |
| AI Leaderboard Freshness (daily FTP + data reb | success | — | 0 | LOG_READ | — | — | 2 | 2 | 103616 ch |
| Alpha Engine  Daily Picks | success | — | 0 | LOG_READ | — | — | 1 | 7 | 118835 ch |
| Audit Impact Tracker | success | — | 0 | LOG_READ | — | — | 1 | 0 | 46085 ch |
| audit3 evidence registry | success | — | 0 | LOG_READ | — | — | 1 | 1 | 26822 ch |
| audit3 Health Monitor | success | 1x success | 1 | LOG_READ | — | — | 4 | 5 | 34983 ch |
| audit3 ledger | success | — | 0 | LOG_READ | — | — | 10 | 6 | 59567 ch |
| Backtest Trades Import (scheduled) | success | 1x success | 1 | LOG_READ | — | — | 1 | 0 | 65194 ch |
| Bond Agent | success | — | 0 | LOG_READ | — | — | 1 | 1 | 54454 ch |
| Clean Ledger v2 Rebuild | success | — | 0 | LOG_READ | — | — | 1 | 0 | 34994 ch |
| Commodities Agent | success | — | 0 | LOG_READ | — | — | 1 | 2 | 45790 ch |
| Conflict Marker Check | success | 12x success | 12 | LOG_READ | — | — | 1 | 0 | 29052 ch |
| crypto intraday sim | success | 3x success | 3 | LOG_READ | — | — | 1 | 1 | 40865 ch |
| crypto-ohlcv refresh | success | — | 0 | LOG_READ | — | — | 1 | 0 | 132984 ch |
| Daily Prices yfinance Refresh | success | — | 0 | LOG_READ | — | — | 1 | 1 | 26602 ch |
| DB Password Leak Guard | success | 11x success | 11 | LOG_READ | — | — | 2 | 0 | 35438 ch |
| DB Sync: findtorontoevents.ca  torontoevent.ne | success | — | 0 | LOG_READ | — | — | 5 | 1 | 126160 ch |
| Deploy MOVIESHOWS2 + MOVIESHOWS3 (All 3 Domain | success | — | 0 | LOG_READ | — | — | 1 | 1 | 59620 ch |
| Deploy Rise of the Claw Dashboard | success | 2x success | 2 | LOG_READ | — | — | 1 | 0 | 1370897 ch |
| Discord Token Selftest | success | — | 0 | LOG_READ | — | — | 3 | 0 | 6857 ch |
| Edge stability refresh | success | — | 0 | LOG_READ | — | — | 1 | 1 | 75439 ch |
| Equities & Stocks Agent | success | — | 0 | LOG_READ | — | — | 1 | 4 | 44338 ch |
| ETF Agent | success | — | 0 | LOG_READ | — | — | 1 | 1 | 43593 ch |
| Forex Agent | success | — | 0 | LOG_READ | — | — | 1 | 0 | 42614 ch |
| Forward Ledger — daily sync | success | 1x success | 1 | LOG_READ | — | — | 3 | 3 | 50372 ch |
| forward observations ingest | success | — | 0 | LOG_READ | — | — | 2 | 5 | 74685 ch |
| Futures Agent | success | — | 0 | LOG_READ | — | — | 2 | 3 | 44125 ch |
| GHA Failure Digest | success | — | 0 | LOG_READ | — | — | 1 | 1 | 33215 ch |
| Hyro Quan Bridge Regen | success | 1x success | 1 | LOG_READ | — | — | 2 | 4 | 33319 ch |
| Live Picks Tracker | success | 1x success | 1 | LOG_READ | — | — | 1 | 0 | 48148 ch |
| Master Automation Scheduler | success | 1x success | 1 | LOG_READ | — | — | 1 | 0 | 59971 ch |
| Mirror: findtorontoevents.ca  torontoevent.net | success | — | 0 | LOG_READ | — | — | 1 | 1 | 1876903 ch |
| actions-failure-guardian | success | 2x success | 2 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 259748 ch |
| AI-Model Portfolios — Daily EOD | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 2 | 54768 ch |
| ALPHA ENGINE - Adaptive Trust Tuner | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 34059 ch |
| ALPHA ENGINE - Dynamic Runner (Cloud or Local) | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 1 | 308082 ch |
| ALPHA ENGINE - Live Autonomous Scanner | in_progress | 0x None | 1 | PARTLY_SKIPPED | — | 6 | 0 | 0 | NOT READ |
| ALPHA ENGINE - Quant Stack (KAMA + ATR + Regim | success | 2x success | 2 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 51186 ch |
| ALPHA ENGINE - Trend Catcher (4H Adaptive) | success | — | 0 | PARTLY_SKIPPED | — | 2 | 0 | 0 | 47092 ch |
| anti-overfit-gate | success | 1x success | 1 | PARTLY_SKIPPED | — | 1 | 0 | 1 | 40447 ch |
| Auto-Retire — Daily Bleeder Check | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 22318 ch |
| Baby Strat Real Forward Monitor | success | 1x success | 1 | PARTLY_SKIPPED | — | 2 | 0 | 0 | 137808 ch |
| Backfill Missing Audit Trail Sources | cancelled | 1x cancelled | 1 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 41088 ch |
| Backup Restore Verification | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 2 | 35732 ch |
| BESTIEJOB page QA | success | — | 0 | PARTLY_SKIPPED | — | 2 | 0 | 0 | 26804 ch |
| Branch Large File Duplicate Guard | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 1 | 75408 ch |
| Claude Gainer ML  Live Scanner | success | 2x success | 2 | PARTLY_SKIPPED | — | 2 | 0 | 1 | 56650 ch |
| Claude Gainer Short-Term Predictor | success | 3x success | 3 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 38422 ch |
| Consensus Outcome Tracker | success | 3x success | 3 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 58518 ch |
| Cross-System Signal Aggregator | success | 3x success | 3 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 108286 ch |
| CRYPTO SMART PICKS - Portfolio A/B/C/D Scanner | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 49468 ch |
| Daily Feed Summary | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 33532 ch |
| Data Pipeline Reliability Test | success | 1x success | 1 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 68208 ch |
| Deploy Battleground to FTP | success | 1x success | 1 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 48825 ch |
| EMA Retracement Mean Reversion Scanner | success | 1x success | 1 | PARTLY_SKIPPED | — | 2 | 0 | 0 | 38061 ch |
| Enhanced ML Crypto Train & Predict | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 65706 ch |
| ETF & Bond Scanner | cancelled | — | 0 | PARTLY_SKIPPED | — | 2 | 0 | 0 | 108116 ch |
| FINDTORONTOEVENTS.CA Database Backups | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 44502 ch |
| gha-health-audit | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 23821 ch |
| Hierarchical Bayesian Edge Update | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 1 | 42445 ch |
| KIMI_FEB172026 - Live Trading System | success | 1x success | 1 | PARTLY_SKIPPED | — | 4 | 0 | 0 | 131835 ch |
| Meme Coin Scanner Auto Scan & Resolve | success | 2x success | 2 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 41037 ch |
| Meme Coin Scanner v2  Fixed & Monitored | success | 7x success | 7 | PARTLY_SKIPPED | — | 5 | 0 | 0 | 39099 ch |
| Mercury 2  Signal Scanner | success | 1x success | 1 | PARTLY_SKIPPED | — | 1 | 0 | 1 | 71875 ch |
| ML Battleground Daily Retrain | success | — | 0 | PARTLY_SKIPPED | — | 2 | 0 | 0 | 48456 ch |
| ML Battleground System F (Claws of Doom) | success | 1x success | 1 | PARTLY_SKIPPED | — | 2 | 0 | 0 | 55303 ch |
| ML Feedback Retrain  Learn from Closed Trades | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 41093 ch |
| ML Forward Test 1745 Models | success | — | 0 | PARTLY_SKIPPED | — | 2 | 0 | 1 | 31095 ch |
| ML Gatekeeper Train A/B (Phase D) | success | — | 0 | PARTLY_SKIPPED | — | 2 | 0 | 0 | 182098 ch |
| ML Model Auto-Training | success | — | 0 | PARTLY_SKIPPED | — | 10 | 0 | 0 | 92698 ch |
| MOMENTUM CATCHER - Real-time Pump Detector | success | 3x success | 3 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 57397 ch |
| MOMENTUM TRACKER - Real-Time Gainer Scanner | success | 1x success | 1 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 45127 ch |
| Strategy Genome Evolution | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 54003 ch |
| Strategy Kill Tribunal | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | NOT READ |
| UEPS Swing Screener Daily | success | — | 0 | PARTLY_SKIPPED | — | 2 | 0 | 0 | NOT READ |

## Not reviewed

| workflow | why |
|---|---|
| AI Leaderboard Refresh | NOT_SWEPT |
| AI Tournament Pipeline — Daily Picks + DB Ingest | NOT_SWEPT |
| ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds | LOG_UNAVAILABLE — log zip unreadable: File is not a zip file |
| Real-Time Battle Test - Eliminate Losers, Optimize | NOT_SWEPT |
| Battleground Mass Backtest (Part 2 - Babies) | NOT_SWEPT |
| Fast Stocks Competition  High Frequency Scanner | NOT_SWEPT |
| DNA Genome Daily Pipeline | LOG_UNAVAILABLE — log zip unreadable: File is not a zip file |
| Mutation analysis report | NOT_SWEPT |
| Mutation Lab  Strategy Evolution Pipeline | NOT_SWEPT |
| Mutation Lifecycle Runner | NOT_SWEPT |
| MySQL Stale OPEN Picks Resolver | NOT_SWEPT |
| MySQL Trading Picks Sync | NOT_SWEPT |
| MySQL Dedup Fix | NOT_SWEPT |
| 📺 News Video Health Check | NOT_SWEPT |
| No stale DB passwords | NOT_SWEPT |
| Non-Crypto A/B Portfolio Tracker | NOT_SWEPT |
| Rapid Fire - NOW Scanner | NOT_SWEPT |
| OBI Hourly Snapshot | NOT_SWEPT |
| Operator Review — Manual Candidates daily snapshot | NOT_SWEPT |
| Ops - FTP docroot probe (read-only) | NOT_SWEPT |
| Ops - FTP docroot test (write probe, delete probe) | NOT_SWEPT |
| Ops - FTP docroot locate (read-only) | NOT_SWEPT |
| Ops - FTP credential matrix probe (read-only) | NOT_SWEPT |
| Ops - filename block test (write probes, delete pr | NOT_SWEPT |
| Ops - FTP php-serve test (write probe, delete prob | NOT_SWEPT |
| Ops - htaccess audit (read-only) | NOT_SWEPT |
| Ops - sharded audit of all workflows (self-hosted) | NOT_SWEPT |
| Optimize Score Thresholds | NOT_SWEPT |
| Outcome Resolver  Validate Unresolved Picks | NOT_SWEPT |
| Overnight Mutations | NOT_SWEPT |
| paper-pilot-daily | NOT_SWEPT |
| Parquet Data Ingestion | NOT_SWEPT |
| H-002 PEAD Shadow Collector | NOT_SWEPT |
| Peer claim verification (weekly) | NOT_SWEPT |
| Penny Skyrocket Detector | NOT_SWEPT |
| Penny Stock Daily Picks | NOT_SWEPT |
| PHP 5.2 Compatibility Lint | NOT_SWEPT |
| PHP 5.2 gate (served surfaces) | NOT_SWEPT |
| Pick Data Quality Gate | NOT_SWEPT |
| Pick Flow Snapshot (Fast) | NOT_SWEPT |
| Pick Funnel — nightly | NOT_SWEPT |
| Pick Monitor & Price Validator (30min) | NOT_SWEPT |
| Picks-Now Live PnL (hourly) | NOT_SWEPT |
| Picks NOW Refresh | NOT_SWEPT |
| Crypto Picks Dispatch | NOT_SWEPT |
| POC Picks Checkpoint (2-week reminder) | NOT_SWEPT |
| pod emission audit | NOT_SWEPT |
| POD-EQUITY-BREAKOUT emitter | NOT_SWEPT |
| H-201 Pod Forward Clock | NOT_SWEPT |
| Polymarket Prediction Market Signals (Multi-Asset) | NOT_SWEPT |
| Populate alpha_macro Daily | NOT_SWEPT |
| portfolio-tracker | NOT_SWEPT |
| Portfolio Trackers (Real Money + Theory) | NOT_SWEPT |
| Pre-Spike Early Warning | NOT_SWEPT |
| Prediction Market Agents | NOT_SWEPT |
| Prediction Quality Tracker | NOT_SWEPT |
| Proven Strategies Scanner | NOT_SWEPT |
| provenance-verify | NOT_SWEPT |
| Prune strategy_performance.json (30d) | NOT_SWEPT |
| QA Market Validation | NOT_SWEPT |
| QUAN ENGINE - Live Autonomous Scanner | NOT_SWEPT |
| Quant Auditor (deep nightly) | NOT_SWEPT |
| Quant Auditor (fast PR check) | NOT_SWEPT |
| Quick Guess ML Agent | NOT_SWEPT |
| Rapid Validation Engine | NOT_SWEPT |
| REAL 2-HOUR CHALLENGE - Live Market Data | NOT_SWEPT |
| realtime-challenge | NOT_SWEPT |
| Recommended Portfolio Generator | NOT_SWEPT |
| Refresh Creator Updates | NOT_SWEPT |
| Refresh Top Movies Data | NOT_SWEPT |
| Daily Regime Detection + Position Sizing | NOT_SWEPT |
| Regime Terminal  HMM Live Scanner | NOT_SWEPT |
| Research Orchestrator (weekly) | NOT_SWEPT |
| Resolver Step 5-6 — at_raw_picks Backfill | NOT_SWEPT |
| Resolver Step 7 — active_picks_sync APPLY | NOT_SWEPT |
| [RiseOfTheClaw] Weekly Backtest + Elimination | NOT_SWEPT |
| robust-edge-miner | NOT_SWEPT |
| rsi5070 Forward-Test Snapshot (Daily) | NOT_SWEPT |
| Runner Smoke Test (Linux) | NOT_SWEPT |
| RUNNER SMOKE TEST (temporary) | NOT_SWEPT |
| Schema Drift Audit | NOT_SWEPT |
| Schema Drift Watchdog | NOT_SWEPT |
| Scrape events | NOT_SWEPT |
| SEC EDGAR  Insider Trades & 13F Holdings | NOT_SWEPT |
| Secret Rotation Reminder | NOT_SWEPT |
| Secret Scan (M-043) | NOT_SWEPT |
| Self-Optimizing Trading Bot - Auto-Validates & Twe | NOT_SWEPT |
| Send Accountability Reminders | NOT_SWEPT |
| Sidecar Status Markdown Update | NOT_SWEPT |
| Sign-Coherence Gate | NOT_SWEPT |
| Crypto Signal Engine | NOT_SWEPT |
| Signal Integrator - Isolated Source Aggregator | NOT_SWEPT |
| Signal Quality Monitor | NOT_SWEPT |
| Signal Recorder | NOT_SWEPT |
| Signal Tracking & Validation - Beat the Market | NOT_SWEPT |
| AI Hedge Fund Simulation — Weekly Pick Resolution | NOT_SWEPT |
| Skyrocket Detector  Live Scanner | NOT_SWEPT |
| sleeve daily marks | NOT_SWEPT |
| 🧠 Smart Money Intelligence | NOT_SWEPT |
| Smart Picks Tracker | NOT_SWEPT |
| Social Media Prediction Tracker | NOT_SWEPT |
| Social Media Algo Trader Investigation | NOT_SWEPT |
| Specialized Scanners - Rocket, Short Engine, TSMOM | NOT_SWEPT |
| Spike Scanner | NOT_SWEPT |
| Sports Betting  Odds Refresh & Auto-Settle | NOT_SWEPT |
| Sports data snapshots | NOT_SWEPT |
| Sports Forensics Weekly | NOT_SWEPT |
| Sports Prediction Market Sync | NOT_SWEPT |
| Sports endpoint smoke + Playwright | NOT_SWEPT |
| SPY 20d Return Refresh | NOT_SWEPT |
| Stale Branch Cleanup | NOT_SWEPT |
| Statistical Rigor Validation - Thousands of Signal | NOT_SWEPT |
| stock_picks writer (legacy table backfill) | NOT_SWEPT |
| STOCKSUNIFY Daily Stock Picks | NOT_SWEPT |
| Daily Stock Picks Generator (STOCKSUNIFY) | NOT_SWEPT |
| STOCKSUNIFY2 daily-stocks pull | NOT_SWEPT |
| Strategy Forward Tester | NOT_SWEPT |
| Strategy Funnel Hourly Refresh | NOT_SWEPT |
| Strategy Health Monitor | NOT_SWEPT |
| Strategy Health Report | NOT_SWEPT |
| Strategy Perf By Class Rebuild | LOG_UNAVAILABLE |
| strategy_performance.json no-regression guard | LOG_UNAVAILABLE — failed to get run log: HTTP 410: Server Error (https://api.github.com/ |
| swarm-janitor | LOG_UNAVAILABLE |
| Swarm Pick Review (resolve + weekly + patterns + t | LOG_UNAVAILABLE |
| System Health Check | LOG_UNAVAILABLE |
| Taste Profile Scanner | LOG_UNAVAILABLE |
| Test Fast Variants | LOG_UNAVAILABLE |
| Top Gainers Spike Scanner | LOG_UNAVAILABLE |
| [torontoevent.net] Algorithm Competition Refresh | LOG_UNAVAILABLE |
| [torontoevent.net] Deploy Competition to Live Site | LOG_UNAVAILABLE |
| [torontoevent.net] Deploy Live Monitor APIs | LOG_UNAVAILABLE |
| [torontoevent.net] Goldmine Tracker - Archive & Ma | LOG_UNAVAILABLE |
| [torontoevent.net] Spike Scanner | LOG_UNAVAILABLE — failed to get run: HTTP 403: API rate limit exceeded for user ID 38769 |
| Traditional Test Portfolios (5-8) | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Tribunal Runtime Gate | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| TV Paper TP/SL Watchdog | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| TradingView Strategy Scanner | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| UEPS Pick Runner | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| UEPS Smoke Tests | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| ALPHA ENGINE - Universe Expander | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Update Creator News | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Validate HF by asset class | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Validation Gates (P0.0h) | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| UEPS Value Resolver Quarterly | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| UEPS Value Screener Weekly | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Verification Tests | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Verified pilot daily | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| VOLATILE ALT SCANNER Hyperliquid High-Vol Alts | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Walk-Forward Backtest (Weekly) | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| walkforward-gate | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Weekly Real-Money Filter | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| weekly-scorecard | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Weekly Exhaustive Stock Simulation | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Weekly Strategy Scorecard | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Weekly score quartile spread | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| What Worked Active Picks Insights | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Winner Pattern Precursor Scanner | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| Won PNL Contradiction Backfill | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| World-Class Intelligence  Daily Pipeline | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| World-Class Algorithm Pipeline | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |
| WSL Runner Manager | NOT_SCANNED — list failed: gh: API rate limit exceeded for user ID 38769710. If you  |

## Tombstones (record exists, file deleted — not workflows)

- `.github/workflows/db-secret-scan.yml` (DB Secret Scan) last no run
- `.github/workflows/mermaid-test-deploy.yml` (Mermaid Test Deploy) last no run
- `.github/workflows/ops-arm64-fleet-validation.yml` (Ops - ARM64 fleet validation) last no run
- `.github/workflows/ops-laptop-ssh-setup.yml` (Ops - laptop SSH setup) last no run
- `.github/workflows/ops-laptop-ssh-tunnel.yml` (Ops - laptop sshd in WSL + reverse tunnel) last no run
- `.github/workflows/ops-laptop-wsl-addkey.yml` (Ops - laptop WSL authorise desktop key) last no run
- `.github/workflows/ops-laptop-wsl-probe.yml` (Ops - laptop WSL probe) last no run
