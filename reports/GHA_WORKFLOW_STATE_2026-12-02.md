# GitHub Actions — per-workflow state, 2026-12-02

Source: `gh workflow list --all` (413 workflows) + last 300 runs + the latest run's jobs and log text per workflow.
Log text is read from the API ZIP because `gh run view --log` returns 0 bytes on this host.

| verdict | workflows |
|---|---|
| LOG_READ | 189 |
| NOT_SWEPT | 125 |
| PARTLY_SKIPPED | 45 |
| NOT_SCANNED | 31 |
| LOG_UNAVAILABLE | 15 |
| NO_RUN | 3 |
| no_jobs | 3 |
| FAILED_STEP | 2 |

## Workflows needing action

| workflow | state | latest | streak | runs/window | failed steps | skipped steps | errors | warnings | log? |
|---|---|---|---|---|---|---|---|---|---|
| Clear Channel Command | active | failure | — | 0 | Clear Channel | Post Setup Python | 0 | 0 | 26553 ch |
| gha-quality-framework | active | failure | 1x failure | 1 | Gate on NEW blocking violations (baselin | Commit report (only when content changed), P | 0 | 0 | 60170 ch |
| Forward-Test New Strategies Tracker | active | success | — | 0 | — | Run forward-test tracker, Validate proof-pro | 1 | 1 | 26769 ch |
| Meta-Strategy Permutation Engine | active | success | 1x success | 1 | — | Run full permutation evaluation, Train ML me | 1 | 0 | 67531 ch |
| AI Leaderboard Freshness (daily FTP + data rebui | active | success | — | 0 | — | — | 2 | 2 | 103616 ch |
| Alpha Engine  Daily Picks | active | success | — | 0 | — | — | 1 | 7 | 118835 ch |
| Audit Impact Tracker | active | success | — | 0 | — | — | 1 | 0 | 46085 ch |
| audit3 evidence registry | active | success | — | 0 | — | — | 1 | 1 | 26822 ch |
| audit3 Health Monitor | active | success | 1x success | 1 | — | — | 4 | 5 | 34983 ch |
| audit3 ledger | active | success | — | 0 | — | — | 10 | 6 | 59567 ch |
| Backtest Trades Import (scheduled) | active | success | 1x success | 1 | — | — | 1 | 0 | 65194 ch |
| Bond Agent | active | success | — | 0 | — | — | 1 | 1 | 54454 ch |
| Clean Ledger v2 Rebuild | active | success | — | 0 | — | — | 1 | 0 | 34994 ch |
| Commodities Agent | active | success | — | 0 | — | — | 1 | 2 | 45790 ch |
| Conflict Marker Check | active | success | 12x success | 12 | — | — | 1 | 0 | 29052 ch |
| crypto intraday sim | active | success | 3x success | 3 | — | — | 1 | 1 | 40865 ch |
| crypto-ohlcv refresh | active | success | — | 0 | — | — | 1 | 0 | 132984 ch |
| Daily Prices yfinance Refresh | active | success | — | 0 | — | — | 1 | 1 | 26602 ch |
| DB Password Leak Guard | active | success | 11x success | 11 | — | — | 2 | 0 | 35438 ch |
| DB Sync: findtorontoevents.ca  torontoevent.net | active | success | — | 0 | — | — | 5 | 1 | 126160 ch |
| Deploy MOVIESHOWS2 + MOVIESHOWS3 (All 3 Domains) | active | success | — | 0 | — | — | 1 | 1 | 59620 ch |
| Deploy Rise of the Claw Dashboard | active | success | 2x success | 2 | — | — | 1 | 0 | 1370897 ch |
| Discord Token Selftest | active | success | — | 0 | — | — | 3 | 0 | 6857 ch |
| Edge stability refresh | active | success | — | 0 | — | — | 1 | 1 | 75439 ch |
| Equities & Stocks Agent | active | success | — | 0 | — | — | 1 | 4 | 44338 ch |
| ETF Agent | active | success | — | 0 | — | — | 1 | 1 | 43593 ch |
| Forex Agent | active | success | — | 0 | — | — | 1 | 0 | 42614 ch |
| Forward Ledger — daily sync | active | success | 1x success | 1 | — | — | 3 | 3 | 50372 ch |
| forward observations ingest | active | success | — | 0 | — | — | 2 | 5 | 74685 ch |
| Futures Agent | active | success | — | 0 | — | — | 2 | 3 | 44125 ch |
| GHA Failure Digest | active | success | — | 0 | — | — | 1 | 1 | 33215 ch |
| Hyro Quan Bridge Regen | active | success | 1x success | 1 | — | — | 2 | 4 | 33319 ch |
| Live Picks Tracker | active | success | 1x success | 1 | — | — | 1 | 0 | 48148 ch |
| Master Automation Scheduler | active | success | 1x success | 1 | — | — | 1 | 0 | 59971 ch |
| Mirror: findtorontoevents.ca  torontoevent.net | active | success | — | 0 | — | — | 1 | 1 | 1876903 ch |
| actions-failure-guardian | active | success | 2x success | 2 | — | Notify on critical failures | 0 | 0 | 259748 ch |
| AI-Model Portfolios — Daily EOD | active | success | — | 0 | — | Run daily portfolio engine (dry-run) | 0 | 2 | 54768 ch |
| ALPHA ENGINE - Adaptive Trust Tuner | active | success | — | 0 | — | Pre-run hook | 0 | 0 | 34059 ch |
| ALPHA ENGINE - Dynamic Runner (Cloud or Local) | active | success | — | 0 | — | Set up Python (self-hosted Windows with WSL) | 0 | 1 | 308082 ch |
| ALPHA ENGINE - Live Autonomous Scanner | active | in_progress | 0x None | 1 | — | Set up Python (self***hosted Windows), Perfo | 0 | 0 | NOT READ |
| ALPHA ENGINE - Quant Stack (KAMA + ATR + Regime) | active | success | 2x success | 2 | — | Run 90-day backtest | 0 | 0 | 51186 ch |
| ALPHA ENGINE - Trend Catcher (4H Adaptive) | active | success | — | 0 | — | Trend Catcher Backtest (90d), Commit backtes | 0 | 0 | 47092 ch |
| anti-overfit-gate | active | success | 1x success | 1 | — | Run anti-overfit gate (blocking) | 0 | 1 | 40447 ch |
| Auto-Retire — Daily Bleeder Check | active | success | — | 0 | — | Commit quarantine_manifest if changed | 0 | 0 | 22318 ch |
| Baby Strat Real Forward Monitor | active | success | 1x success | 1 | — | Optional fast-track pool expansion, Notify s | 0 | 0 | 137808 ch |
| Backfill Missing Audit Trail Sources | active | cancelled | 1x cancelled | 1 | — | Post Set up Python | 0 | 0 | 41088 ch |
| Backup Restore Verification | active | success | — | 0 | — | Open failure issue | 0 | 2 | 35732 ch |
| BESTIEJOB page QA | active | success | — | 0 | — | Install Chromium (only if no system browser) | 0 | 0 | 26804 ch |
| Branch Large File Duplicate Guard | active | success | — | 0 | — | Update job health page with timestamped aler | 0 | 1 | 75408 ch |
| Claude Gainer ML  Live Scanner | active | success | 2x success | 2 | — | Notify sandbox on failure, Notify ML channel | 0 | 1 | 56650 ch |
| Claude Gainer Short-Term Predictor | active | success | 3x success | 3 | — | Push results | 0 | 0 | 38422 ch |
| Consensus Outcome Tracker | active | success | 3x success | 3 | — | Pre-run hook | 0 | 0 | 58518 ch |
| Cross-System Signal Aggregator | active | success | 3x success | 3 | — | Notify sandbox on failure | 0 | 0 | 108286 ch |
| CRYPTO SMART PICKS - Portfolio A/B/C/D Scanner | active | success | — | 0 | — | Run backtest (daily or on demand) | 0 | 0 | 49468 ch |
| Daily Feed Summary | active | success | — | 0 | — | Notify sandbox on failure | 0 | 0 | 33532 ch |
| Data Pipeline Reliability Test | active | success | 1x success | 1 | — | Alert on failures | 0 | 0 | 68208 ch |
| Deploy Battleground to FTP | active | success | 1x success | 1 | — | Notify sandbox on failure | 0 | 0 | 48825 ch |
| EMA Retracement Mean Reversion Scanner | active | success | 1x success | 1 | — | Run backtest, Commit backtest results | 0 | 0 | 38061 ch |
| Enhanced ML Crypto Train & Predict | active | success | — | 0 | — | Notify ML channel on failure | 0 | 0 | 65706 ch |
| ETF & Bond Scanner | active | cancelled | — | 0 | — | Upload Bond picks, Post Setup Python | 0 | 0 | 108116 ch |
| FINDTORONTOEVENTS.CA Database Backups | active | success | — | 0 | — | Send backup email | 0 | 0 | 44502 ch |
| gha-health-audit | active | success | — | 0 | — | Notify on audit failure | 0 | 0 | 23821 ch |
| Hierarchical Bayesian Edge Update | active | success | — | 0 | — | Alert on failure | 0 | 1 | 42445 ch |
| KIMI_FEB172026 - Live Trading System | active | success | 1x success | 1 | — | Validate signal outcomes, Optimize parameter | 0 | 0 | 131835 ch |
| Meme Coin Scanner Auto Scan & Resolve | active | success | 2x success | 2 | — | Resolve past signals | 0 | 0 | 41037 ch |
| Meme Coin Scanner v2  Fixed & Monitored | active | success | 7x success | 7 | — | Deploy meme_scanner_fixed.php to server, Hea | 0 | 0 | 39099 ch |
| Mercury 2  Signal Scanner | active | success | 1x success | 1 | — | Notify sandbox on failure | 0 | 1 | 71875 ch |
| ML Battleground Daily Retrain | active | success | — | 0 | — | Notify sandbox on failure, Notify ML channel | 0 | 0 | 48456 ch |
| ML Battleground System F (Claws of Doom) | active | success | 1x success | 1 | — | Notify sandbox on failure, Notify ML channel | 0 | 0 | 55303 ch |
| ML Feedback Retrain  Learn from Closed Trades | active | success | — | 0 | — | Skip notification | 0 | 0 | 41093 ch |
| ML Forward Test 1745 Models | active | success | — | 0 | — | Run forward-test prediction cycle, Commit fo | 0 | 1 | 31095 ch |
| ML Gatekeeper Train A/B (Phase D) | active | success | — | 0 | — | Skip if workflow_dispatch selected the other | 0 | 0 | 182098 ch |
| ML Model Auto-Training | active | success | — | 0 | — | Train ML Consensus Model, Train Signal Quali | 0 | 0 | 92698 ch |
| MOMENTUM CATCHER - Real-time Pump Detector | active | success | 3x success | 3 | — | Notify on failure | 0 | 0 | 57397 ch |
| MOMENTUM TRACKER - Real-Time Gainer Scanner | active | success | 1x success | 1 | — | Notify on failure | 0 | 0 | 45127 ch |
| Strategy Genome Evolution | active | success | — | 0 | — | Notify sandbox on failure | 0 | 0 | 54003 ch |
| Strategy Kill Tribunal | active | success | — | 0 | — | Run tribunal (apply) | 0 | 0 | NOT READ |
| UEPS Swing Screener Daily | active | success | — | 0 | — | Run swing screener, Pick count summary (if p | 0 | 0 | NOT READ |

## Fully green (log read, no errors)

| workflow | latest | streak | runs/window |
|---|---|---|---|
| actions-failure-guardian | success | 2x success | 2 |
| AI-Model Portfolios — Daily EOD | success | — | 0 |
| ALPHA ENGINE - Adaptive Trust Tuner | success | — | 0 |
| ALPHA ENGINE - Dynamic Runner (Cloud or Local) | success | — | 0 |
| ALPHA ENGINE - Quant Stack (KAMA + ATR + Regime) | success | 2x success | 2 |
| ALPHA ENGINE - Trend Catcher (4H Adaptive) | success | — | 0 |
| anti-overfit-gate | success | 1x success | 1 |
| Auto-Retire — Daily Bleeder Check | success | — | 0 |
| Baby Strat Real Forward Monitor | success | 1x success | 1 |
| Backup Restore Verification | success | — | 0 |
| BESTIEJOB page QA | success | — | 0 |
| Branch Large File Duplicate Guard | success | — | 0 |
| Claude Gainer ML  Live Scanner | success | 2x success | 2 |
| Claude Gainer Short-Term Predictor | success | 3x success | 3 |
| Consensus Outcome Tracker | success | 3x success | 3 |
| Cross-System Signal Aggregator | success | 3x success | 3 |
| CRYPTO SMART PICKS - Portfolio A/B/C/D Scanner | success | — | 0 |
| Daily Feed Summary | success | — | 0 |
| Data Pipeline Reliability Test | success | 1x success | 1 |
| Deploy Battleground to FTP | success | 1x success | 1 |
| EMA Retracement Mean Reversion Scanner | success | 1x success | 1 |
| Enhanced ML Crypto Train & Predict | success | — | 0 |
| FINDTORONTOEVENTS.CA Database Backups | success | — | 0 |
| gha-health-audit | success | — | 0 |
| Hierarchical Bayesian Edge Update | success | — | 0 |
| KIMI_FEB172026 - Live Trading System | success | 1x success | 1 |
| Meme Coin Scanner Auto Scan & Resolve | success | 2x success | 2 |
| Meme Coin Scanner v2  Fixed & Monitored | success | 7x success | 7 |
| Mercury 2  Signal Scanner | success | 1x success | 1 |
| ML Battleground Daily Retrain | success | — | 0 |
| ML Battleground System F (Claws of Doom) | success | 1x success | 1 |
| ML Feedback Retrain  Learn from Closed Trades | success | — | 0 |
| ML Forward Test 1745 Models | success | — | 0 |
| ML Gatekeeper Train A/B (Phase D) | success | — | 0 |
| ML Model Auto-Training | success | — | 0 |
| MOMENTUM CATCHER - Real-time Pump Detector | success | 3x success | 3 |
| MOMENTUM TRACKER - Real-Time Gainer Scanner | success | 1x success | 1 |
| Strategy Genome Evolution | success | — | 0 |
| 2hour-challenge | success | — | 0 |
| [torontoevent.net] Deploy Rise of the Claw | success | 2x success | 6 |
| [torontoevent.net] Rapid Validation Engine | success | 1x success | 1 |
| [torontoevent.net] Run Backtests & Deploy Dashboards | success | 1x success | 1 |
| A/B Analysis + Zero-PnL Audit | success | 1x success | 1 |
| Academic Strategies Daily | success | — | 0 |
| AI Tournament Price Tracker | success | — | 0 |
| Algorithm Competition Refresh | success | — | 0 |
| ALPHA  Verify Predictions | success | 1x success | 1 |
| ALPHA ENGINE - Equity 52wk High Breakout Scanner | success | — | 0 |
| ALPHA ENGINE - ETF Emitter | success | — | 0 |
| ALPHA ENGINE - Incubator Strategies | success | — | 0 |
| Alpha Engine - Weekly Validation Suite | success | — | 0 |
| ALPHA ENGINE Gainer Capture (15min) | success | 3x success | 3 |
| Analyst Tracker  Top 20 Crypto Analysts | success | 1x success | 1 |
| ANTIGRAVITY ML  Hourly Discord Status + Picks (DISAB | success | 1x success | 1 |
| Asset Class Freshness Watchdog | success | — | 0 |
| AsterDEX Paper Trading | success | 2x success | 2 |
| Audit Drift Telemetry | success | 1x success | 1 |
| Audit Frontend Manifest | success | — | 0 |
| Audit Hourly Update | success | 1x success | 1 |
| audit3 denylist watchdog | success | 1x success | 1 |
| Auto-Shutdown Source Monitor | success | — | 0 |
| Automated Reporting | success | — | 0 |
| Autonomous Trading Bot - Runs Automatically Every 4  | success | — | 0 |
| Backfill OHLCV Features | success | — | 0 |
| Battleground Mass Backtest | success | — | 0 |
| Benchmark Comparison  Daily | success | — | 0 |
| Beta Portfolio Refresh (monthly) | success | — | 0 |
| Blacklist Reconciler (cross-check vs live systems) | success | — | 0 |
| Breakout Arena  3 Approaches | success | 1x success | 1 |
| bt_backtest_trades cross-DB sync (DRAFT) | success | — | 0 |
| Buy Now Analysis & Tracking | success | — | 0 |
| CFTC COT Refresh | success | — | 0 |
| Check Streamer Live Status | success | — | 0 |
| CI | success | 13x success | 13 |
| Claude Code Gainer ML Tracker | success | 1x success | 1 |
| Claude's Test - Portfolio Manager | success | 2x success | 2 |
| Closed Picks Command | success | — | 0 |
| Coinglass DNA Scanner | success | 1x success | 1 |
| Contested Pick Checker (Claude vs Antigravity) | success | 1x success | 1 |
| Continuous Improvement Monitor | success | 1x success | 1 |
| Conviction Picks Ultra-Selective Discord Alert | success | 1x success | 1 |
| Copy Trader Forward Test | success | 1x success | 1 |
| Copy Trader Intelligence  Scrape + Analyze + Track | success | 2x success | 2 |
| Copy Trader Portfolio Tracker | success | — | 0 |
| Cross-Asset Correlation Monitor | success | — | 0 |
| Cross-DB Strategy Consistency Audit | success | 1x success | 1 |
| Crypto Gainer ML Live Tracker | success | 1x success | 1 |
| Crypto Test Portfolios | success | — | 0 |
| Crypto Winner Scanner  Auto Scan | success | 1x success | 1 |
| Daily Miracle DayTrades Scan | success | — | 0 |
| Daily Per-Class Scrutiny Engine | success | — | 0 |
| Daily Picks Snapshot  Crypto, Forex & Stocks | success | — | 0 |
| Daily Runs | success | — | 0 |
| Daily Stock Data Refresh | success | — | 0 |
| Daily Top-Picks Filter | success | — | 0 |
| DARWIN ENGINE - DNA Evolution Pipeline | success | 1x success | 1 |
| Dashboard Pick Trader | success | 1x success | 1 |
| DB Credentials Test | success | — | 0 |
| DB Freshness Guardian | success | 2x success | 2 |
| DB Sync: Bi-directional User Data | success | — | 0 |
| Deals & Freebies  Verify & Refresh | success | — | 0 |
| Decile Separation Test | success | — | 0 |
| Deploy Alpha Engine Dashboard | success | — | 0 |
| Deploy BESTIEJOB page | success | — | 0 |
| Deploy Competition to Live Site | success | 6x success | 6 |
| Deploy FavCreators Frontend (/fc/) | success | — | 0 |
| Deploy FC API Hotfix (3 domains) | success | — | 0 |
| Deploy fc/api/.env to GoDaddy (torontoevent.net) | success | — | 0 |
| Deploy FindCryptoPairs to FTP | success | 3x success | 3 |
| Deploy findtorontoevents.ca core site | success | — | 0 |
| Deploy findtorontoevents.ca integrations page | success | — | 0 |
| Deploy findtorontoevents.ca next/events.json | success | — | 0 |
| Deploy FriendTracker | success | — | 0 |
| Deploy MOVIESHOWS2 API | success | — | 0 |
| Deploy MOVIESHOWS3 Hotfix | success | — | 0 |
| Deploy Vetted Master-Picks | success | — | 0 |
| Discord Channel Heartbeat | success | — | 0 |
| DNA Mutation Cycle | success | 1x success | 1 |
| DNA Strategy Pipeline | success | — | 0 |
| DXY State Update | success | — | 0 |
| Dynamic Universe Scanner | success | 1x success | 1 |
| Edge decay monitor | success | — | 0 |
| Edge stability refresh | success | — | 0 |
| ETF Trend Forward Clock (month-end) | success | 1x success | 1 |
| FC-CRYPTO PRO Top Actionable Picks | success | — | 0 |
| Feature Signals — Non-LLM Emitters | success | — | 0 |
| Feature Stability Check (Weekly) | success | — | 0 |
| Feed Health Check | success | 1x success | 1 |
| Fetch New Movies & TV Shows (Manual) | success | — | 0 |
| Fix Battleground Deployment | success | — | 0 |
| Fix Ghost Cards & Thumbnails  All Sites | success | — | 0 |
| Forex Smart Picks Scanner | success | — | 0 |
| Forward Benchmark Ledger Refresh (Daily) | success | — | 0 |
| Forward Signal Scanner | success | — | 0 |
| Forward Test - Strategy Validation | success | — | 0 |
| Forward Trade Tracking v2 | success | 1x success | 1 |
| FRED Macro Refresh | success | — | 0 |
| Funding-Rate Archive Collector | success | — | 0 |
| fx-cost-overlap | success | — | 0 |
| Gainer Predictor Scanner | success | 2x success | 2 |
| Gate Config Emit | success | — | 0 |
| GHA queue & duration audit | success | — | 0 |
| GHA stale workflows audit | success | 1x success | 1 |
| gha-summary-report | success | — | 0 |
| GHCOPILOT prospective paper monitor | success | 1x success | 1 |
| Goldmine Tracker - Archive & Maintain | success | — | 0 |
| Growth Stock Screener Daily | success | — | 0 |
| guard-ops-workflows | success | — | 0 |
| H-004 — Inventory Surprise + Roll Yield Backtest (re | success | — | 0 |
| H-103 Forward Logger | success | — | 0 |
| HC Evaluator Parity Test | success | — | 0 |
| Hindsight Learner  Hourly Winner Analysis | success | 2x success | 2 |
| Hoffman IRB Strategy Tracker | success | 1x success | 1 |
| Honest Kill Switch | success | — | 0 |
| Hourly Master Picks to Discord | success | 1x success | 1 |
| Hub Data Sync | success | 2x success | 2 |
| Hyro daily (filter + backtest) | success | — | 0 |
| Incidents + Enhancements — Nightly Page Render | success | — | 0 |
| Incubator Pipeline  Strategy Graduation | success | — | 0 |
| Index All Creator Content | success | — | 0 |
| Insider Trades Refresh | success | — | 0 |
| Kalshi snapshot (sports markets cache) | success | — | 0 |
| Kimi Fetch Movies/TV (Manual) | success | — | 0 |
| KIMI Goldmine Data Collection | success | 1x success | 1 |
| LIVE SPIKE TRADING - Autonomous Crypto Monitor | success | — | 0 |
| Live Trading Bot | success | — | 0 |
| Live Trading Bot - Canada Edition | success | — | 0 |
| Live Trading Monitor  Auto Refresh | success | 1x success | 1 |
| Low-Score Winner Tracker | success | 2x success | 2 |
| LuxAlgo Signal Generator | success | 1x success | 1 |
| macd_rsi_m048 Shadow Generator | success | — | 0 |
| Market Beating System - Crypto & Forex Priority | success | — | 0 |
| masking-policy-lint | success | 6x success | 6 |
| Master-Picks Health Score | success | — | 0 |
| Mega Mutation Live Tracker | success | 1x success | 1 |
| Mercury 2  Weekly Retrain | success | — | 0 |
| Missed Opportunity Analyzer Hourly Self-Improvement | success | 1x success | 1 |
| ML Feedback Loop | success | 1x success | 1 |
| ML Model Staleness Watchdog | success | — | 0 |
| ML Monthly Full Retrain | success | — | 0 |
| ML Strategy Reviver Bridge & Standalone | success | 1x success | 1 |
| ML System Health Monitor | success | — | 0 |
| Model Picks Emission (finpredict-v4 tactical allocat | success | — | 0 |
| MOMENTUM SCALP SCANNER - Dynamic Universe Expansion | success | — | 0 |
| Money-Ready Registry Gate | success | — | 0 |
| Money-Ready Verdict Snapshot | success | — | 0 |
| Monthly Confidence Calibrator Refit (M-060) | success | — | 0 |
| Monthly DNA Tournament | success | — | 0 |
| Multi-Asset Copytrader Scanner v2  Forex/Futures/Sto | success | 3x success | 3 |
| Refresh Movies Databases (50webs + GoDaddy) | success | — | 0 |
| Run Backtests & Deploy Dashboards | success | 1x success | 1 |
| Sustained Gainer Confluence Scanner | success | 2x success | 2 |
| Swarm State Sync | success | 3x success | 3 |
| Test Portfolios  Hourly Strategy Validation | success | 2x success | 2 |
