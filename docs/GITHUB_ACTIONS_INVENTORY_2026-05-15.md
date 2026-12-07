# GitHub Actions — Workflow Inventory

_Last updated 2026-05-15_

All **415** workflows under `.github/workflows/`. For each: triggers, cron schedules, jobs, the script files it runs, and JSON artifacts it reads/writes. Regenerate with `tools/_gen_gh_actions_doc.py`.

## Index

- [`2hour_challenge.yml`](#2hour_challengeyml) — 2hour-challenge · workflow_dispatch:
- [`_dynamic-runner-template.yml`](#_dynamic-runner-templateyml) — Dynamic Runner Template · workflow_call:
- [`ab_analysis.yml`](#ab_analysisyml) — A/B Analysis + Zero-PnL Audit · schedule:
- [`academic-strategies-daily.yml`](#academic-strategies-dailyyml) — Academic Strategies Daily · schedule:
- [`actions-failure-guardian.yml`](#actions-failure-guardianyml) — actions-failure-guardian · workflow_dispatch:
- [`adaptive-trust-tuner.yml`](#adaptive-trust-tuneryml) — ALPHA ENGINE - Adaptive Trust Tuner · schedule:
- [`ai-leaderboard-freshness.yml`](#ai-leaderboard-freshnessyml) — AI Leaderboard Freshness (daily FTP + data rebuild) · schedule:
- [`ai-leaderboard-refresh.yml`](#ai-leaderboard-refreshyml) — AI Leaderboard Refresh · workflow_dispatch
- [`ai-model-portfolios-daily.yml`](#ai-model-portfolios-dailyyml) — AI-Model Portfolios — Daily EOD · schedule:
- [`ai-tournament-pipeline.yml`](#ai-tournament-pipelineyml) — AI Tournament Pipeline — Daily Picks + DB Ingest · schedule:
- [`ai-tournament-price-tracker.yml`](#ai-tournament-price-trackeryml) — AI Tournament Price Tracker · schedule:
- [`algorithm-competition-refresh.yml`](#algorithm-competition-refreshyml) — Algorithm Competition Refresh · schedule:
- [`alpha-engine-daily-picks.yml`](#alpha-engine-daily-picksyml) — Alpha Engine  Daily Picks · schedule:
- [`alpha-engine-etf.yml`](#alpha-engine-etfyml) — ALPHA ENGINE - ETF Emitter · schedule:
- [`alpha-engine-fast.yml`](#alpha-engine-fastyml) — ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds · schedule:
- [`alpha-engine-live.yml`](#alpha-engine-liveyml) — ALPHA ENGINE - Live Autonomous Scanner · schedule:
- [`alpha-equity-breakout.yml`](#alpha-equity-breakoutyml) — ALPHA ENGINE - Equity 52wk High Breakout Scanner · schedule:
- [`alpha-gainer-capture.yml`](#alpha-gainer-captureyml) — ALPHA ENGINE Gainer Capture (15min) · schedule:
- [`alpha-quant-stack.yml`](#alpha-quant-stackyml) — ALPHA ENGINE - Quant Stack (KAMA + ATR + Regime) · schedule:
- [`alpha-trend-catcher.yml`](#alpha-trend-catcheryml) — ALPHA ENGINE - Trend Catcher (4H Adaptive) · schedule:
- [`alpha-verify-predictions.yml`](#alpha-verify-predictionsyml) — ALPHA  Verify Predictions · schedule:
- [`alpha-weekly-validation.yml`](#alpha-weekly-validationyml) — Alpha Engine - Weekly Validation Suite · schedule:
- [`analyst-tracker.yml`](#analyst-trackeryml) — Analyst Tracker  Top 20 Crypto Analysts · schedule:
- [`anti-overfit-gate.yml`](#anti-overfit-gateyml) — anti-overfit-gate · pull_request:
- [`asset-class-freshness-watchdog.yml`](#asset-class-freshness-watchdogyml) — Asset Class Freshness Watchdog · schedule:
- [`asterdex-paper-trading.yml`](#asterdex-paper-tradingyml) — AsterDEX Paper Trading · schedule:
- [`audit-dashboard.yml`](#audit-dashboardyml) — Unified Audit Dashboard · —
- [`audit-drift-telemetry.yml`](#audit-drift-telemetryyml) — Audit Drift Telemetry · push:
- [`audit-frontend-manifest.yml`](#audit-frontend-manifestyml) — Audit Frontend Manifest · push:
- [`audit-hourly-update.yml`](#audit-hourly-updateyml) — Audit Hourly Update · schedule:
- [`audit-impact-tracker.yml`](#audit-impact-trackeryml) — Audit Impact Tracker · schedule:
- [`audit3-denylist-watchdog.yml`](#audit3-denylist-watchdogyml) — audit3 denylist watchdog · schedule:
- [`audit3-evidence.yml`](#audit3-evidenceyml) — audit3 evidence registry · schedule:
- [`audit3-health.yml`](#audit3-healthyml) — audit3 Health Monitor · schedule:
- [`audit3-ledger.yml`](#audit3-ledgeryml) — audit3 ledger · schedule:
- [`auto-retire-daily.yml`](#auto-retire-dailyyml) — Auto-Retire — Daily Bleeder Check · schedule:
- [`auto-shutdown-monitor.yml`](#auto-shutdown-monitoryml) — Auto-Shutdown Source Monitor · schedule:
- [`automated-reporting.yml`](#automated-reportingyml) — Automated Reporting · schedule:
- [`autonomous_trading.yml`](#autonomous_tradingyml) — Autonomous Trading Bot - Runs Automatically Every 4 Hours · schedule,push,workflow_dispatch
- [`baby-strat-forward-paper.yml`](#baby-strat-forward-paperyml) — Baby Strat Real Forward Monitor · push:
- [`backfill-features.yml`](#backfill-featuresyml) — Backfill OHLCV Features · schedule:
- [`backfill.yml`](#backfillyml) — Backfill Missing Audit Trail Sources · schedule:
- [`backtest-and-deploy.yml`](#backtest-and-deployyml) — Run Backtests & Deploy Dashboards · schedule:
- [`backtest-trades-import.yml`](#backtest-trades-importyml) — Backtest Trades Import (scheduled) · workflow_dispatch:
- [`backup-verify.yml`](#backup-verifyyml) — Backup Restore Verification · schedule:
- [`battle_test.yml`](#battle_testyml) — Real-Time Battle Test - Eliminate Losers, Optimize Winners · schedule,push,workflow_dispatch
- [`battleground-mass-backtest-part2.yml`](#battleground-mass-backtest-part2yml) — Battleground Mass Backtest (Part 2 - Babies) · workflow_dispatch:
- [`battleground-mass-backtest.yml`](#battleground-mass-backtestyml) — Battleground Mass Backtest · workflow_dispatch:
- [`benchmark-comparison.yml`](#benchmark-comparisonyml) — Benchmark Comparison  Daily · schedule:
- [`bestiejob-page-qa.yml`](#bestiejob-page-qayml) — BESTIEJOB page QA · pull_request:
- [`beta-portfolio-refresh.yml`](#beta-portfolio-refreshyml) — Beta Portfolio Refresh (monthly) · schedule:
- [`blacklist-reconciler.yml`](#blacklist-reconcileryml) — Blacklist Reconciler (cross-check vs live systems) · schedule:
- [`bond-agent.yml`](#bond-agentyml) — Bond Agent · schedule:
- [`branch-large-file-dup-guard.yml`](#branch-large-file-dup-guardyml) — Branch Large File Duplicate Guard · schedule,workflow_dispatch
- [`breakout-arena.yml`](#breakout-arenayml) — Breakout Arena  3 Approaches · schedule:
- [`bt-backtest-trades-sync.yml`](#bt-backtest-trades-syncyml) — bt_backtest_trades cross-DB sync (DRAFT) · workflow_dispatch:
- [`buy-now-analysis.yml`](#buy-now-analysisyml) — Buy Now Analysis & Tracking · schedule:
- [`cftc-cot-refresh.yml`](#cftc-cot-refreshyml) — CFTC COT Refresh · schedule:
- [`check-streamer-status.yml`](#check-streamer-statusyml) — Check Streamer Live Status · schedule:
- [`ci-tests.yml`](#ci-testsyml) — CI Tests · —
- [`ci.yml`](#ciyml) — CI · —
- [`claude-gainer-ml-live.yml`](#claude-gainer-ml-liveyml) — Claude Gainer ML  Live Scanner · schedule:
- [`claude-gainer-short-term.yml`](#claude-gainer-short-termyml) — Claude Gainer Short-Term Predictor · schedule:
- [`claude-gainer-tracker.yml`](#claude-gainer-trackeryml) — Claude Code Gainer ML Tracker · schedule:
- [`claudes-test-portfolios.yml`](#claudes-test-portfoliosyml) — Claude's Test - Portfolio Manager · schedule:
- [`clean-ledger-v2-rebuild.yml`](#clean-ledger-v2-rebuildyml) — Clean Ledger v2 Rebuild · schedule:
- [`clear-channel-command.yml`](#clear-channel-commandyml) — Clear Channel Command · workflow_dispatch:
- [`closed-picks-command.yml`](#closed-picks-commandyml) — Closed Picks Command · workflow_dispatch:
- [`coinglass-scanner.yml`](#coinglass-scanneryml) — Coinglass DNA Scanner · schedule:
- [`commodities-agent.yml`](#commodities-agentyml) — Commodities Agent · schedule:
- [`conflict-marker-check.yml`](#conflict-marker-checkyml) — Conflict Marker Check · —
- [`consensus-outcome-tracker.yml`](#consensus-outcome-trackeryml) — Consensus Outcome Tracker · schedule:
- [`contested-pick-checker.yml`](#contested-pick-checkeryml) — Contested Pick Checker (Claude vs Antigravity) · schedule:
- [`continuous-improvement-monitor.yml`](#continuous-improvement-monitoryml) — Continuous Improvement Monitor · schedule:
- [`conviction-picks.yml`](#conviction-picksyml) — Conviction Picks Ultra-Selective Discord Alert · workflow_dispatch:
- [`copy-trader-forward-test.yml`](#copy-trader-forward-testyml) — Copy Trader Forward Test · schedule:
- [`copy-trader-intelligence.yml`](#copy-trader-intelligenceyml) — Copy Trader Intelligence  Scrape + Analyze + Track · schedule:
- [`copytrader-tracker.yml`](#copytrader-trackeryml) — Copy Trader Portfolio Tracker · schedule:
- [`correlation-monitor.yml`](#correlation-monitoryml) — Cross-Asset Correlation Monitor · schedule:
- [`cross-aggregator.yml`](#cross-aggregatoryml) — Cross-System Signal Aggregator · schedule:
- [`cross-db-audit.yml`](#cross-db-audityml) — Cross-DB Strategy Consistency Audit · schedule:
- [`crypto-intraday-sim.yml`](#crypto-intraday-simyml) — crypto intraday sim · schedule:
- [`crypto-ml-tracker.yml`](#crypto-ml-trackeryml) — Crypto Gainer ML Live Tracker · schedule:
- [`crypto-ohlcv-refresh.yml`](#crypto-ohlcv-refreshyml) — crypto-ohlcv refresh · —
- [`crypto-smart-picks.yml`](#crypto-smart-picksyml) — CRYPTO SMART PICKS - Portfolio A/B/C/D Scanner · schedule:
- [`crypto-test-portfolios.yml`](#crypto-test-portfoliosyml) — Crypto Test Portfolios · schedule:
- [`crypto-winner-scan.yml`](#crypto-winner-scanyml) — Crypto Winner Scanner  Auto Scan · schedule:
- [`daily-feed-summary.yml`](#daily-feed-summaryyml) — Daily Feed Summary · schedule:
- [`daily-miracle-scan.yml`](#daily-miracle-scanyml) — Daily Miracle DayTrades Scan · schedule:
- [`daily-picks-snapshot.yml`](#daily-picks-snapshotyml) — Daily Picks Snapshot  Crypto, Forex & Stocks · schedule:
- [`daily-prices-yf-refresh.yml`](#daily-prices-yf-refreshyml) — Daily Prices yfinance Refresh · schedule:
- [`daily-scrutiny-engine.yml`](#daily-scrutiny-engineyml) — Daily Per-Class Scrutiny Engine · schedule:
- [`daily-stock-refresh.yml`](#daily-stock-refreshyml) — Daily Stock Data Refresh · schedule:
- [`daily-top-picks-filter.yml`](#daily-top-picks-filteryml) — Daily Top-Picks Filter · schedule:
- [`daily_runs.yml`](#daily_runsyml) — Daily Runs · schedule:
- [`darwin-evolution.yml`](#darwin-evolutionyml) — DARWIN ENGINE - DNA Evolution Pipeline · schedule:
- [`dashboard-pick-trader.yml`](#dashboard-pick-traderyml) — Dashboard Pick Trader · schedule:
- [`data-pipeline-test.yml`](#data-pipeline-testyml) — Data Pipeline Reliability Test · schedule:
- [`db-backup-email.yml`](#db-backup-emailyml) — FINDTORONTOEVENTS.CA Database Backups · schedule:
- [`db-credentials-test.yml`](#db-credentials-testyml) — DB Credentials Test · workflow_dispatch:
- [`db-freshness-guardian.yml`](#db-freshness-guardianyml) — DB Freshness Guardian · schedule:
- [`db-password-leak-guard.yml`](#db-password-leak-guardyml) — DB Password Leak Guard · pull_request:
- [`db-sync-bidirectional.yml`](#db-sync-bidirectionalyml) — DB Sync: Bi-directional User Data · schedule:
- [`db-sync-to-mirror.yml`](#db-sync-to-mirroryml) — DB Sync: findtorontoevents.ca  torontoevent.net · schedule:
- [`deals-refresh.yml`](#deals-refreshyml) — Deals & Freebies  Verify & Refresh · schedule:
- [`decile-separation-test.yml`](#decile-separation-testyml) — Decile Separation Test · schedule:
- [`deploy-alpha-dashboard.yml`](#deploy-alpha-dashboardyml) — Deploy Alpha Engine Dashboard · push:
- [`deploy-battleground-ftp.yml`](#deploy-battleground-ftpyml) — Deploy Battleground to FTP · push:
- [`deploy-bestiejob-page.yml`](#deploy-bestiejob-pageyml) — Deploy BESTIEJOB page · workflow_dispatch:
- [`deploy-competition-to-site.yml`](#deploy-competition-to-siteyml) — Deploy Competition to Live Site · push:
- [`deploy-fc-api-env-godaddy.yml`](#deploy-fc-api-env-godaddyyml) — Deploy fc/api/.env to GoDaddy (torontoevent.net) · workflow_dispatch:
- [`deploy-fc-api-hotfix.yml`](#deploy-fc-api-hotfixyml) — Deploy FC API Hotfix (3 domains) · workflow_dispatch:
- [`deploy-fc-frontend.yml`](#deploy-fc-frontendyml) — Deploy FavCreators Frontend (/fc/) · push:
- [`deploy-findcryptopairs-ftp.yml`](#deploy-findcryptopairs-ftpyml) — Deploy FindCryptoPairs to FTP · push:
- [`deploy-friendtracker.yml`](#deploy-friendtrackeryml) — Deploy FriendTracker · push:
- [`deploy-fte-events-json.yml`](#deploy-fte-events-jsonyml) — Deploy findtorontoevents.ca next/events.json · workflow_dispatch:
- [`deploy-fte-index.yml`](#deploy-fte-indexyml) — Deploy findtorontoevents.ca core site · workflow_dispatch:
- [`deploy-fte-integrations.yml`](#deploy-fte-integrationsyml) — Deploy findtorontoevents.ca integrations page · workflow_dispatch:
- [`deploy-movies-status-oracle.yml`](#deploy-movies-status-oracleyml) — Deploy MOVIESHOWS3 Status Oracle (one file) · workflow_dispatch:
- [`deploy-movieshows-all.yml`](#deploy-movieshows-allyml) — Deploy MOVIESHOWS2 + MOVIESHOWS3 (All 3 Domains) · workflow_dispatch:
- [`deploy-movieshows2.yml`](#deploy-movieshows2yml) — Deploy MOVIESHOWS2 API · workflow_dispatch:
- [`deploy-movieshows3-hotfix.yml`](#deploy-movieshows3-hotfixyml) — Deploy MOVIESHOWS3 Hotfix · workflow_dispatch:
- [`deploy-riseoftheclaw.yml`](#deploy-riseoftheclawyml) — Deploy Rise of the Claw Dashboard · schedule,workflow_dispatch
- [`deploy-vetted-picks.yml`](#deploy-vetted-picksyml) — Deploy Vetted Master-Picks · workflow_dispatch:
- [`discord-bot.yml`](#discord-botyml) — Discord Bot  Persistent · workflow_dispatch:
- [`discord-heartbeat.yml`](#discord-heartbeatyml) — Discord Channel Heartbeat · schedule:
- [`discord-token-selftest.yml`](#discord-token-selftestyml) — Discord Token Selftest · workflow_dispatch:
- [`discord_status.yml`](#discord_statusyml) — ANTIGRAVITY ML  Hourly Discord Status + Picks (DISABLED) · schedule:
- [`dna-mutation-cycle.yml`](#dna-mutation-cycleyml) — DNA Mutation Cycle · schedule:
- [`dna_strategy_pipeline.yml`](#dna_strategy_pipelineyml) — DNA Strategy Pipeline · push:
- [`dxy-state-update.yml`](#dxy-state-updateyml) — DXY State Update · schedule:
- [`dynamic-alpha-engine.yml`](#dynamic-alpha-engineyml) — ALPHA ENGINE - Dynamic Runner (Cloud or Local) · schedule:
- [`dynamic-universe.yml`](#dynamic-universeyml) — Dynamic Universe Scanner · schedule:
- [`edge-decay-check.yml`](#edge-decay-checkyml) — Edge decay monitor · —
- [`edge-stability-daily.yml`](#edge-stability-dailyyml) — Edge stability refresh · —
- [`edge-stability-refresh.yml`](#edge-stability-refreshyml) — Edge stability refresh · —
- [`ema-retracement-scan.yml`](#ema-retracement-scanyml) — EMA Retracement Mean Reversion Scanner · schedule:
- [`enhanced-ml-crypto.yml`](#enhanced-ml-cryptoyml) — Enhanced ML Crypto Train & Predict · schedule,workflow_dispatch
- [`eq-forward-tracker.yml`](#eq-forward-trackeryml) — EQ forward tracker (EQ-04/EQ-05) · schedule:
- [`equities-agent.yml`](#equities-agentyml) — Equities & Stocks Agent · schedule:
- [`etf-agent.yml`](#etf-agentyml) — ETF Agent · schedule:
- [`etf-bond-scanner.yml`](#etf-bond-scanneryml) — ETF & Bond Scanner · schedule:
- [`etf-forward-tracker.yml`](#etf-forward-trackeryml) — ETF forward tracker (ET-02/03/04/05/07) · schedule:
- [`etf-trend-forward-month-end.yml`](#etf-trend-forward-month-endyml) — ETF Trend Forward Clock (month-end) · schedule:
- [`fast-stocks-competition.yml`](#fast-stocks-competitionyml) — Fast Stocks Competition  High Frequency Scanner · workflow_dispatch
- [`fc-crypto-pro.yml`](#fc-crypto-proyml) — FC-CRYPTO PRO Top Actionable Picks · workflow_dispatch:
- [`feature-signals-hourly.yml`](#feature-signals-hourlyyml) — Feature Signals — Non-LLM Emitters · schedule:
- [`feature-stability-check.yml`](#feature-stability-checkyml) — Feature Stability Check (Weekly) · schedule:
- [`feed-health.yml`](#feed-healthyml) — Feed Health Check · schedule:
- [`fetch-movies-v3.yml`](#fetch-movies-v3yml) — Refresh Movies Databases (50webs + GoDaddy) · schedule:
- [`fetch-movies.yml`](#fetch-moviesyml) — Fetch New Movies & TV Shows (Manual) · workflow_dispatch:
- [`fix-battleground.yml`](#fix-battlegroundyml) — Fix Battleground Deployment · workflow_dispatch:
- [`fix-ghost-cards.yml`](#fix-ghost-cardsyml) — Fix Ghost Cards & Thumbnails  All Sites · workflow_dispatch:
- [`forex-agent.yml`](#forex-agentyml) — Forex Agent · schedule:
- [`forex-smart-picks.yml`](#forex-smart-picksyml) — Forex Smart Picks Scanner · schedule:
- [`forward-benchmark-ledger.yml`](#forward-benchmark-ledgeryml) — Forward Benchmark Ledger Refresh (Daily) · —
- [`forward-ledger-sync.yml`](#forward-ledger-syncyml) — Forward Ledger — daily sync · schedule:
- [`forward-observations-ingest.yml`](#forward-observations-ingestyml) — forward observations ingest · schedule:
- [`forward-signal-scanner.yml`](#forward-signal-scanneryml) — Forward Signal Scanner · schedule:
- [`forward-test-new-strategies.yml`](#forward-test-new-strategiesyml) — Forward-Test New Strategies Tracker · schedule:
- [`forward-tracking-v2.yml`](#forward-tracking-v2yml) — Forward Trade Tracking v2 · schedule:
- [`forward_test.yml`](#forward_testyml) — Forward Test - Strategy Validation · schedule:
- [`fred-macro-refresh.yml`](#fred-macro-refreshyml) — FRED Macro Refresh · schedule:
- [`funding-rate-collector.yml`](#funding-rate-collectoryml) — Funding-Rate Archive Collector · schedule:
- [`futures-agent.yml`](#futures-agentyml) — Futures Agent · schedule:
- [`fx-cost-overlap.yml`](#fx-cost-overlapyml) — fx-cost-overlap · schedule:
- [`gainer-predictor.yml`](#gainer-predictoryml) — Gainer Predictor Scanner · schedule:
- [`gate-config-emit.yml`](#gate-config-emityml) — Gate Config Emit · push:
- [`genome-daily-pipeline.yml`](#genome-daily-pipelineyml) — DNA Genome Daily Pipeline · push:
- [`genome-evolution.yml`](#genome-evolutionyml) — Strategy Genome Evolution · schedule:
- [`gha-failure-digest.yml`](#gha-failure-digestyml) — GHA Failure Digest · schedule:
- [`gha-health-audit.yml`](#gha-health-audityml) — gha-health-audit · workflow_dispatch:
- [`gha-quality-framework.yml`](#gha-quality-frameworkyml) — gha-quality-framework · workflow_dispatch:
- [`gha-queue-audit.yml`](#gha-queue-audityml) — GHA queue & duration audit · schedule:
- [`gha-scan-job.yml`](#gha-scan-jobyml) — GHA scan job (reusable) · workflow_call:
- [`gha-skipped-run-gate.yml`](#gha-skipped-run-gateyml) — GHA Skipped-Run Gate · schedule:
- [`gha-stale-workflows-audit.yml`](#gha-stale-workflows-audityml) — GHA stale workflows audit · schedule:
- [`gha-summary-report.yml`](#gha-summary-reportyml) — gha-summary-report · workflow_dispatch:
- [`gha-workflow-audit.yml`](#gha-workflow-audityml) — gha-workflow-audit · workflow_dispatch:
- [`gha-workflow-census.yml`](#gha-workflow-censusyml) — GHA Workflow Census · schedule:
- [`ghcopilot-paper-monitor.yml`](#ghcopilot-paper-monitoryml) — GHCOPILOT prospective paper monitor · schedule:
- [`goldmine-tracker.yml`](#goldmine-trackeryml) — Goldmine Tracker - Archive & Maintain · schedule:
- [`growth-stock-screener-daily.yml`](#growth-stock-screener-dailyyml) — Growth Stock Screener Daily · —
- [`guard-bare-git-add.yml`](#guard-bare-git-addyml) — guard-bare-git-add · push:
- [`guard-ops-workflows.yml`](#guard-ops-workflowsyml) — guard-ops-workflows · push:
- [`h004-backtest.yml`](#h004-backtestyml) — H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) · schedule,workflow_dispatch
- [`h103-forward-logger.yml`](#h103-forward-loggeryml) — H-103 Forward Logger · schedule:
- [`hc-parity.yml`](#hc-parityyml) — HC Evaluator Parity Test · schedule:
- [`hierarchical-bayes.yml`](#hierarchical-bayesyml) — Hierarchical Bayesian Edge Update · schedule:
- [`hindsight-learner.yml`](#hindsight-learneryml) — Hindsight Learner  Hourly Winner Analysis · schedule:
- [`hoffman-tracker.yml`](#hoffman-trackeryml) — Hoffman IRB Strategy Tracker · schedule:
- [`honest-kill-switch.yml`](#honest-kill-switchyml) — Honest Kill Switch · schedule:
- [`hourly-master-picks.yml`](#hourly-master-picksyml) — Hourly Master Picks to Discord · schedule:
- [`hub-sync.yml`](#hub-syncyml) — Hub Data Sync · schedule:
- [`hypothesis-registry-guard.yml`](#hypothesis-registry-guardyml) — hypothesis-registry-guard · push:
- [`hyro-bridge-regen.yml`](#hyro-bridge-regenyml) — Hyro Quan Bridge Regen · —
- [`hyro-daily.yml`](#hyro-dailyyml) — Hyro daily (filter + backtest) · —
- [`incidents-enhancements-nightly.yml`](#incidents-enhancements-nightlyyml) — Incidents + Enhancements — Nightly Page Render · schedule:
- [`incubator-pipeline.yml`](#incubator-pipelineyml) — Incubator Pipeline  Strategy Graduation · schedule:
- [`incubator-strategies.yml`](#incubator-strategiesyml) — ALPHA ENGINE - Incubator Strategies · schedule:
- [`index-creator-content.yml`](#index-creator-contentyml) — Index All Creator Content · schedule:
- [`insider-trades-refresh.yml`](#insider-trades-refreshyml) — Insider Trades Refresh · schedule:
- [`kalshi-snapshot.yml`](#kalshi-snapshotyml) — Kalshi snapshot (sports markets cache) · schedule:
- [`kimi-feb172026-live.yml`](#kimi-feb172026-liveyml) — KIMI_FEB172026 - Live Trading System · schedule,workflow_dispatch
- [`kimi-fetch-movies.yml`](#kimi-fetch-moviesyml) — Kimi Fetch Movies/TV (Manual) · workflow_dispatch:
- [`kimi-goldmine-collector.yml`](#kimi-goldmine-collectoryml) — KIMI Goldmine Data Collection · schedule:
- [`live-monitor-refresh.yml`](#live-monitor-refreshyml) — Live Trading Monitor  Auto Refresh · schedule:
- [`live_spike_trading.yml`](#live_spike_tradingyml) — LIVE SPIKE TRADING - Autonomous Crypto Monitor · schedule:
- [`live_tracker.yml`](#live_trackeryml) — Live Picks Tracker · workflow_dispatch:
- [`live_trading.yml`](#live_tradingyml) — Live Trading Bot · schedule:
- [`live_trading_canada.yml`](#live_trading_canadayml) — Live Trading Bot - Canada Edition · schedule:
- [`low-score-tracker.yml`](#low-score-trackeryml) — Low-Score Winner Tracker · schedule:
- [`luxalgo-signals.yml`](#luxalgo-signalsyml) — LuxAlgo Signal Generator · schedule:
- [`macd-rsi-m048-shadow-daily.yml`](#macd-rsi-m048-shadow-dailyyml) — macd_rsi_m048 Shadow Generator · schedule:
- [`market_beating.yml`](#market_beatingyml) — Market Beating System - Crypto & Forex Priority · schedule,push,workflow_dispatch
- [`masking-policy-lint.yml`](#masking-policy-lintyml) — masking-policy-lint · pull_request:
- [`master-automation-scheduler.yml`](#master-automation-scheduleryml) — Master Automation Scheduler · schedule:
- [`master-picks-health.yml`](#master-picks-healthyml) — Master-Picks Health Score · schedule:
- [`mega-mutation-tracker.yml`](#mega-mutation-trackeryml) — Mega Mutation Live Tracker · schedule:
- [`meme-scanner-v2.yml`](#meme-scanner-v2yml) — Meme Coin Scanner v2  Fixed & Monitored · schedule:
- [`meme-scanner.yml`](#meme-scanneryml) — Meme Coin Scanner Auto Scan & Resolve · schedule:
- [`mercury2-retrain.yml`](#mercury2-retrainyml) — Mercury 2  Weekly Retrain · schedule:
- [`mercury2-scan.yml`](#mercury2-scanyml) — Mercury 2  Signal Scanner · schedule,workflow_dispatch
- [`meta-strategy.yml`](#meta-strategyyml) — Meta-Strategy Permutation Engine · schedule:
- [`mirror-site.yml`](#mirror-siteyml) — Mirror: findtorontoevents.ca  torontoevent.net · schedule:
- [`missed-opportunity-scan.yml`](#missed-opportunity-scanyml) — Missed Opportunity Analyzer Hourly Self-Improvement · schedule:
- [`ml-battleground-f.yml`](#ml-battleground-fyml) — ML Battleground System F (Claws of Doom) · schedule,workflow_dispatch
- [`ml-battleground-retrain.yml`](#ml-battleground-retrainyml) — ML Battleground Daily Retrain · schedule:
- [`ml-feedback-loop.yml`](#ml-feedback-loopyml) — ML Feedback Loop · schedule:
- [`ml-feedback-retrain.yml`](#ml-feedback-retrainyml) — ML Feedback Retrain  Learn from Closed Trades · schedule:
- [`ml-forward-test.yml`](#ml-forward-testyml) — ML Forward Test 1745 Models · schedule:
- [`ml-gatekeeper-train-ab.yml`](#ml-gatekeeper-train-abyml) — ML Gatekeeper Train A/B (Phase D) · schedule,workflow_dispatch
- [`ml-health-monitor.yml`](#ml-health-monitoryml) — ML System Health Monitor · schedule:
- [`ml-model-autotraining.yml`](#ml-model-autotrainingyml) — ML Model Auto-Training · schedule:
- [`ml-monthly-retrain.yml`](#ml-monthly-retrainyml) — ML Monthly Full Retrain · schedule:
- [`ml-staleness-watchdog.yml`](#ml-staleness-watchdogyml) — ML Model Staleness Watchdog · schedule:
- [`ml-strategy-reviver.yml`](#ml-strategy-reviveryml) — ML Strategy Reviver Bridge & Standalone · schedule:
- [`model-picks-emission.yml`](#model-picks-emissionyml) — Model Picks Emission (finpredict-v4 tactical allocation) · schedule:
- [`momentum-catcher.yml`](#momentum-catcheryml) — MOMENTUM CATCHER - Real-time Pump Detector · schedule:
- [`momentum-scanner.yml`](#momentum-scanneryml) — MOMENTUM SCALP SCANNER - Dynamic Universe Expansion · schedule:
- [`momentum-tracker.yml`](#momentum-trackeryml) — MOMENTUM TRACKER - Real-Time Gainer Scanner · schedule:
- [`money-ready-registry-gate.yml`](#money-ready-registry-gateyml) — Money-Ready Registry Gate · —
- [`money-ready-snapshot.yml`](#money-ready-snapshotyml) — Money-Ready Verdict Snapshot · schedule:
- [`monthly-calibrator-refit.yml`](#monthly-calibrator-refityml) — Monthly Confidence Calibrator Refit (M-060) · schedule:
- [`monthly-tournament.yml`](#monthly-tournamentyml) — Monthly DNA Tournament · schedule:
- [`multi-asset-scanner.yml`](#multi-asset-scanneryml) — Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities · schedule:
- [`mutation-analysis-report.yml`](#mutation-analysis-reportyml) — Mutation analysis report · —
- [`mutation-lab.yml`](#mutation-labyml) — Mutation Lab  Strategy Evolution Pipeline · schedule:
- [`mutation-lifecycle-runner.yml`](#mutation-lifecycle-runneryml) — Mutation Lifecycle Runner · schedule:
- [`mysql-stale-picks-resolver.yml`](#mysql-stale-picks-resolveryml) — MySQL Stale OPEN Picks Resolver · schedule:
- [`mysql-trading-sync.yml`](#mysql-trading-syncyml) — MySQL Trading Picks Sync · schedule:
- [`mysql_dedup_fix.yml`](#mysql_dedup_fixyml) — MySQL Dedup Fix · workflow_dispatch:
- [`news-video-healthcheck.yml`](#news-video-healthcheckyml) — \U0001F4FA News Video Health Check · schedule:
- [`no-stale-db-passwords.yml`](#no-stale-db-passwordsyml) — No stale DB passwords · pull_request:
- [`non-crypto-ab-test.yml`](#non-crypto-ab-testyml) — Non-Crypto A/B Portfolio Tracker · schedule:
- [`now-scanner.yml`](#now-scanneryml) — Rapid Fire - NOW Scanner · schedule:
- [`obi-snapshot.yml`](#obi-snapshotyml) — OBI Hourly Snapshot · schedule:
- [`operator-review-today.yml`](#operator-review-todayyml) — Operator Review — Manual Candidates daily snapshot · —
- [`ops-ftp-docroot-probe.yml`](#ops-ftp-docroot-probeyml) — Ops - FTP docroot probe (read-only) · workflow_dispatch:
- [`ops-ftp-docroot-test.yml`](#ops-ftp-docroot-testyml) — Ops - FTP docroot test (write probe, delete probe) · workflow_dispatch:
- [`ops-ftp-locate.yml`](#ops-ftp-locateyml) — Ops - FTP docroot locate (read-only) · workflow_dispatch:
- [`ops-ftp-matrix.yml`](#ops-ftp-matrixyml) — Ops - FTP credential matrix probe (read-only) · workflow_dispatch:
- [`ops-ftp-names.yml`](#ops-ftp-namesyml) — Ops - filename block test (write probes, delete probes) · workflow_dispatch:
- [`ops-ftp-php-test.yml`](#ops-ftp-php-testyml) — Ops - FTP php-serve test (write probe, delete probe) · workflow_dispatch:
- [`ops-htaccess-audit.yml`](#ops-htaccess-audityml) — Ops - htaccess audit (read-only) · workflow_dispatch:
- [`ops-log-audit.yml`](#ops-log-audityml) — Ops - sharded audit of all workflows (self-hosted) · push:
- [`optimize-score-thresholds.yml`](#optimize-score-thresholdsyml) — Optimize Score Thresholds · schedule:
- [`outcome-resolver.yml`](#outcome-resolveryml) — Outcome Resolver  Validate Unresolved Picks · schedule:
- [`overnight-mutations.yml`](#overnight-mutationsyml) — Overnight Mutations · workflow_dispatch:
- [`panel-filename-guard.yml`](#panel-filename-guardyml) — panel-filename-guard · push:
- [`paper-pilot-daily.yml`](#paper-pilot-dailyyml) — paper-pilot-daily · schedule:
- [`parquet-ingest.yml`](#parquet-ingestyml) — Parquet Data Ingestion · schedule:
- [`pead-shadow-collector.yml`](#pead-shadow-collectoryml) — H-002 PEAD Shadow Collector · schedule:
- [`peer-claim-verification.yml`](#peer-claim-verificationyml) — Peer claim verification (weekly) · schedule:
- [`penny-skyrocket-runner.yml`](#penny-skyrocket-runneryml) — Penny Skyrocket Detector · schedule:
- [`penny-stock-picks.yml`](#penny-stock-picksyml) — Penny Stock Daily Picks · schedule:
- [`php52-compat-lint.yml`](#php52-compat-lintyml) — PHP 5.2 Compatibility Lint · pull_request:
- [`php52-gate.yml`](#php52-gateyml) — PHP 5.2 gate (served surfaces) · pull_request:
- [`pick-data-quality-gate.yml`](#pick-data-quality-gateyml) — Pick Data Quality Gate · schedule:
- [`pick-flow-snapshot-fast.yml`](#pick-flow-snapshot-fastyml) — Pick Flow Snapshot (Fast) · workflow_dispatch:
- [`pick-funnel-nightly.yml`](#pick-funnel-nightlyyml) — Pick Funnel — nightly · schedule:
- [`pick-monitor-30min.yml`](#pick-monitor-30minyml) — Pick Monitor & Price Validator (30min) · schedule:
- [`picks-now-live-pnl.yml`](#picks-now-live-pnlyml) — Picks-Now Live PnL (hourly) · schedule:
- [`picks-now-refresh.yml`](#picks-now-refreshyml) — Picks NOW Refresh · schedule:
- [`picks_dispatch.yml`](#picks_dispatchyml) — Crypto Picks Dispatch · schedule:
- [`poc-picks-checkpoint.yml`](#poc-picks-checkpointyml) — POC Picks Checkpoint (2-week reminder) · schedule:
- [`pod-emission-audit.yml`](#pod-emission-audityml) — pod emission audit · schedule:
- [`pod-equity-breakout-emit.yml`](#pod-equity-breakout-emityml) — POD-EQUITY-BREAKOUT emitter · workflow_dispatch
- [`pod-h201-forward-clock.yml`](#pod-h201-forward-clockyml) — H-201 Pod Forward Clock · schedule:
- [`polymarket-signals.yml`](#polymarket-signalsyml) — Polymarket Prediction Market Signals (Multi-Asset) · schedule:
- [`populate-alpha-macro-daily.yml`](#populate-alpha-macro-dailyyml) — Populate alpha_macro Daily · schedule,workflow_dispatch
- [`portfolio-tracker.yml`](#portfolio-trackeryml) — portfolio-tracker · schedule:
- [`portfolio-trackers.yml`](#portfolio-trackersyml) — Portfolio Trackers (Real Money + Theory) · schedule:
- [`pre-spike-scan.yml`](#pre-spike-scanyml) — Pre-Spike Early Warning · schedule:
- [`prediction-market-agents.yml`](#prediction-market-agentsyml) — Prediction Market Agents · schedule:
- [`prediction-quality-tracker.yml`](#prediction-quality-trackeryml) — Prediction Quality Tracker · schedule:
- [`protected-path-guard.yml`](#protected-path-guardyml) — Protected Path Guard · push:
- [`proven-strategies-scanner.yml`](#proven-strategies-scanneryml) — Proven Strategies Scanner · schedule:
- [`provenance-verify.yml`](#provenance-verifyyml) — provenance-verify · schedule:
- [`prune-strategy-performance.yml`](#prune-strategy-performanceyml) — Prune strategy_performance.json (30d) · schedule:
- [`qa-market-validation.yml`](#qa-market-validationyml) — QA Market Validation · schedule:
- [`quan-engine-live.yml`](#quan-engine-liveyml) — QUAN ENGINE - Live Autonomous Scanner · schedule:
- [`quant-auditor-deep-nightly.yml`](#quant-auditor-deep-nightlyyml) — Quant Auditor (deep nightly) · —
- [`quant-auditor-fast-pr.yml`](#quant-auditor-fast-pryml) — Quant Auditor (fast PR check) · —
- [`quick-guess-ml.yml`](#quick-guess-mlyml) — Quick Guess ML Agent · schedule:
- [`rapid-validation-CLAUDECODE_Feb152026.yml`](#rapid-validation-claudecode_feb152026yml) — Rapid Validation Engine · schedule:
- [`real_2hour_challenge.yml`](#real_2hour_challengeyml) — REAL 2-HOUR CHALLENGE - Live Market Data · workflow_dispatch
- [`realtime-challenge.yml`](#realtime-challengeyml) — realtime-challenge · schedule:
- [`recommended-portfolio.yml`](#recommended-portfolioyml) — Recommended Portfolio Generator · schedule:
- [`refresh-creator-updates.yml`](#refresh-creator-updatesyml) — Refresh Creator Updates · schedule:
- [`refresh-top-movies.yml`](#refresh-top-moviesyml) — Refresh Top Movies Data · schedule:
- [`regime-detector.yml`](#regime-detectoryml) — Daily Regime Detection + Position Sizing · schedule:
- [`regime-terminal.yml`](#regime-terminalyml) — Regime Terminal  HMM Live Scanner · schedule:
- [`research-orchestrator.yml`](#research-orchestratoryml) — Research Orchestrator (weekly) · —
- [`resolver-step5-6-backfill.yml`](#resolver-step5-6-backfillyml) — Resolver Step 5-6 — at_raw_picks Backfill · workflow_dispatch:
- [`resolver-step7-apply.yml`](#resolver-step7-applyyml) — Resolver Step 7 — active_picks_sync APPLY · workflow_dispatch:
- [`riseoftheclaw-weekly-backtest.yml`](#riseoftheclaw-weekly-backtestyml) — [RiseOfTheClaw] Weekly Backtest + Elimination · schedule:
- [`robust-edge-miner.yml`](#robust-edge-mineryml) — robust-edge-miner · —
- [`rsi5070-forward-snapshot.yml`](#rsi5070-forward-snapshotyml) — rsi5070 Forward-Test Snapshot (Daily) · —
- [`runner-smoke-test-linux.yml`](#runner-smoke-test-linuxyml) — Runner Smoke Test (Linux) · workflow_dispatch:
- [`runner-smoke-test.yml`](#runner-smoke-testyml) — RUNNER SMOKE TEST (temporary) · workflow_dispatch:
- [`schema-drift-audit.yml`](#schema-drift-audityml) — Schema Drift Audit · schedule:
- [`schema-drift-watchdog.yml`](#schema-drift-watchdogyml) — Schema Drift Watchdog · schedule:
- [`scrape-events.yml`](#scrape-eventsyml) — Scrape events · workflow_dispatch:
- [`sec-edgar-fetch.yml`](#sec-edgar-fetchyml) — SEC EDGAR  Insider Trades & 13F Holdings · schedule:
- [`secret-rotation-reminder.yml`](#secret-rotation-reminderyml) — Secret Rotation Reminder · schedule:
- [`secret-scan.yml`](#secret-scanyml) — Secret Scan (M-043) · —
- [`self_optimizing_trading.yml`](#self_optimizing_tradingyml) — Self-Optimizing Trading Bot - Auto-Validates & Tweaks · schedule,push,workflow_dispatch
- [`send-accountability-reminders.yml`](#send-accountability-remindersyml) — Send Accountability Reminders · schedule:
- [`sidecar-status-update.yml`](#sidecar-status-updateyml) — Sidecar Status Markdown Update · schedule:
- [`sign-coherence-gate.yml`](#sign-coherence-gateyml) — Sign-Coherence Gate · schedule:
- [`signal-engine.yml`](#signal-engineyml) — Crypto Signal Engine · schedule:
- [`signal-integrator.yml`](#signal-integratoryml) — Signal Integrator - Isolated Source Aggregator · schedule:
- [`signal-quality-monitor.yml`](#signal-quality-monitoryml) — Signal Quality Monitor · schedule:
- [`signal-recorder.yml`](#signal-recorderyml) — Signal Recorder · schedule:
- [`signal_tracking.yml`](#signal_trackingyml) — Signal Tracking & Validation - Beat the Market · schedule,push,workflow_dispatch
- [`simulation-picks-resolver.yml`](#simulation-picks-resolveryml) — AI Hedge Fund Simulation — Weekly Pick Resolution · schedule:
- [`skyrocket-detector.yml`](#skyrocket-detectoryml) — Skyrocket Detector  Live Scanner · schedule:
- [`sleeve-daily.yml`](#sleeve-dailyyml) — sleeve daily marks · schedule:
- [`smart-money-tracker.yml`](#smart-money-trackeryml) — \U0001F9E0 Smart Money Intelligence · schedule:
- [`smart-picks-tracker.yml`](#smart-picks-trackeryml) — Smart Picks Tracker · schedule:
- [`social-prediction-tracker.yml`](#social-prediction-trackeryml) — Social Media Prediction Tracker · schedule:
- [`social_investigation.yml`](#social_investigationyml) — Social Media Algo Trader Investigation · schedule,workflow_dispatch
- [`specialized-scanners.yml`](#specialized-scannersyml) — Specialized Scanners - Rocket, Short Engine, TSMOM · schedule:
- [`spike-scanner.yml`](#spike-scanneryml) — Spike Scanner · schedule:
- [`sports-betting-refresh.yml`](#sports-betting-refreshyml) — Sports Betting  Odds Refresh & Auto-Settle · workflow_dispatch
- [`sports-data-snapshots.yml`](#sports-data-snapshotsyml) — Sports data snapshots · workflow_dispatch
- [`sports-forensics-weekly.yml`](#sports-forensics-weeklyyml) — Sports Forensics Weekly · workflow_dispatch
- [`sports-prediction-market-sync.yml`](#sports-prediction-market-syncyml) — Sports Prediction Market Sync · workflow_dispatch
- [`sports-smoke-and-e2e.yml`](#sports-smoke-and-e2eyml) — Sports endpoint smoke + Playwright · pull_request:
- [`spy-data-refresh.yml`](#spy-data-refreshyml) — SPY 20d Return Refresh · schedule:
- [`stale-branch-cleanup.yml`](#stale-branch-cleanupyml) — Stale Branch Cleanup · schedule:
- [`statistical_validation.yml`](#statistical_validationyml) — Statistical Rigor Validation - Thousands of Signals · schedule,workflow_dispatch
- [`stock-picks-writer.yml`](#stock-picks-writeryml) — stock_picks writer (legacy table backfill) · schedule:
- [`stocks-daily-stocksunify.yml`](#stocks-daily-stocksunifyyml) — STOCKSUNIFY Daily Stock Picks · schedule:
- [`stocks-daily.yml`](#stocks-dailyyml) — Daily Stock Picks Generator (STOCKSUNIFY) · schedule:
- [`stocksunify2-ledger-port.yml`](#stocksunify2-ledger-portyml) — STOCKSUNIFY2 Ledger Port (in-repo) · schedule:
- [`stocksunify2-pull.yml`](#stocksunify2-pullyml) — STOCKSUNIFY2 daily-stocks sync (in-repo ledger) · schedule:
- [`strategy-exploration.yml`](#strategy-explorationyml) — Strategy Exploration (Scheduled) · schedule:
- [`strategy-forward-tester.yml`](#strategy-forward-testeryml) — Strategy Forward Tester · schedule:
- [`strategy-funnel-hourly.yml`](#strategy-funnel-hourlyyml) — Strategy Funnel Hourly Refresh · schedule:
- [`strategy-health-monitor.yml`](#strategy-health-monitoryml) — Strategy Health Monitor · schedule:
- [`strategy-health-report.yml`](#strategy-health-reportyml) — Strategy Health Report · schedule:
- [`strategy-hub-db-publish.yml`](#strategy-hub-db-publishyml) — strategy-hub-db-publish · schedule:
- [`strategy-perf-by-class-rebuild.yml`](#strategy-perf-by-class-rebuildyml) — Strategy Perf By Class Rebuild · schedule:
- [`strategy-performance-no-regression.yml`](#strategy-performance-no-regressionyml) — strategy_performance.json no-regression guard · pull_request:
- [`strategy-tribunal.yml`](#strategy-tribunalyml) — Strategy Kill Tribunal · schedule:
- [`sustained-gainer-scan.yml`](#sustained-gainer-scanyml) — Sustained Gainer Confluence Scanner · schedule:
- [`swarm-janitor.yml`](#swarm-janitoryml) — swarm-janitor · schedule:
- [`swarm-pick-review.yml`](#swarm-pick-reviewyml) — Swarm Pick Review (resolve + weekly + patterns + tournament promotion) · schedule:
- [`swarm-sync-v2.yml`](#swarm-sync-v2yml) — Swarm State Sync · schedule:
- [`swing_screener_daily.yml`](#swing_screener_dailyyml) — UEPS Swing Screener Daily · —
- [`system-health-check.yml`](#system-health-checkyml) — System Health Check · schedule:
- [`taste-profile-scan.yml`](#taste-profile-scanyml) — Taste Profile Scanner · workflow_dispatch:
- [`test-fast.yml`](#test-fastyml) — Test Fast Variants · workflow_dispatch:
- [`test-portfolios.yml`](#test-portfoliosyml) — Test Portfolios  Hourly Strategy Validation · schedule:
- [`top-gainers-scan.yml`](#top-gainers-scanyml) — Top Gainers Spike Scanner · schedule:
- [`torontoevent-algorithm-refresh.yml`](#torontoevent-algorithm-refreshyml) — [torontoevent.net] Algorithm Competition Refresh · schedule:
- [`torontoevent-backtest-and-deploy.yml`](#torontoevent-backtest-and-deployyml) — [torontoevent.net] Run Backtests & Deploy Dashboards · schedule:
- [`torontoevent-deploy-competition.yml`](#torontoevent-deploy-competitionyml) — [torontoevent.net] Deploy Competition to Live Site · push:
- [`torontoevent-deploy-live-monitor.yml`](#torontoevent-deploy-live-monitoryml) — [torontoevent.net] Deploy Live Monitor APIs · push:
- [`torontoevent-deploy-riseoftheclaw.yml`](#torontoevent-deploy-riseoftheclawyml) — [torontoevent.net] Deploy Rise of the Claw · schedule:
- [`torontoevent-goldmine-tracker.yml`](#torontoevent-goldmine-trackeryml) — [torontoevent.net] Goldmine Tracker - Archive & Maintain · schedule:
- [`torontoevent-rapid-validation.yml`](#torontoevent-rapid-validationyml) — [torontoevent.net] Rapid Validation Engine · schedule:
- [`torontoevent-spike-scanner.yml`](#torontoevent-spike-scanneryml) — [torontoevent.net] Spike Scanner · schedule:
- [`track-quick-picks.yml`](#track-quick-picksyml) — Track Quick Pick Portfolios · schedule:
- [`traditional-test-portfolios.yml`](#traditional-test-portfoliosyml) — Traditional Test Portfolios (5-8) · schedule:
- [`tribunal-runtime-gate.yml`](#tribunal-runtime-gateyml) — Tribunal Runtime Gate · —
- [`tv-paper-tpsl-watchdog.yml`](#tv-paper-tpsl-watchdogyml) — TV Paper TP/SL Watchdog · schedule:
- [`tv-strategy-scanner.yml`](#tv-strategy-scanneryml) — TradingView Strategy Scanner · schedule:
- [`ueps-pick-runner.yml`](#ueps-pick-runneryml) — UEPS Pick Runner · —
- [`ueps_smoke_tests.yml`](#ueps_smoke_testsyml) — UEPS Smoke Tests · —
- [`universe-expander.yml`](#universe-expanderyml) — ALPHA ENGINE - Universe Expander · schedule:
- [`update-creator-news.yml`](#update-creator-newsyml) — Update Creator News · schedule:
- [`validate-hf-asset-class.yml`](#validate-hf-asset-classyml) — Validate HF by asset class · —
- [`validation-gates.yml`](#validation-gatesyml) — Validation Gates (P0.0h) · pull_request:
- [`value_resolver_quarterly.yml`](#value_resolver_quarterlyyml) — UEPS Value Resolver Quarterly · —
- [`value_screener_weekly.yml`](#value_screener_weeklyyml) — UEPS Value Screener Weekly · —
- [`verification-tests.yml`](#verification-testsyml) — Verification Tests · —
- [`verified-pilot-daily.yml`](#verified-pilot-dailyyml) — Verified pilot daily · schedule:
- [`volatile-alt-scanner.yml`](#volatile-alt-scanneryml) — VOLATILE ALT SCANNER Hyperliquid High-Vol Alts · schedule:
- [`walk-forward-backtest.yml`](#walk-forward-backtestyml) — Walk-Forward Backtest (Weekly) · schedule:
- [`walkforward-gate.yml`](#walkforward-gateyml) — walkforward-gate · pull_request:
- [`weekly-filter.yml`](#weekly-filteryml) — Weekly Real-Money Filter · schedule:
- [`weekly-scorecard.yml`](#weekly-scorecardyml) — weekly-scorecard · schedule:
- [`weekly-stock-simulation.yml`](#weekly-stock-simulationyml) — Weekly Exhaustive Stock Simulation · schedule:
- [`weekly-strategy-scorecard.yml`](#weekly-strategy-scorecardyml) — Weekly Strategy Scorecard · schedule:
- [`weekly_score_quartile_spread.yml`](#weekly_score_quartile_spreadyml) — Weekly score quartile spread · —
- [`what-worked-insights.yml`](#what-worked-insightsyml) — What Worked Active Picks Insights · schedule:
- [`winner-pattern-scanner.yml`](#winner-pattern-scanneryml) — Winner Pattern Precursor Scanner · schedule:
- [`won-pnl-contradiction-backfill.yml`](#won-pnl-contradiction-backfillyml) — Won PNL Contradiction Backfill · workflow_dispatch:
- [`workflow-lint.yml`](#workflow-lintyml) — Workflow lint (actionlint) · push:
- [`worldclass-intelligence.yml`](#worldclass-intelligenceyml) — World-Class Intelligence  Daily Pipeline · schedule:
- [`worldclass-pipeline.yml`](#worldclass-pipelineyml) — World-Class Algorithm Pipeline · schedule:
- [`wsl-runner-manager.yml`](#wsl-runner-manageryml) — WSL Runner Manager · workflow_dispatch:

## Workflows

### `2hour_challenge.yml`

- **Name:** 2hour-challenge
- **Triggers:** workflow_dispatch:
- **Cron:** `5 12 * * 1-5`
- **Jobs:** `execute-challenge`
- **Scripts:** `.github/scripts/safe_push.sh`, `real_2hour_challenge.py`
- **JSON I/O:** `REAL_CHALLENGE_RESULTS.json`

### `_dynamic-runner-template.yml`

- **Name:** Dynamic Runner Template
- **Triggers:** workflow_call:
- **Jobs:** `dynamic-job`

### `ab_analysis.yml`

- **Name:** A/B Analysis + Zero-PnL Audit
- **Triggers:** schedule:
- **Cron:** `16 5 * * *`
- **Jobs:** `ab-analysis`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/commodity_carry_momo.js`, `audit_dashboard/data/correlation_regime.js`, `audit_dashboard/data/cot_cl.js`, `audit_dashboard/data/cot_ct.js`, `audit_dashboard/data/cot_gc.js`, `audit_dashboard/data/cot_hg.js`, `audit_dashboard/data/cot_ng.js`, `audit_dashboard/data/cot_pa.js`, `audit_dashboard/data/cot_pl.js`, `audit_dashboard/data/cot_si.js`, `audit_dashboard/data/cot_step7_friction_adjusted_mc.js`, `audit_dashboard/data/cot_zc.js`, `audit_dashboard/data/cot_zs.js`, `audit_dashboard/data/cot_zw.js`, `audit_dashboard/data/system_pf_verification.js`, `audit_trail/data/zero_pnl_report.js`, `audit_trail/zero_pnl_detector.py`, `github.sh`, `ml_gatekeeper/ab_analysis.py`, `ml_gatekeeper/data/ab_rollback_state.js`, `ml_gatekeeper/data/ab_summary.js`, `tools/correlation_regime_sidecar.py`, `tools/cot_fetcher_socrata.py`, `tools/cot_step7_friction_adjusted_mc.py` … (+1)
- **JSON I/O:** `audit_dashboard/data/commodity_carry_momo.json`, `audit_dashboard/data/correlation_regime.json`, `audit_dashboard/data/cot_cl.json`, `audit_dashboard/data/cot_ct.json`, `audit_dashboard/data/cot_gc.json`, `audit_dashboard/data/cot_hg.json`, `audit_dashboard/data/cot_ng.json`, `audit_dashboard/data/cot_pa.json`, `audit_dashboard/data/cot_pl.json`, `audit_dashboard/data/cot_si.json`, `audit_dashboard/data/cot_step7_friction_adjusted_mc.json`, `audit_dashboard/data/cot_zc.json`, `audit_dashboard/data/cot_zs.json`, `audit_dashboard/data/cot_zw.json`, `audit_dashboard/data/system_pf_verification.json`, `audit_trail/data/zero_pnl_report.json`, `closed_picks.json`, `ml_gatekeeper/data/ab_rollback_state.json`, `ml_gatekeeper/data/ab_summary.json`

### `academic-strategies-daily.yml`

- **Name:** Academic Strategies Daily
- **Triggers:** schedule:
- **Cron:** `11 13 * * *`
- **Jobs:** `emit-academic-picks`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/priority_picks.js`
- **JSON I/O:** `active_picks.json`, `alpha_engine/data/active_picks.json`, `alpha_engine/data/priority_picks.json`, `priority_picks.json`

### `actions-failure-guardian.yml`

- **Name:** actions-failure-guardian
- **Triggers:** workflow_dispatch:
- **Cron:** `19/30 * * * *`
- **Jobs:** `monitor-and-retry`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `github.sh`, `reports/actions_failure_guardian.js`, `scripts/actions_failure_guardian.py`
- **JSON I/O:** `reports/actions_failure_guardian.json`

### `adaptive-trust-tuner.yml`

- **Name:** ALPHA ENGINE - Adaptive Trust Tuner
- **Triggers:** schedule:
- **Cron:** `16 0,12 * * *`
- **Jobs:** `trust-tuner`
- **Scripts:** `alpha_engine/adaptive_trust_tuner.py`, `alpha_engine/data/trust_adjustments.js`
- **JSON I/O:** `alpha_engine/data/trust_adjustments.json`

### `ai-leaderboard-freshness.yml`

- **Name:** AI Leaderboard Freshness (daily FTP + data rebuild)
- **Triggers:** schedule:
- **Cron:** `50 4 * * *`
- **Jobs:** `refresh-and-deploy`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `audit_dashboard/data/ai_leaderboard/ai_leaderboard_index.js`, `audit_dashboard/data/audit_surface_truth.js`, `audit_dashboard/data/ma_strategy_leaderboard.js`, `audit_dashboard/data/ma_strategy_signals.js`, `github.sh`, `tools/ai_attribution/build_ai_leaderboard.py`, `tools/build_audit_surface_truth.py`, `tools/deploy_audit_files.py`, `tools/ma_strategy_forward_tracker.py`
- **JSON I/O:** `_OLD.json`, `ai_leaderboard_index.json`, `audit_dashboard/data/ai_leaderboard/ai_leaderboard_index.json`, `audit_dashboard/data/audit_surface_truth.json`, `audit_dashboard/data/ma_strategy_leaderboard.json`, `audit_dashboard/data/ma_strategy_signals.json`, `ma_strategy_signals.json`

### `ai-leaderboard-refresh.yml`

- **Name:** AI Leaderboard Refresh
- **Triggers:** workflow_dispatch
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_push.sh`, `tools/ai_attribution/build_ai_leaderboard.py`

### `ai-model-portfolios-daily.yml`

- **Name:** AI-Model Portfolios — Daily EOD
- **Triggers:** schedule:
- **Cron:** `56 22 * * 1-5`
- **Jobs:** `portfolios-daily`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/pf_portfolios.js`, `deploy_audit_files.py`, `export_json.py`, `github.sh`, `prices.py`, `tools/portfolios/export_json.py`, `tools/portfolios/init_db.py`, `tools/portfolios/run_daily.py`
- **JSON I/O:** `audit_dashboard/data/pf_portfolios.json`

### `ai-tournament-pipeline.yml`

- **Name:** AI Tournament Pipeline — Daily Picks + DB Ingest
- **Triggers:** schedule:
- **Cron:** `33 12 * * *`
- **Jobs:** `pipeline`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `audit_dashboard/data/ai_tournament_leaderboard.js`, `audit_dashboard/data/ai_tournament_model_diagnostics.js`, `audit_dashboard/data/ai_tournament_model_summary.js`, `audit_dashboard/data/ai_tournament_picks_latest.js`, `audit_dashboard/data/copy_trader_tournament_picks.js`, `audit_dashboard/data/research/ai_leaderboard_data.js`, `audit_dashboard/data/research/research_index_data.js`, `audit_dashboard/data/research/risk_metrics.js`, `audit_dashboard/data/tier_rating_algorithms.js`, `config/model_persona_mapping.js`, `ingest_to_db.py`, `kill_gate.py`, `populate_picks.py`, `rebuild_latest_from_db.py`, `tools/ai_tournament/build_model_summary.py`, `tools/ai_tournament/copy_trader_adapter.py`, `tools/ai_tournament/export_tier_rating_algorithms.py`, `tools/ai_tournament/gen_tournament_summary.py`, `tools/ai_tournament/generate_diagnostics.py`, `tools/ai_tournament/ingest_to_db.py`, `tools/ai_tournament/kill_gate.py`, `tools/ai_tournament/merge_copy_trader.py`, `tools/ai_tournament/merge_submissions_to_latest.py` … (+8)
- **JSON I/O:** `ai_tournament_picks_latest.json`, `audit_dashboard/data/ai_tournament_leaderboard.json`, `audit_dashboard/data/ai_tournament_model_diagnostics.json`, `audit_dashboard/data/ai_tournament_model_summary.json`, `audit_dashboard/data/ai_tournament_picks_latest.json`, `audit_dashboard/data/copy_trader_tournament_picks.json`, `audit_dashboard/data/research/ai_leaderboard_data.json`, `audit_dashboard/data/research/research_index_data.json`, `audit_dashboard/data/research/risk_metrics.json`, `audit_dashboard/data/tier_rating_algorithms.json`, `config/model_persona_mapping.json`, `latest.json`, `tier_rating_algorithms.json`

### `ai-tournament-price-tracker.yml`

- **Name:** AI Tournament Price Tracker
- **Triggers:** schedule:
- **Cron:** `41 23 * * *`
- **Jobs:** `track-prices`
- **Scripts:** `audit_dashboard/data/ai_tournament_leaderboard.js`, `audit_dashboard/data/ai_tournament_model_summary.js`, `audit_dashboard/data/ai_tournament_picks_latest.js`, `price_tracker.py`, `tools/ai_tournament/build_model_summary.py`, `tools/ai_tournament/merge_submissions_to_latest.py`, `tools/ai_tournament/price_tracker.py`, `tools/ai_tournament/rebuild_latest_from_db.py`, `tools/ai_tournament/resolve_db_picks.py`, `tools/ai_tournament/update_leaderboard.py`
- **JSON I/O:** `ai_tournament_picks_latest.json`, `audit_dashboard/data/ai_tournament_leaderboard.json`, `audit_dashboard/data/ai_tournament_model_summary.json`, `audit_dashboard/data/ai_tournament_picks_latest.json`

### `algorithm-competition-refresh.yml`

- **Name:** Algorithm Competition Refresh
- **Triggers:** schedule:
- **Cron:** `41 10 * * 0`
- **Jobs:** `refresh-competition`
- **Scripts:** `.github/scripts/safe_push.sh`, `STOCKS/competition/competition-crypto.js`, `STOCKS/competition/competition-forex.js`, `STOCKS/competition/competition-meme_coins.js`, `STOCKS/competition/competition-penny_stocks.js`, `STOCKS/competition/competition-results.js`, `STOCKS/competition/competition-slim.js`, `STOCKS/competition/competition-stocks.js`, `STOCKS/competition/forward_picks.js`, `STOCKS/competition/run_competition.py`
- **JSON I/O:** `STOCKS/competition/competition-crypto.json`, `STOCKS/competition/competition-forex.json`, `STOCKS/competition/competition-meme_coins.json`, `STOCKS/competition/competition-penny_stocks.json`, `STOCKS/competition/competition-results.json`, `STOCKS/competition/competition-slim.json`, `STOCKS/competition/competition-stocks.json`, `STOCKS/competition/forward_picks.json`, `competition-results.json`, `competition-slim.json`

### `alpha-engine-daily-picks.yml`

- **Name:** Alpha Engine  Daily Picks
- **Triggers:** schedule:
- **Cron:** `14 22 * * 1-5`, `14 5 * * 0`
- **Jobs:** `generate-picks`
- **Scripts:** `//findtorontoevents.ca/findstocks/alpha/latest_picks.js`, `alpha_engine/output/latest_picks.js`
- **JSON I/O:** `//findtorontoevents.ca/findstocks/alpha/latest_picks.json`, `alpha_engine/output/latest_picks.json`, `latest_picks.json`

### `alpha-engine-etf.yml`

- **Name:** ALPHA ENGINE - ETF Emitter
- **Triggers:** schedule:
- **Cron:** `25 */6 * * *`
- **Jobs:** `emit-etf-picks`
- **Scripts:** `alpha_engine/data/active_picks_etf.js`, `alpha_engine/data/active_picks_etf_draft.js`, `alpha_engine/data/etf_decay_picks.js`, `alpha_engine/data/etf_sector_picks.js`, `alpha_engine/strategies/etf_decay_shorts.py`, `tools/etf_emitter_spike.py`, `tools/etf_sector_emitter.py`
- **JSON I/O:** `alpha_engine/data/active_picks_etf.json`, `alpha_engine/data/active_picks_etf_draft.json`, `alpha_engine/data/etf_decay_picks.json`, `alpha_engine/data/etf_sector_picks.json`, `etf_decay_picks.json`, `etf_sector_picks.json`

### `alpha-engine-fast.yml`

- **Name:** ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds
- **Triggers:** schedule:
- **Cron:** `3 * * * *`
- **Jobs:** `alpha-fast`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks_fast.js`, `alpha_engine/data/closed_picks_fast.js`, `alpha_engine/production_scanner.py`, `safe_push.sh`
- **JSON I/O:** `alpha_engine/data/active_picks_fast.json`, `alpha_engine/data/closed_picks_fast.json`

### `alpha-engine-live.yml`

- **Name:** ALPHA ENGINE - Live Autonomous Scanner
- **Triggers:** schedule:
- **Cron:** `25 */2 * * *`
- **Jobs:** `alpha-engine`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/safe_push.sh`, `/latest.js`, `alpha_engine/audit_push.py`, `alpha_engine/audit_verify.py`, `alpha_engine/auto_dna_mutator.py`, `alpha_engine/auto_tuner.py`, `alpha_engine/cryptopanic_feargreed.py`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/closed_picks.js`, `alpha_engine/data/freshpicks_sent.js`, `alpha_engine/data/strategy_tweaks.js`, `alpha_engine/data/tradingagents_watchlist.js`, `alpha_engine/filter_danger_analyzer.py`, `alpha_engine/forward_validator.py`, `alpha_engine/isolated_signal_integrator.py`, `alpha_engine/kalshi_signals.py`, `alpha_engine/lunarcrush_signal.py`, `alpha_engine/mc_quality_purge.py`, `alpha_engine/ml_predictor_merger.py`, `alpha_engine/ml_strategy_reviver.py`, `alpha_engine/pipeline_health_monitor.py`, `alpha_engine/polymarket_merger.py`, `alpha_engine/polymarket_signals.py`, `alpha_engine/portfolio_monitor.py` … (+37)
- **JSON I/O:** `/latest.json`, `active_picks.json`, `alpha_engine/data/active_picks.json`, `alpha_engine/data/closed_picks.json`, `alpha_engine/data/freshpicks_sent.json`, `alpha_engine/data/strategy_tweaks.json`, `alpha_engine/data/tradingagents_watchlist.json`, `copy_trader_intel/data/polymarket_picks.json`, `copy_trader_intel/data/polymarket_trader_profiles.json`, `data/active_picks.json`, `data/closed_picks.json`, `data/freshpicks_gate_state.json`, `data/hmm_regime.json`, `data/strategy_performance.json`, `data/strategy_tweaks.json`, `latest.json`, `ml_crypto_predictor/enhanced_models/live_picks/all_picks_log.json`

### `alpha-equity-breakout.yml`

- **Name:** ALPHA ENGINE - Equity 52wk High Breakout Scanner
- **Triggers:** schedule:
- **Cron:** `54 22 * * 1-5`
- **Jobs:** `equity-breakout-scan`
- **Scripts:** `alpha_engine/data/active_picks.js`, `alpha_engine/equity_breakout_scanner.py`
- **JSON I/O:** `active_picks.json`, `alpha_engine/data/active_picks.json`

### `alpha-gainer-capture.yml`

- **Name:** ALPHA ENGINE Gainer Capture (15min)
- **Triggers:** schedule:
- **Cron:** `40,10 * * * *`
- **Jobs:** `gainer-capture`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/gainer_capture_picks.js`, `alpha_engine/data/gainer_portfolio_state.js`, `alpha_engine/gainer_capture_strategy.py`
- **JSON I/O:** `alpha_engine/data/gainer_capture_picks.json`, `alpha_engine/data/gainer_portfolio_state.json`

### `alpha-quant-stack.yml`

- **Name:** ALPHA ENGINE - Quant Stack (KAMA + ATR + Regime)
- **Triggers:** schedule:
- **Cron:** `5,35 * * * *`
- **Jobs:** `quant-stack`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/quant_stack_strategy.py`, `safe_push.sh`, `scanner.py`

### `alpha-trend-catcher.yml`

- **Name:** ALPHA ENGINE - Trend Catcher (4H Adaptive)
- **Triggers:** schedule:
- **Cron:** `5 0,4,8,12,16,20 * * *`
- **Jobs:** `trend-catcher`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/trend_catcher_backtest.js`, `alpha_engine/trend_catcher.py`
- **JSON I/O:** `alpha_engine/data/trend_catcher_backtest.json`

### `alpha-verify-predictions.yml`

- **Name:** ALPHA  Verify Predictions
- **Triggers:** schedule:
- **Cron:** `5 */2 * * *`
- **Jobs:** `verify`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/prediction_verification_log.js`, `alpha_engine/verify_predictions.py`
- **JSON I/O:** `alpha_engine/data/prediction_verification_log.json`

### `alpha-weekly-validation.yml`

- **Name:** Alpha Engine - Weekly Validation Suite
- **Triggers:** schedule:
- **Cron:** `20 6 * * 1`
- **Jobs:** `weekly-validation`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/precision_recall_report.js`, `alpha_engine/data/risk_metrics.js`, `alpha_engine/data/walk_forward_rolling_report.js`
- **JSON I/O:** `alpha_engine/data/precision_recall_report.json`, `alpha_engine/data/risk_metrics.json`, `alpha_engine/data/walk_forward_rolling_report.json`

### `analyst-tracker.yml`

- **Name:** Analyst Tracker  Top 20 Crypto Analysts
- **Triggers:** schedule:
- **Cron:** `15 */4 * * *`, `28 * * * *`
- **Jobs:** `scrape-analysts`, `validate-prices`
- **Scripts:** `.github/scripts/safe_push.sh`, `data/analyst_active_calls.js`, `data/analyst_leaderboard.js`, `data/leaderboard.js`, `run_analyst_scraper.py`, `validation/price_validator.py`
- **JSON I/O:** `data/analyst_active_calls.json`, `data/analyst_leaderboard.json`, `data/leaderboard.json`

### `anti-overfit-gate.yml`

- **Name:** anti-overfit-gate
- **Triggers:** pull_request:
- **Cron:** `41 5 * * *`
- **Jobs:** `gate`
- **Scripts:** `//findtorontoevents.ca/audit/data/dashboard_data.js`, `alpha_engine/anti_overfit_validator.py`, `alpha_engine/audit3_tribunal.py`, `alpha_engine/money_ready_verdict.py`, `audit_dashboard/data/dashboard_data.js`, `tests/test_anti_overfit_validator.py`, `tests/test_pbo_contract_and_gate.py`, `tests/test_wfe.py`, `tools/anti_overfit_gate.py`, `tools/h037_forward_verification.py`, `tools/pbo.py`, `tools/run_anti_overfit_audit.py`, `tools/wfe.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `audit_dashboard/data/dashboard_data.json`

### `asset-class-freshness-watchdog.yml`

- **Name:** Asset Class Freshness Watchdog
- **Triggers:** schedule:
- **Cron:** `15 13 * * *`
- **Jobs:** `freshness`
- **Scripts:** `//findtorontoevents.ca/audit/data/dashboard_data.js`, `//findtorontoevents.ca/audit/data/dashboard_payload.js`, `/tmp/asset_class_freshness.js`, `audit_dashboard/data/dashboard_data.js`, `audit_trail/data/dashboard_payload.js`, `tools/generate_asset_class_freshness_report.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `//findtorontoevents.ca/audit/data/dashboard_payload.json`, `/tmp/asset_class_freshness.json`, `audit_dashboard/data/dashboard_data.json`, `audit_trail/data/dashboard_payload.json`, `dashboard_data.json`

### `asterdex-paper-trading.yml`

- **Name:** AsterDEX Paper Trading
- **Triggers:** schedule:
- **Cron:** `12 * * * *`, `39 0 * * *`
- **Jobs:** `trade`, `daily-summary`
- **Scripts:** `.github/scripts/safe_push.sh`, `trading/data/dashboard_data.js`, `trading/data/signals_log.js`
- **JSON I/O:** `trading/data/dashboard_data.json`, `trading/data/signals_log.json`

### `audit-dashboard.yml`

- **Name:** Unified Audit Dashboard
- **Triggers:** —
- **Cron:** `10 */3 * * *`
- **Jobs:** `generate-and-deploy`
- **Scripts:** `../ml_gatekeeper/data/active_picks.js`, `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/verify_dashboard_publish_consistency.py`, `//findtorontoevents.ca/audit/data/dashboard_data.js`, `alpha_engine/active_picks_sync.py`, `alpha_engine/audit_sync.py`, `alpha_engine/combined_confidence_strategy.py`, `alpha_engine/contrarian_consensus.py`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/btc_breakout_picks.js`, `alpha_engine/data/contrarian_picks.js`, `alpha_engine/data/cot_emitted_releases.js`, `alpha_engine/data/funding_rate_picks.js`, `alpha_engine/data/kalshi_signals.js`, `alpha_engine/data/polymarket_signals.js`, `alpha_engine/data/prediction_market_picks.js`, `alpha_engine/data/regime_flip_alert.js`, `alpha_engine/data/regime_report.js`, `alpha_engine/data/strategy_performance.js`, `alpha_engine/data/system_trends.js`, `alpha_engine/data/walkforward_results.js`, `alpha_engine/hyrotrader_enhanced_scoring.py`, `alpha_engine/kalshi_signals.py`, `alpha_engine/polymarket_signals.py`, `alpha_engine/prediction_market_consensus.py` … (+132)
- **JSON I/O:** `../ml_gatekeeper/data/active_picks.json`, `//findtorontoevents.ca/audit/data/dashboard_data.json`, `active_picks.json`, `alpha_engine/data/active_picks.json`, `alpha_engine/data/btc_breakout_picks.json`, `alpha_engine/data/contrarian_picks.json`, `alpha_engine/data/cot_emitted_releases.json`, `alpha_engine/data/funding_rate_picks.json`, `alpha_engine/data/kalshi_signals.json`, `alpha_engine/data/polymarket_signals.json`, `alpha_engine/data/prediction_market_picks.json`, `alpha_engine/data/regime_flip_alert.json`, `alpha_engine/data/regime_report.json`, `alpha_engine/data/strategy_performance.json`, `alpha_engine/data/system_trends.json`, `alpha_engine/data/walkforward_results.json`, `audit2_forward.json`, `audit_dashboard/data/anti_overfit_audit.json`, `audit_dashboard/data/cohort_reconciliation.json`, `audit_dashboard/data/cot_paper_pilot_status.json` … (+73)

### `audit-drift-telemetry.yml`

- **Name:** Audit Drift Telemetry
- **Triggers:** push:
- **Cron:** `42 */6 * * *`
- **Jobs:** `drift`
- **Scripts:** `./tools/drift/export_drift_metrics.ps1`, `./tools/drift/trigger_probation_actions.ps1`, `./tools/drift/validate_backtest_integrity.ps1`, `audit_dashboard/data/dashboard_data.js`, `audit_dashboard/data/drift_scores_latest.js`, `audit_dashboard/data/hourly_asset_class_24h_report.js`, `config/asset_class_map.js`, `config/drift_params.js`, `tmp/backtest_forward_drift_analysis.js`, `tmp/backtest_forward_drift_analysis.validated.js`, `tmp/strategy_probation_state.js`, `tools/drift/build_backtest_forward_drift.py`, `tools/drift/compute_dynamic_drift_score.js`, `tools/pending_spa_scan.py`
- **JSON I/O:** `audit_dashboard/data/dashboard_data.json`, `audit_dashboard/data/drift_scores_latest.json`, `audit_dashboard/data/hourly_asset_class_24h_report.json`, `config/asset_class_map.json`, `config/drift_params.json`, `dashboard_data.json`, `tmp/backtest_forward_drift_analysis.json`, `tmp/backtest_forward_drift_analysis.validated.json`, `tmp/strategy_probation_state.json`

### `audit-frontend-manifest.yml`

- **Name:** Audit Frontend Manifest
- **Triggers:** push:
- **Cron:** `35 7 * * *`
- **Jobs:** `manifest`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/audit_frontend_manifest.js`, `audit_dashboard/hc_filter.js`, `audit_dashboard/money_ready_filter.js`, `github.sh`, `tools/audit_frontend_manifest.py`
- **JSON I/O:** `audit_dashboard/audit_frontend_manifest.json`

### `audit-hourly-update.yml`

- **Name:** Audit Hourly Update
- **Triggers:** schedule:
- **Cron:** `19 * * * *`
- **Jobs:** `update`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/hourly_update_last_run.js`, `audit_dashboard/generate_hourly_update.py`, `generate_hourly_update.py`, `tools/bootstrap_claudes_test_state.py`
- **JSON I/O:** `audit_dashboard/data/hourly_update_last_run.json`, `hourly_update_last_run.json`

### `audit-impact-tracker.yml`

- **Name:** Audit Impact Tracker
- **Triggers:** schedule:
- **Cron:** `32 */6 * * *`
- **Jobs:** `audit-impact`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `battleground/alpha_vs_beta_benchmark.py`, `battleground/audit_impact_tracker.py`, `battleground/data/alpha_benchmark_report.js`, `battleground/data/audit_baseline_20260313.js`, `battleground/data/audit_impact_results.js`
- **JSON I/O:** `battleground/data/alpha_benchmark_report.json`, `battleground/data/audit_baseline_20260313.json`, `battleground/data/audit_impact_results.json`

### `audit3-denylist-watchdog.yml`

- **Name:** audit3 denylist watchdog
- **Triggers:** schedule:
- **Cron:** `45 * * * *`
- **Jobs:** `watchdog`
- **Scripts:** `alpha_engine/audit3_denylist.py`, `audit_dashboard/data/audit3_ledger.js`, `tools/audit3_denylist_health.py`
- **JSON I/O:** `audit_dashboard/data/audit3_ledger.json`

### `audit3-evidence.yml`

- **Name:** audit3 evidence registry
- **Triggers:** schedule:
- **Cron:** `41 5 * * 1`
- **Jobs:** `evidence`
- **Scripts:** `/audit3/audit3_evidence.js`, `alpha_engine/audit3_evidence.py`, `audit_dashboard/data/audit3_evidence.js`
- **JSON I/O:** `/audit3/audit3_evidence.json`, `audit3_evidence.json`, `audit_dashboard/data/audit3_evidence.json`

### `audit3-health.yml`

- **Name:** audit3 Health Monitor
- **Triggers:** schedule:
- **Cron:** `20 5,17 * * *`
- **Jobs:** `health`
- **Scripts:** `alpha_engine/data/audit3_denylist_hits.js`, `audit_dashboard/data/audit3_ledger.js`, `reports/forward_observations.js`, `tools/audit3_denylist_health.py`, `tools/strategy_freeze_gate.py`
- **JSON I/O:** `alpha_engine/data/audit3_denylist_hits.json`, `audit_dashboard/data/audit3_ledger.json`, `forward_observations.json`, `reports/forward_observations.json`

### `audit3-ledger.yml`

- **Name:** audit3 ledger
- **Triggers:** schedule:
- **Cron:** `23 */6 * * *`
- **Jobs:** `ledger`
- **Scripts:** `../audit3/audit3_ledger.js`, `//findtorontoevents.ca/audit/data/dashboard_data.js`, `//findtorontoevents.ca/audit/data/resolved_closed_picks_net.js`, `/audit/data/audit3_ledger.js`, `/audit3/audit3_ledger.js`, `/findtorontoevents.ca/audit/data/audit3_ledger.js`, `/findtorontoevents.ca/audit/data/denominator.js`, `/tmp/audit3/dashboard_data.js`, `/tmp/audit3/resolved_closed_picks_net.js`, `/tmp/audit3/selection_alpha.js`, `alpha_engine/audit3_selection_alpha.py`, `assert_surface_parity.py`, `audit3_tribunal.py`, `audit_dashboard/audit2.js`, `audit_dashboard/data/audit2_forward.js`, `audit_dashboard/data/audit2_pods.js`, `audit_dashboard/data/audit3_ledger.js`, `audit_dashboard/data/audit3_public_status.js`, `audit_dashboard/data/audit3_verdict_history.js`, `audit_dashboard/data/dashboard_data.js`, `audit_dashboard/data/denominator.js`, `audit_dashboard/data/forward_book.js`, `deploy_audit_files.py`, `tools/audit2_forward_summary.py`, `tools/audit3_denylist_health.py` … (+6)
- **JSON I/O:** `../audit3/audit3_ledger.json`, `//findtorontoevents.ca/audit/data/dashboard_data.json`, `//findtorontoevents.ca/audit/data/resolved_closed_picks_net.json`, `/audit/data/audit3_ledger.json`, `/audit3/audit3_ledger.json`, `/findtorontoevents.ca/audit/data/audit3_ledger.json`, `/findtorontoevents.ca/audit/data/denominator.json`, `/tmp/audit3/dashboard_data.json`, `/tmp/audit3/resolved_closed_picks_net.json`, `/tmp/audit3/selection_alpha.json`, `audit2_forward.json`, `audit2_pods.json`, `audit3_ledger.json`, `audit_dashboard/data/audit2_forward.json`, `audit_dashboard/data/audit2_pods.json`, `audit_dashboard/data/audit3_ledger.json`, `audit_dashboard/data/audit3_public_status.json`, `audit_dashboard/data/audit3_verdict_history.json`, `audit_dashboard/data/dashboard_data.json`, `audit_dashboard/data/denominator.json` … (+5)

### `auto-retire-daily.yml`

- **Name:** Auto-Retire — Daily Bleeder Check
- **Triggers:** schedule:
- **Cron:** `3 9 * * *`
- **Jobs:** `retire-check`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `alpha_engine/auto_retire.py`, `alpha_engine/quarantine_manifest.js`, `safe_push.sh`, `tools/gha_quality_framework.py`
- **JSON I/O:** `alpha_engine/quarantine_manifest.json`, `quarantine_manifest.json`

### `auto-shutdown-monitor.yml`

- **Name:** Auto-Shutdown Source Monitor
- **Triggers:** schedule:
- **Cron:** `6 8 * * *`
- **Jobs:** `monitor`
- **Scripts:** `tools/auto_shutdown_monitor.py`, `tools/backfill_null_pnl.py`

### `automated-reporting.yml`

- **Name:** Automated Reporting
- **Triggers:** schedule:
- **Cron:** `40 8 * * *`, `40 9 * * 1`
- **Jobs:** `generate-report`
- **Scripts:** `.github/scripts/safe_push.sh`, `/latest.js`, `forward_testing/models/training_report.js`, `reports/health/latest.js`, `risk_management/models/risk_model_metadata.js`, `signal_aggregator/models/training_report.js`
- **JSON I/O:** `/latest.json`, `forward_testing/models/training_report.json`, `reports/health/latest.json`, `risk_management/models/risk_model_metadata.json`, `signal_aggregator/models/training_report.json`

### `autonomous_trading.yml`

- **Name:** Autonomous Trading Bot - Runs Automatically Every 4 Hours
- **Triggers:** schedule, push, workflow_dispatch
- **Cron:** `42 */4 * * *`
- **Jobs:** `trade`
- **Scripts:** `.github/scripts/safe_push.sh`, `live_trading_bot_canada.py`
- **JSON I/O:** `trading_results.json`

### `baby-strat-forward-paper.yml`

- **Name:** Baby Strat Real Forward Monitor
- **Triggers:** push:
- **Cron:** `25 * * * *`
- **Jobs:** `forward-monitor`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `//download.py`, `audit_dashboard/data/picks_now_live_pnl.js`, `audit_dashboard/data/picks_now_track_record.js`, `battleground/data/active_picks.js`, `battleground/data/baby_strats_dashboard.js`, `battleground/data/closed_picks.js`, `battleground/data/incubator_ledger.js`, `battleground/data/incubator_signals.js`, `battleground/export_top_picks.py`, `battleground/incubator/run_incubator_strategies.py`, `battleground/rebuild_bundles.py`, `incubator/backtest_team/generate_baby_strats_dashboard.py`, `incubator/config/baby_strats_dashboard.js`, `incubator/validation/backfill_paper_window.py`, `incubator/validation/seed_paper_fasttrack.py`, `incubator/validation/update_forward_matches.py`, `ml_crypto_predictor/fetch_and_populate_db.py`, `paper_trading/strategies/championship_strategies_pt.py`, `paper_trading/strategies/hoffman_winning_strategies.py`
- **JSON I/O:** `.py.meta.json`, `audit_dashboard/data/picks_now_live_pnl.json`, `audit_dashboard/data/picks_now_track_record.json`, `battleground/data/active_picks.json`, `battleground/data/baby_strats_dashboard.json`, `battleground/data/closed_picks.json`, `battleground/data/incubator_ledger.json`, `battleground/data/incubator_signals.json`, `incubator/config/baby_strats_dashboard.json`, `picks_now_live_pnl.json`, `picks_now_track_record.json`

### `backfill-features.yml`

- **Name:** Backfill OHLCV Features
- **Triggers:** schedule:
- **Cron:** `34 4 * * *`
- **Jobs:** `backfill`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/closed_picks.js`
- **JSON I/O:** `alpha_engine/data/closed_picks.json`

### `backfill.yml`

- **Name:** Backfill Missing Audit Trail Sources
- **Triggers:** schedule:
- **Cron:** `34 */2 * * *`
- **Jobs:** `backfill`
- **Scripts:** `.github/scripts/safe_push.sh`

### `backtest-and-deploy.yml`

- **Name:** Run Backtests & Deploy Dashboards
- **Triggers:** schedule:
- **Cron:** `54 6 * * *`, `54 14,16,18,20 * * 1-5`, `54 */4 * * 0,6`
- **Jobs:** `backtest`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `//torontoevent.net/riseoftheclaw/data/active_picks.js`, `//torontoevent.net/riseoftheclaw/data/live_competition.js`, `KIMI_CLAW_RESEARCH_FEB162026/backtest_framework.py`, `KIMI_CLAW_RESEARCH_FEB162026/generate_dashboard_data.py`, `KIMI_CLAW_RESEARCH_FEB162026/run_tier1_backtest.py`, `KIMI_CLAW_RESEARCH_FEB162026/strategies_tier1.py`, `KIMI_RISEOFTHECLAW/live_scanner.py`, `deploy_riseoftheclaw.py`, `generate_dashboard_data.py`, `live_scanner.py`, `tools/deploy_riseoftheclaw.py`
- **JSON I/O:** `//torontoevent.net/riseoftheclaw/data/active_picks.json`, `//torontoevent.net/riseoftheclaw/data/live_competition.json`

### `backtest-trades-import.yml`

- **Name:** Backtest Trades Import (scheduled)
- **Triggers:** workflow_dispatch:
- **Cron:** `41 5 * * *`
- **Jobs:** `import`
- **Scripts:** `audit_trail/import_backtest_trades.py`, `tools/db_env.py`

### `backup-verify.yml`

- **Name:** Backup Restore Verification
- **Triggers:** schedule:
- **Cron:** `34 6 15 * *`
- **Jobs:** `backup-verify`
- **Scripts:** `//findtorontoevents.ca/audit/data/dashboard_data.js`, `alpha_engine/data/ml_health_status.js`, `alpha_engine/data/recent_exits.js`, `alpha_engine/data_ingest/timestamp_aligner.py`, `alpha_engine/feature_stability_monitor.py`, `alpha_engine/outcome_resolver.py`, `alpha_engine/smart_picks_engine.py`, `audit_dashboard/data/dashboard_data.js`, `audit_dashboard/data/pcg5_log.js`, `audit_trail/dashboard_generator.py`, `audit_trail/quality_gates.py`, `tools/daily_performance_report.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `alpha_engine/data/ml_health_status.json`, `alpha_engine/data/recent_exits.json`, `audit_dashboard/data/dashboard_data.json`, `audit_dashboard/data/pcg5_log.json`, `dashboard_data.json`, `recent_exits.json`

### `battle_test.yml`

- **Name:** Real-Time Battle Test - Eliminate Losers, Optimize Winners
- **Triggers:** schedule, push, workflow_dispatch
- **Cron:** `44 * * * *`
- **Jobs:** `battle-test`
- **Scripts:** `.github/scripts/safe_push.sh`, `battle_test_real_time.py`
- **JSON I/O:** `battle_test_results.json`, `forward_test_results.json`

### `battleground-mass-backtest-part2.yml`

- **Name:** Battleground Mass Backtest (Part 2 - Babies)
- **Triggers:** workflow_dispatch:
- **Jobs:** `mass-backtest-babies`
- **Scripts:** `.github/scripts/safe_push.sh`, `incubator/backtest_team/batch_backtest_all.py`, `tools/build_crypto_data_db_from_mysql.py`, `tools/db_env.py`
- **JSON I/O:** `.meta.json`

### `battleground-mass-backtest.yml`

- **Name:** Battleground Mass Backtest
- **Triggers:** workflow_dispatch:
- **Jobs:** `mass-backtest`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `incubator/backtest_team/batch_backtest_all.py`, `tools/build_crypto_data_db_from_mysql.py`, `tools/db_env.py`

### `benchmark-comparison.yml`

- **Name:** Benchmark Comparison  Daily
- **Triggers:** schedule:
- **Cron:** `23 7 * * *`
- **Jobs:** `benchmark`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/benchmark_comparison.js`
- **JSON I/O:** `alpha_engine/data/benchmark_comparison.json`

### `bestiejob-page-qa.yml`

- **Name:** BESTIEJOB page QA
- **Triggers:** pull_request:
- **Jobs:** `playwright`

### `beta-portfolio-refresh.yml`

- **Name:** Beta Portfolio Refresh (monthly)
- **Triggers:** schedule:
- **Cron:** `10 6 1 * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/beta_portfolio_status.js`, `github.sh`, `scripts/lint_workflow_masking.py`, `tools/beta_portfolio_tracker.py`
- **JSON I/O:** `audit_dashboard/data/beta_portfolio_status.json`

### `blacklist-reconciler.yml`

- **Name:** Blacklist Reconciler (cross-check vs live systems)
- **Triggers:** schedule:
- **Cron:** `18 4 * * *`
- **Jobs:** `reconcile`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/blacklist_reconciliation.js`, `tools/blacklist_reconciler.py`
- **JSON I/O:** `audit_dashboard/data/blacklist_reconciliation.json`

### `bond-agent.yml`

- **Name:** Bond Agent
- **Triggers:** schedule:
- **Cron:** `1 14 * * 1-5`
- **Jobs:** `bond-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/bond_strategies.py`, `alpha_engine/data/active_picks.js`, `bond_data_fred.py`, `bond_strategies.py`, `non_crypto_agent/data/bond_picks.js`
- **JSON I/O:** `active_picks.json`, `alpha_engine/data/active_picks.json`, `bond_picks.json`, `non_crypto_agent/data/bond_picks.json`

### `branch-large-file-dup-guard.yml`

- **Name:** Branch Large File Duplicate Guard
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `19 6 * * 0`
- **Jobs:** `detect-duplicate-large-blobs`
- **Scripts:** `got.data.sh`
- **JSON I/O:** `branch_large_blob_findings.json`

### `breakout-arena.yml`

- **Name:** Breakout Arena  3 Approaches
- **Triggers:** schedule:
- **Cron:** `50 * * * *`
- **Jobs:** `scan-all`
- **Scripts:** `.github/scripts/safe_push.sh`

### `bt-backtest-trades-sync.yml`

- **Name:** bt_backtest_trades cross-DB sync (DRAFT)
- **Triggers:** workflow_dispatch:
- **Cron:** `24 4 * * 0`
- **Jobs:** `sync`
- **Scripts:** `tools/migrate_backtests_to_backtests_db.py`

### `buy-now-analysis.yml`

- **Name:** Buy Now Analysis & Tracking
- **Triggers:** schedule:
- **Cron:** `33 */6 * * *`
- **Jobs:** `analyze-and-track`
- **Scripts:** `.github/scripts/safe_push.sh`, `signal_aggregator/buy_now_analysis.py`, `signal_aggregator/data/pick_tracking.js`
- **JSON I/O:** `signal_aggregator/data/pick_tracking.json`

### `cftc-cot-refresh.yml`

- **Name:** CFTC COT Refresh
- **Triggers:** schedule:
- **Cron:** `35 12 * * 6`
- **Jobs:** `refresh-cot`
- **Scripts:** `tools/refresh_cftc_cot.py`

### `check-streamer-status.yml`

- **Name:** Check Streamer Live Status
- **Triggers:** schedule:
- **Cron:** `51 */2 * * *`
- **Jobs:** `check-streamers`
- **Scripts:** `.github/scripts/check_streamer_status.py`
- **JSON I/O:** `streamer_check_results.json`

### `ci-tests.yml`

- **Name:** CI Tests
- **Triggers:** —
- **Jobs:** `test`
- **Scripts:** `alpha_engine/fred_macro_context.py`, `audit_dashboard/dashboard_enhancements.js`, `audit_dashboard/data/dashboard_data.js`, `conftest.py`, `matrix.py`, `money_ready_verdict.py`, `tests/test_active_pick_why_justification.js`, `tests/test_asset_class_edge_invariants.py`, `tests/test_audit_metric_invariants.py`, `tests/test_card_metrics.js`, `tests/test_cta_replicator_symbol_gate.py`, `tests/test_eagle2_phase0_gates.py`, `tests/test_equity_pead_strategy.py`, `tests/test_equity_trust_tier_exempt.py`, `tests/test_etf_iwm_gld_kill.py`, `tests/test_jnj_healthcare_long_momentum_blacklist.py`, `tests/test_kimi_promotion_unblock.py`, `tests/test_m001_cot_stale_gate.py`, `tests/test_m096_ctf_concentration_cap.py`, `tests/test_meta_effectiveness.py`, `tests/test_money_ready_verdict.py`, `tests/test_ns_c_e_exec_gate_filters.py`, `tests/test_p1_gates_etf_tight_crypto_consensus.py`, `tests/test_pf_registry_tournament_db.py`, `tests/test_portfolio_engine.py` … (+3)
- **JSON I/O:** `audit_dashboard/data/dashboard_data.json`

### `ci.yml`

- **Name:** CI
- **Triggers:** —
- **Jobs:** `lint`, `build`
- **Scripts:** `github.sh`
- **JSON I/O:** `hyro_ml_pick_rankings.json`

### `claude-gainer-ml-live.yml`

- **Name:** Claude Gainer ML  Live Scanner
- **Triggers:** schedule:
- **Cron:** `23,53 * * * *`
- **Jobs:** `scan`
- **Scripts:** `../updates/data/antigravity_ml_performance.js`, `.github/scripts/safe_push.sh`, `claude_gainer_ml/tracker/claude_live_picks.js`, `claude_gainer_ml/tracker/claude_performance.js`, `live_scanner.py`, `updates/data/antigravity_ml_performance.js`, `updates/data/antigravity_ml_pick_history.js`
- **JSON I/O:** `../updates/data/antigravity_ml_performance.json`, `claude_gainer_ml/tracker/claude_live_picks.json`, `claude_gainer_ml/tracker/claude_performance.json`, `claude_performance.json`, `updates/data/antigravity_ml_performance.json`, `updates/data/antigravity_ml_pick_history.json`

### `claude-gainer-short-term.yml`

- **Name:** Claude Gainer Short-Term Predictor
- **Triggers:** schedule:
- **Cron:** `40,10 * * * *`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `claude_gainer_ml.sh`, `data/freshpicks_gate_state.js`
- **JSON I/O:** `data/freshpicks_gate_state.json`, `short_term_closed.json`

### `claude-gainer-tracker.yml`

- **Name:** Claude Code Gainer ML Tracker
- **Triggers:** schedule:
- **Cron:** `15 */4 * * *`, `15 13 * * *`, `1 6 * * 0`
- **Jobs:** `predict-and-track`, `weekly-retrain`
- **Scripts:** `.github/scripts/safe_push.sh`, `claude_gainer_ml/data/gainer_predictions.js`, `claude_gainer_ml/models/improvement_log.js`, `claude_gainer_ml/models/training_meta.js`, `claude_gainer_ml/tracker/claude_live_picks.js`, `claude_gainer_ml/tracker/claude_performance.js`, `claude_gainer_ml/tracker/claude_pick_history.js`, `claude_gainer_ml/tracker/claude_scan_log.js`, `claude_gainer_ml/tracker/freshpicks_sent.js`, `data/freshpicks_gate_state.js`, `live_scanner.py`, `self_improver.py`, `tp_sl_tracker.py`, `trigger_retraining.py`, `updates/data/antigravity_ml_performance.js`, `updates/data/claude_ml_history.js`, `updates/data/claude_ml_performance.js`, `updates/data/claude_ml_picks.js`, `updates/data/claude_ml_scan_log.js`, `updates/data/dashboard_status.js`
- **JSON I/O:** `claude_gainer_ml/data/gainer_predictions.json`, `claude_gainer_ml/models/improvement_log.json`, `claude_gainer_ml/models/training_meta.json`, `claude_gainer_ml/tracker/claude_live_picks.json`, `claude_gainer_ml/tracker/claude_performance.json`, `claude_gainer_ml/tracker/claude_pick_history.json`, `claude_gainer_ml/tracker/claude_scan_log.json`, `claude_gainer_ml/tracker/freshpicks_sent.json`, `data/freshpicks_gate_state.json`, `updates/data/antigravity_ml_performance.json`, `updates/data/claude_ml_history.json`, `updates/data/claude_ml_performance.json`, `updates/data/claude_ml_picks.json`, `updates/data/claude_ml_scan_log.json`, `updates/data/dashboard_status.json`

### `claudes-test-portfolios.yml`

- **Name:** Claude's Test - Portfolio Manager
- **Triggers:** schedule:
- **Cron:** `46,16 * * * *`
- **Jobs:** `manage-portfolios`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `//findtorontoevents.ca/audit/data/claudes_test_state.js`, `//findtorontoevents.ca/audit/data/dashboard_payload.js`, `audit_dashboard/data/claudes_test_state.js`, `audit_dashboard/portfolio_manager.py`, `audit_trail/data/dashboard_payload.js`, `data/claudes_test_dashboard.js`, `data/claudes_test_state.js`, `portfolio_manager.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/claudes_test_state.json`, `//findtorontoevents.ca/audit/data/dashboard_payload.json`, `audit_dashboard/data/claudes_test_state.json`, `audit_trail/data/dashboard_payload.json`, `claudes_test_dashboard.json`, `claudes_test_state.json`, `dashboard_payload.json`, `data/claudes_test_dashboard.json`, `data/claudes_test_state.json`

### `clean-ledger-v2-rebuild.yml`

- **Name:** Clean Ledger v2 Rebuild
- **Triggers:** schedule:
- **Cron:** `23 */6 * * *`
- **Jobs:** `rebuild`
- **Scripts:** `tools/build_clean_ledger_v2.py`

### `clear-channel-command.yml`

- **Name:** Clear Channel Command
- **Triggers:** workflow_dispatch:
- **Jobs:** `clear-channel`
- **Scripts:** `signal_aggregator/clear_channel_command.py`

### `closed-picks-command.yml`

- **Name:** Closed Picks Command
- **Triggers:** workflow_dispatch:
- **Jobs:** `send-closed-picks`

### `coinglass-scanner.yml`

- **Name:** Coinglass DNA Scanner
- **Triggers:** schedule:
- **Cron:** `32 * * * *`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `coinglass_strategies/data/active_picks.js`, `coinglass_strategies/data/reconciled_ids.js`, `safe_push.sh`
- **JSON I/O:** `coinglass_strategies/data/active_picks.json`, `coinglass_strategies/data/reconciled_ids.json`

### `commodities-agent.yml`

- **Name:** Commodities Agent
- **Triggers:** schedule:
- **Cron:** `29 10 * * 1-5`, `29 20 * * 1-5`
- **Jobs:** `commodities-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/commodity_cot_contrarian_signals.js`, `non_crypto_agent/data/commodities_picks.js`
- **JSON I/O:** `alpha_engine/data/commodity_cot_contrarian_signals.json`, `non_crypto_agent/data/commodities_picks.json`

### `conflict-marker-check.yml`

- **Name:** Conflict Marker Check
- **Triggers:** —
- **Jobs:** `scan`

### `consensus-outcome-tracker.yml`

- **Name:** Consensus Outcome Tracker
- **Triggers:** schedule:
- **Cron:** `2/30 * * * *`
- **Jobs:** `track-outcomes`
- **Scripts:** `cross_aggregation/data/consensus_outcomes.js`
- **JSON I/O:** `cross_aggregation/data/consensus_outcomes.json`

### `contested-pick-checker.yml`

- **Name:** Contested Pick Checker (Claude vs Antigravity)
- **Triggers:** schedule:
- **Cron:** `27 * * * *`
- **Jobs:** `check-contested`
- **Scripts:** `.github/scripts/safe_push.sh`, `cross_aggregation/contested_pick_checker.py`, `cross_aggregation/data/contested_picks_tracker.js`
- **JSON I/O:** `cross_aggregation/data/contested_picks_tracker.json`

### `continuous-improvement-monitor.yml`

- **Name:** Continuous Improvement Monitor
- **Triggers:** schedule:
- **Cron:** `11 */2 * * *`
- **Jobs:** `monitor`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `alpha_engine/__init__.py`, `alpha_engine/data/continuous_improvement_history.js`, `alpha_engine/data/continuous_improvement_report.js`
- **JSON I/O:** `alpha_engine/data/continuous_improvement_history.json`, `alpha_engine/data/continuous_improvement_report.json`

### `conviction-picks.yml`

- **Name:** Conviction Picks Ultra-Selective Discord Alert
- **Triggers:** workflow_dispatch:
- **Cron:** `50 * * * *`
- **Jobs:** `conviction-picks`
- **Scripts:** `.github/scripts/safe_push.sh`, `cross_aggregation/data/conviction_picks.js`, `cross_aggregation/data/conviction_sent.js`
- **JSON I/O:** `cross_aggregation/data/conviction_picks.json`, `cross_aggregation/data/conviction_sent.json`

### `copy-trader-forward-test.yml`

- **Name:** Copy Trader Forward Test
- **Triggers:** schedule:
- **Cron:** `32 * * * *`
- **Jobs:** `forward-test`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/portfolio_copytrader.js`, `alpha_engine/data/portfolio_copytrader_raw.js`, `alpha_engine/portfolio_tracker_copytrader.py`, `alpha_engine/portfolio_tracker_copytrader_raw.py`, `copy_trader_intel/outcome_resolver.py`, `safe_push.sh`
- **JSON I/O:** `alpha_engine/data/portfolio_copytrader.json`, `alpha_engine/data/portfolio_copytrader_raw.json`

### `copy-trader-intelligence.yml`

- **Name:** Copy Trader Intelligence  Scrape + Analyze + Track
- **Triggers:** schedule:
- **Cron:** `53 * * * *`
- **Jobs:** `copy-trader-scan`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/copy_trader_patterns.js`, `alpha_engine/data/portfolio_1x.js`, `alpha_engine/data/portfolio_20x.js`, `alpha_engine/data/portfolio_copytrader.js`, `alpha_engine/data/portfolio_copytrader_dashboard.js`, `alpha_engine/pick_freshness.py`, `alpha_engine/portfolio_tracker_1x.py`, `alpha_engine/portfolio_tracker_20x.py`, `alpha_engine/portfolio_tracker_copytrader.py`, `copy_trader_intel/data/active_picks.js`, `copy_trader_intel/data/source_freshness.js`, `copy_trader_intel/generate_dashboard_data.py`, `copy_trader_intel/main.py`, `copy_trader_intel/performance_tracker.py`, `copy_trader_intel/technical_analyzer.py`
- **JSON I/O:** `active_picks.json`, `aggregator_trader_database.json`, `alpha_engine/data/active_picks.json`, `alpha_engine/data/copy_trader_patterns.json`, `alpha_engine/data/portfolio_1x.json`, `alpha_engine/data/portfolio_20x.json`, `alpha_engine/data/portfolio_copytrader.json`, `alpha_engine/data/portfolio_copytrader_dashboard.json`, `alpha_picks.json`, `bitget_trader_profiles.json`, `bybit_picks.json`, `bybit_trader_profiles.json`, `copy_trader_intel/data/active_picks.json`, `copy_trader_intel/data/source_freshness.json`, `dex_picks.json`, `dex_trader_profiles.json`, `dydx_picks.json`, `gains_picks.json`, `gate_picks.json`, `gate_trader_profiles.json` … (+11)

### `copytrader-tracker.yml`

- **Name:** Copy Trader Portfolio Tracker
- **Triggers:** schedule:
- **Cron:** `40 */2 * * *`
- **Jobs:** `track-copytrader`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/portfolio_copytrader.js`, `alpha_engine/portfolio_tracker_copytrader.py`
- **JSON I/O:** `alpha_engine/data/portfolio_copytrader.json`

### `correlation-monitor.yml`

- **Name:** Cross-Asset Correlation Monitor
- **Triggers:** schedule:
- **Cron:** `42 0,6,12,18 * * *`
- **Jobs:** `correlation-monitor`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/correlation_monitor.py`, `alpha_engine/data/correlation_report.js`
- **JSON I/O:** `alpha_engine/data/correlation_report.json`

### `cross-aggregator.yml`

- **Name:** Cross-System Signal Aggregator
- **Triggers:** schedule:
- **Cron:** `40,10 * * * *`
- **Jobs:** `aggregate`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/closed_picks.js`, `cross_aggregation/aggregator.py`, `cross_aggregation/data/beta_score_tracker.js`, `cross_aggregation/data/consensus_outcomes.js`, `cross_aggregation/data/forward_test_results.js`, `cross_aggregation/data/super_signals.js`, `data/aggregated_picks.js`, `data/elite_picks.js`, `data/experimental_picks.js`, `data/freshpicks_consensus_sent.js`, `data/freshpicks_gate_state.js`, `mercury2/data/closed_picks.js`, `ml_battleground/system_f_clawsofdoom/data/closed_picks.js`, `signal_aggregator/audit_push.py`, `smart_money/data/active_picks.js`, `smart_money/scanner.py`
- **JSON I/O:** `aggregated_picks.json`, `alpha_engine/data/closed_picks.json`, `cross_aggregation/data/beta_score_tracker.json`, `cross_aggregation/data/consensus_outcomes.json`, `cross_aggregation/data/forward_test_results.json`, `cross_aggregation/data/super_signals.json`, `data/aggregated_picks.json`, `data/elite_picks.json`, `data/experimental_picks.json`, `data/freshpicks_consensus_sent.json`, `data/freshpicks_gate_state.json`, `mercury2/data/closed_picks.json`, `ml_battleground/system_f_clawsofdoom/data/closed_picks.json`, `smart_money/data/active_picks.json`

### `cross-db-audit.yml`

- **Name:** Cross-DB Strategy Consistency Audit
- **Triggers:** schedule:
- **Cron:** `7 6 * * *`
- **Jobs:** `cross-db-audit`
- **Scripts:** `audit_dashboard/data/cross_db_audit.js`, `db_env.py`, `tools/cross_db_consistency.py`
- **JSON I/O:** `audit_dashboard/data/cross_db_audit.json`

### `crypto-intraday-sim.yml`

- **Name:** crypto intraday sim
- **Triggers:** schedule:
- **Cron:** `7,37 * * * *`
- **Jobs:** `tick`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `/tmp/bridge.js`, `reports/forward_observations.js`, `safe_commit_push.sh`, `tools/pilot_forward_bridge.py`, `verified_strategies/paper_pilot/crypto_intraday_sim.py`, `verified_strategies/paper_pilot/crypto_intraday_sim_paper_log.js`, `verified_strategies/paper_pilot/crypto_intraday_sim_state.js`
- **JSON I/O:** `/tmp/bridge.json`, `reports/forward_observations.json`, `verified_strategies/paper_pilot/crypto_intraday_sim_paper_log.json`, `verified_strategies/paper_pilot/crypto_intraday_sim_state.json`

### `crypto-ml-tracker.yml`

- **Name:** Crypto Gainer ML Live Tracker
- **Triggers:** schedule:
- **Cron:** `45 * * * *`
- **Jobs:** `predict-and-track`
- **Scripts:** `.github/scripts/safe_push.sh`, `crypto_gainer_ml/tracker/live_picks.js`, `crypto_gainer_ml/tracker/performance_summary.js`, `crypto_gainer_ml/tracker/pick_history.js`, `crypto_gainer_ml/tracker/scorecard.js`, `live_predictor.py`, `updates/data/cursor_ml_history.js`, `updates/data/cursor_ml_performance.js`, `updates/data/cursor_ml_picks.js`, `updates/data/cursor_ml_scorecard.js`
- **JSON I/O:** `crypto_gainer_ml/tracker/live_picks.json`, `crypto_gainer_ml/tracker/performance_summary.json`, `crypto_gainer_ml/tracker/pick_history.json`, `crypto_gainer_ml/tracker/scorecard.json`, `updates/data/cursor_ml_history.json`, `updates/data/cursor_ml_performance.json`, `updates/data/cursor_ml_picks.json`, `updates/data/cursor_ml_scorecard.json`

### `crypto-ohlcv-refresh.yml`

- **Name:** crypto-ohlcv refresh
- **Triggers:** —
- **Cron:** `52 */4 * * *`
- **Jobs:** `refresh`
- **Scripts:** `tools/refresh_crypto_ohlcv.py`

### `crypto-smart-picks.yml`

- **Name:** CRYPTO SMART PICKS - Portfolio A/B/C/D Scanner
- **Triggers:** schedule:
- **Cron:** `41 */2 * * *`
- **Jobs:** `crypto-smart-picks`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/crypto_portfolio_backtest.js`, `alpha_engine/data/crypto_smart_picks.js`, `crypto_portfolio_backtest.py`, `crypto_smart_picks.py`, `tools/coingecko_adv_fetcher.py`
- **JSON I/O:** `alpha_engine/data/crypto_portfolio_backtest.json`, `alpha_engine/data/crypto_smart_picks.json`

### `crypto-test-portfolios.yml`

- **Name:** Crypto Test Portfolios
- **Triggers:** schedule:
- **Cron:** `26 */4 * * *`
- **Jobs:** `portfolio-tracker`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/crypto_test_portfolios.py`, `alpha_engine/data/crypto_portfolio_results.js`, `alpha_engine/data/crypto_portfolio_state.js`
- **JSON I/O:** `alpha_engine/data/crypto_portfolio_results.json`, `alpha_engine/data/crypto_portfolio_state.json`

### `crypto-winner-scan.yml`

- **Name:** Crypto Winner Scanner  Auto Scan
- **Triggers:** schedule:
- **Cron:** `2 */6 * * *`, `2 3 * * 0`
- **Jobs:** `scan-and-track`

### `daily-feed-summary.yml`

- **Name:** Daily Feed Summary
- **Triggers:** schedule:
- **Cron:** `40 */2 * * *`
- **Jobs:** `generate-summary`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/safe_push.sh`, `/findtorontoevents.ca/daily-feed/data/summary.js`, `daily-feed/data/summary.js`, `scripts/daily_feed_summary.py`
- **JSON I/O:** `/findtorontoevents.ca/daily-feed/data/summary.json`, `daily-feed/data/summary.json`

### `daily-miracle-scan.yml`

- **Name:** Daily Miracle DayTrades Scan
- **Triggers:** schedule:
- **Cron:** `1 23 * * 1-5`
- **Jobs:** `miracle-scan`

### `daily-picks-snapshot.yml`

- **Name:** Daily Picks Snapshot  Crypto, Forex & Stocks
- **Triggers:** schedule:
- **Cron:** `2 22 * * 1-5`, `2 5 * * 1`
- **Jobs:** `daily-snapshot`

### `daily-prices-yf-refresh.yml`

- **Name:** Daily Prices yfinance Refresh
- **Triggers:** schedule:
- **Cron:** `33 8 * * 1-5`
- **Jobs:** `refresh`
- **Scripts:** `tools/refresh_daily_prices_yf.py`

### `daily-scrutiny-engine.yml`

- **Name:** Daily Per-Class Scrutiny Engine
- **Triggers:** schedule:
- **Cron:** `37 7 * * *`
- **Jobs:** `scrutiny`
- **Scripts:** `.github/scripts/safe_push.sh`, `github.sh`, `tools/auto_shutdown_monitor.py`, `tools/check_one_sided_resolution.py`, `tools/per_class_scrutiny_engine.py`

### `daily-stock-refresh.yml`

- **Name:** Daily Stock Data Refresh
- **Triggers:** schedule:
- **Cron:** `41 22 * * 1-5`, `41 14 * * 1-5`
- **Jobs:** `refresh-stock-data`

### `daily-top-picks-filter.yml`

- **Name:** Daily Top-Picks Filter
- **Triggers:** schedule:
- **Cron:** `20 */4 * * *`
- **Jobs:** `regenerate`
- **Scripts:** `audit_dashboard/data/daily_top_picks_filter.js`, `tools/daily_top_picks_filter.py`, `tools/deploy_audit_files.py`
- **JSON I/O:** `audit_dashboard/data/daily_top_picks_filter.json`

### `daily_runs.yml`

- **Name:** Daily Runs
- **Triggers:** schedule:
- **Cron:** `10 0 * * *`
- **Jobs:** `run-daily`
- **Scripts:** `corr_pruner.py`, `garch_vol.py`, `hmm_regime.py`, `kelly_sizer.py`, `meta_label.py`

### `darwin-evolution.yml`

- **Name:** DARWIN ENGINE - DNA Evolution Pipeline
- **Triggers:** schedule:
- **Cron:** `49 * * * *`
- **Jobs:** `evolve`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `genome/audit_ensemble_evolver.py`, `genome/darwin_portfolio_tracker.py`, `genome/ensemble_evolver.py`, `genome/failure_evolver.py`, `genome/genetic_programmer.py`, `genome/mape_evolver.py`, `genome/revive_stale_systems.py`

### `dashboard-pick-trader.yml`

- **Name:** Dashboard Pick Trader
- **Triggers:** schedule:
- **Cron:** `38 * * * *`
- **Jobs:** `trade-dashboard-picks`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/dashboard_pick_trader.py`, `alpha_engine/data/dashboard_trader_log.js`, `alpha_engine/data/portfolio_1x.js`, `alpha_engine/data/portfolio_20x.js`
- **JSON I/O:** `alpha_engine/data/dashboard_trader_log.json`, `alpha_engine/data/portfolio_1x.json`, `alpha_engine/data/portfolio_20x.json`

### `data-pipeline-test.yml`

- **Name:** Data Pipeline Reliability Test
- **Triggers:** schedule:
- **Cron:** `6 */6 * * *`
- **Jobs:** `test-data-sources`
- **Scripts:** `.github/scripts/safe_push.sh`, `tools/data_pipeline_healthcheck.py`
- **JSON I/O:** `data_source_health.json`

### `db-backup-email.yml`

- **Name:** FINDTORONTOEVENTS.CA Database Backups
- **Triggers:** schedule:
- **Cron:** `32 4 * * *`
- **Jobs:** `backup-source-site`

### `db-credentials-test.yml`

- **Name:** DB Credentials Test
- **Triggers:** workflow_dispatch:
- **Jobs:** `test-db-credentials`
- **Scripts:** `tools/test_db_credentials.py`

### `db-freshness-guardian.yml`

- **Name:** DB Freshness Guardian
- **Triggers:** schedule:
- **Cron:** `12 * * * *`
- **Jobs:** `freshness-check`
- **Scripts:** `audit_dashboard/data/db_freshness.js`, `db_env.py`, `tools/db_freshness_check.py`, `tools/db_freshness_verdict.py`
- **JSON I/O:** `audit_dashboard/data/db_freshness.json`

### `db-password-leak-guard.yml`

- **Name:** DB Password Leak Guard
- **Triggers:** pull_request:
- **Jobs:** `scan-new-additions`
- **Scripts:** `github.event.pull_request.base.sh`, `github.event.pull_request.head.sh`

### `db-sync-bidirectional.yml`

- **Name:** DB Sync: Bi-directional User Data
- **Triggers:** schedule:
- **Cron:** `41 8 * * *`
- **Jobs:** `bidirectional-sync`

### `db-sync-to-mirror.yml`

- **Name:** DB Sync: findtorontoevents.ca  torontoevent.net
- **Triggers:** schedule:
- **Cron:** `58 6 * * *`
- **Jobs:** `sync-databases`

### `deals-refresh.yml`

- **Name:** Deals & Freebies  Verify & Refresh
- **Triggers:** schedule:
- **Cron:** `41 14 * * 1`, `41 14 1 * *`
- **Jobs:** `verify-deals`

### `decile-separation-test.yml`

- **Name:** Decile Separation Test
- **Triggers:** schedule:
- **Cron:** `47 6 * * *`
- **Jobs:** `decile-test`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/closed_picks.js`, `alpha_engine/decile_separation_test.py`, `data/decile_test.js`
- **JSON I/O:** `alpha_engine/data/closed_picks.json`, `data/decile_test.json`

### `deploy-alpha-dashboard.yml`

- **Name:** Deploy Alpha Engine Dashboard
- **Triggers:** push:
- **Jobs:** `deploy`

### `deploy-battleground-ftp.yml`

- **Name:** Deploy Battleground to FTP
- **Triggers:** push:
- **Cron:** `59 * * * *`
- **Jobs:** `deploy`
- **Scripts:** `.github/notify-failure.sh`, `battleground/app.js`

### `deploy-bestiejob-page.yml`

- **Name:** Deploy BESTIEJOB page
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy`
- **Scripts:** `docs/bestiejob/data/verified_leads.js`
- **JSON I/O:** `docs/bestiejob/data/verified_leads.json`

### `deploy-competition-to-site.yml`

- **Name:** Deploy Competition to Live Site
- **Triggers:** push:
- **Jobs:** `deploy`
- **Scripts:** `STOCKS/competition/competition-crypto.js`, `STOCKS/competition/competition-forex.js`, `STOCKS/competition/competition-meme_coins.js`, `STOCKS/competition/competition-penny_stocks.js`, `STOCKS/competition/competition-slim.js`, `STOCKS/competition/competition-stocks.js`, `STOCKS/competition/forward_picks.js`, `audit_dashboard/data/claudes_test_dashboard.js`, `audit_dashboard/data/claudes_test_state.js`, `backtest_cursor.py`, `bootstrap_claudes_test_state.py`, `cross_aggregation/data/conflict_lessons_learned.js`, `cross_aggregation/data/consensus_outcomes.js`, `cross_aggregation/data/contested_picks_tracker.js`, `cross_aggregation/data/super_signals.js`, `simpleton_backtest.py`, `simpleton_backtester.py`, `tools/bootstrap_claudes_test_state.py`
- **JSON I/O:** `STOCKS/competition/competition-crypto.json`, `STOCKS/competition/competition-forex.json`, `STOCKS/competition/competition-meme_coins.json`, `STOCKS/competition/competition-penny_stocks.json`, `STOCKS/competition/competition-slim.json`, `STOCKS/competition/competition-stocks.json`, `STOCKS/competition/forward_picks.json`, `audit_dashboard/data/claudes_test_dashboard.json`, `audit_dashboard/data/claudes_test_state.json`, `claudes_test_dashboard.json`, `claudes_test_state.json`, `cross_aggregation/data/conflict_lessons_learned.json`, `cross_aggregation/data/consensus_outcomes.json`, `cross_aggregation/data/contested_picks_tracker.json`, `cross_aggregation/data/super_signals.json`

### `deploy-fc-api-env-godaddy.yml`

- **Name:** Deploy fc/api/.env to GoDaddy (torontoevent.net)
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy-env`

### `deploy-fc-api-hotfix.yml`

- **Name:** Deploy FC API Hotfix (3 domains)
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy`

### `deploy-fc-frontend.yml`

- **Name:** Deploy FavCreators Frontend (/fc/)
- **Triggers:** push:
- **Jobs:** `deploy`

### `deploy-findcryptopairs-ftp.yml`

- **Name:** Deploy FindCryptoPairs to FTP
- **Triggers:** push:
- **Cron:** `21 */6 * * *`
- **Jobs:** `deploy`

### `deploy-friendtracker.yml`

- **Name:** Deploy FriendTracker
- **Triggers:** push:
- **Jobs:** `deploy`
- **Scripts:** `//findtorontoevents.ca/friendtracker/script.js`

### `deploy-fte-events-json.yml`

- **Name:** Deploy findtorontoevents.ca next/events.json
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy`
- **Scripts:** `.github/scripts/fix_orphan_submodules.sh`, `//findtorontoevents.ca/metadata.js`, `//findtorontoevents.ca/next/events.js`, `/next/events.js`, `/tmp/events_bak.js`, `TORONTOEVENTS_ANTIGRAVITY/metadata.js`, `data/metadata.js`, `next/events.js`, `next/metadata.js`
- **JSON I/O:** `//findtorontoevents.ca/metadata.json`, `//findtorontoevents.ca/next/events.json`, `/next/events.json`, `/tmp/events_bak.json`, `TORONTOEVENTS_ANTIGRAVITY/metadata.json`, `data/metadata.json`, `events.json`, `last_update.json`, `metadata.json`, `next/events.json`, `next/metadata.json`

### `deploy-fte-index.yml`

- **Name:** Deploy findtorontoevents.ca core site
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy`
- **Scripts:** `//findtorontoevents.ca/next/events.js`, `/next/events.js`, `findtorontoevents.ca/events.js`, `findtorontoevents.ca/last_update.js`, `findtorontoevents.ca/next/events.js`, `hashlib.sh`, `next/events.js`
- **JSON I/O:** `//findtorontoevents.ca/next/events.json`, `/next/events.json`, `events.json`, `findtorontoevents.ca/events.json`, `findtorontoevents.ca/last_update.json`, `findtorontoevents.ca/next/events.json`, `last_update.json`, `next/events.json`

### `deploy-fte-integrations.yml`

- **Name:** Deploy findtorontoevents.ca integrations page
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy`

### `deploy-movies-status-oracle.yml`

- **Name:** Deploy MOVIESHOWS3 Status Oracle (one file)
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy`
- **Scripts:** `tools/run_movies_refresh.py`

### `deploy-movieshows-all.yml`

- **Name:** Deploy MOVIESHOWS2 + MOVIESHOWS3 (All 3 Domains)
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy`
- **Scripts:** `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS/ms1-upgrade-toast.js`, `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/categories.js`, `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/db-connector.js`, `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/features.js`, `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/freestyle.js`, `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/motivation.js`, `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/ms2-enhancer.js`, `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/script.js`, `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/scroll-fix.js`, `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/ui-cleanup.js`, `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/ui-minimal.js`, `run_movies_refresh.py`, `tools/run_movies_refresh.py`

### `deploy-movieshows2.yml`

- **Name:** Deploy MOVIESHOWS2 API
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy`
- **Scripts:** `hashlib.sh`

### `deploy-movieshows3-hotfix.yml`

- **Name:** Deploy MOVIESHOWS3 Hotfix
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy`
- **Scripts:** `run_movies_refresh.py`

### `deploy-riseoftheclaw.yml`

- **Name:** Deploy Rise of the Claw Dashboard
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `49,2 * * * *`
- **Jobs:** `deploy`
- **Scripts:** `.github/scripts/safe_push.sh`, `//findtorontoevents.ca/audit/data/dashboard_data.js`, `//findtorontoevents.ca/audit/data/dashboard_payload.js`, `KIMI_RISEOFTHECLAW/audit_push.py`, `KIMI_RISEOFTHECLAW/data/active_picks.js`, `KIMI_RISEOFTHECLAW/data/algorithms.js`, `KIMI_RISEOFTHECLAW/data/freshpicks_sent.js`, `KIMI_RISEOFTHECLAW/data/live_competition.js`, `KIMI_RISEOFTHECLAW/data/live_signals_now.js`, `KIMI_RISEOFTHECLAW/data/paper_portfolio.js`, `KIMI_RISEOFTHECLAW/data/signal_tracking.js`, `KIMI_RISEOFTHECLAW/live_scanner.py`, `KIMI_RISEOFTHECLAW/signal_tracker.py`, `STOCKS/competition/competition-slim.js`, `_site/asterdex/data/dashboard.js`, `_site/audit/antigravity_picks_data.js`, `_site/audit/data/dashboard_data.js`, `_site/audit/data/dashboard_payload.js`, `_site/audit/data/grok_top_picks.js`, `_site/audit/data/kimi_best_3_current.js`, `_site/audit/data/kimi_top_3_live_picks.js`, `_site/audit/data/mercury_top_picks.js`, `_site/audit/data/stock_prices.js`, `_site/audit/data/universal_resolved_picks.js`, `_site/audit/symbol_predictability.js` … (+65)
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `//findtorontoevents.ca/audit/data/dashboard_payload.json`, `KIMI_RISEOFTHECLAW/data/active_picks.json`, `KIMI_RISEOFTHECLAW/data/algorithms.json`, `KIMI_RISEOFTHECLAW/data/freshpicks_sent.json`, `KIMI_RISEOFTHECLAW/data/live_competition.json`, `KIMI_RISEOFTHECLAW/data/live_signals_now.json`, `KIMI_RISEOFTHECLAW/data/paper_portfolio.json`, `KIMI_RISEOFTHECLAW/data/signal_tracking.json`, `STOCKS/competition/competition-slim.json`, `_site/asterdex/data/dashboard.json`, `_site/audit/antigravity_picks_data.json`, `_site/audit/data/dashboard_data.json`, `_site/audit/data/dashboard_payload.json`, `_site/audit/data/grok_top_picks.json`, `_site/audit/data/kimi_best_3_current.json`, `_site/audit/data/kimi_top_3_live_picks.json`, `_site/audit/data/mercury_top_picks.json`, `_site/audit/data/stock_prices.json`, `_site/audit/data/universal_resolved_picks.json` … (+67)

### `deploy-vetted-picks.yml`

- **Name:** Deploy Vetted Master-Picks
- **Triggers:** workflow_dispatch:
- **Cron:** `44 */4 * * *`
- **Jobs:** `deploy-vetted-picks`
- **Scripts:** `.github/scripts/safe_push.sh`, `signal_aggregator/data/master_picks_history.js`, `signal_aggregator/data/master_picks_tracker.js`, `signal_aggregator/deploy_vetted_picks.py`
- **JSON I/O:** `signal_aggregator/data/master_picks_history.json`, `signal_aggregator/data/master_picks_tracker.json`

### `discord-bot.yml`

- **Name:** Discord Bot  Persistent
- **Triggers:** workflow_dispatch:
- **Cron:** `7 */6 * * *`
- **Jobs:** `run-bot`
- **Scripts:** `discord.py`, `discord_bot.py`

### `discord-heartbeat.yml`

- **Name:** Discord Channel Heartbeat
- **Triggers:** schedule:
- **Cron:** `11 */4 * * *`
- **Jobs:** `heartbeat`
- **Scripts:** `scripts/discord_heartbeat.py`

### `discord-token-selftest.yml`

- **Name:** Discord Token Selftest
- **Triggers:** workflow_dispatch:
- **Jobs:** `selftest`
- **Scripts:** `/tmp/me.js`, `/tmp/post.js`
- **JSON I/O:** `/tmp/me.json`, `/tmp/post.json`

### `discord_status.yml`

- **Name:** ANTIGRAVITY ML  Hourly Discord Status + Picks (DISABLED)
- **Triggers:** schedule:
- **Cron:** `33 * * * *`
- **Jobs:** `post-status`
- **Scripts:** `ml_crypto_predictor/enhanced_models/discord_status.py`

### `dna-mutation-cycle.yml`

- **Name:** DNA Mutation Cycle
- **Triggers:** schedule:
- **Cron:** `10 5 * * *`
- **Jobs:** `mutation-cycle`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/dna_mutations.js`, `alpha_engine/dna_mutation_engine.py`, `data/closed_picks.js`
- **JSON I/O:** `alpha_engine/data/dna_mutations.json`, `data/closed_picks.json`, `dna_mutations.json`

### `dna_strategy_pipeline.yml`

- **Name:** DNA Strategy Pipeline
- **Triggers:** push:
- **Cron:** `30 */4 * * *`
- **Jobs:** `evolve-strategies`, `generate-picks`, `phoenix-revival`, `notify`, `factory-register`, `check-promotions`, `evaluate-promotions`
- **Scripts:** `.github/scripts/safe_push.sh`, `battleground/data/dna_factory_registry.js`, `genome/active_picks.js`, `genome/dna_strategy_factory.py`, `genome/evolve_strategies.py`, `genome/generate_picks.py`, `genome/progressive_promotion.py`, `progressive_promotion.py`
- **JSON I/O:** `battleground/data/dna_factory_registry.json`, `genome/active_picks.json`

### `dxy-state-update.yml`

- **Name:** DXY State Update
- **Triggers:** schedule:
- **Cron:** `54 13 * * 1-5`
- **Jobs:** `dxy-update`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/dxy_state.js`, `alpha_engine/dxy_booster.py`, `safe_push.sh`, `tools/dxy_state_updater.py`
- **JSON I/O:** `alpha_engine/data/dxy_state.json`

### `dynamic-alpha-engine.yml`

- **Name:** ALPHA ENGINE - Dynamic Runner (Cloud or Local)
- **Triggers:** schedule:
- **Cron:** `23 */2 * * *`
- **Jobs:** `wsl-direct`, `alpha-engine`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/production_scanner.py`, `production_scanner.py`, `safe_push.sh`

### `dynamic-universe.yml`

- **Name:** Dynamic Universe Scanner
- **Triggers:** schedule:
- **Cron:** `10 */2 * * *`
- **Jobs:** `update-universe`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/dynamic_universe.js`, `alpha_engine/dynamic_universe.py`
- **JSON I/O:** `alpha_engine/data/dynamic_universe.json`

### `edge-decay-check.yml`

- **Name:** Edge decay monitor
- **Triggers:** —
- **Cron:** `4 7 * * 1-5`
- **Jobs:** `monitor`
- **Scripts:** `audit_trail/data/edge_decay_report.js`, `tools/edge_decay_monitor.py`
- **JSON I/O:** `audit_trail/data/edge_decay_report.json`

### `edge-stability-daily.yml`

- **Name:** Edge stability refresh
- **Triggers:** —
- **Cron:** `18 1 * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_push.sh`
- **JSON I/O:** `dashboard_payload.json`

### `edge-stability-refresh.yml`

- **Name:** Edge stability refresh
- **Triggers:** —
- **Cron:** `29 0 * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_push.sh`, `//findtorontoevents.ca/audit/data/dashboard_payload.js`, `audit_trail/data/dashboard_payload.js`, `safe_push.sh`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_payload.json`, `audit_trail/data/dashboard_payload.json`, `dashboard_payload.json`

### `ema-retracement-scan.yml`

- **Name:** EMA Retracement Mean Reversion Scanner
- **Triggers:** schedule:
- **Cron:** `46 * * * *`
- **Jobs:** `ema-retracement`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/ema_retracement_backtest.js`, `alpha_engine/ema_retracement_strategy.py`
- **JSON I/O:** `alpha_engine/data/ema_retracement_backtest.json`

### `enhanced-ml-crypto.yml`

- **Name:** Enhanced ML Crypto Train & Predict
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `38 2 * * *`, `38 */2 * * *`
- **Jobs:** `enhanced-ml`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/ml_reviver_picks.js`, `crypto_gainer_ml/tracker/enhanced_ml_picks.js`, `feature_engine.py`, `ml_crypto_predictor/enhanced_models/ab_tests/ab_test_report.js`, `ml_crypto_predictor/enhanced_models/export_picks.py`, `ml_crypto_predictor/enhanced_models/results/current_regime.js`, `ml_crypto_predictor/enhanced_models/results/training_summary.js`, `ml_reviver_merger.py`, `ml_strategy_reviver.py`, `updates/data/enhanced_ml_ab_test.js`, `updates/data/enhanced_ml_predictions.js`, `updates/data/enhanced_ml_regime.js`, `updates/data/enhanced_ml_training.js`
- **JSON I/O:** `active_picks.json`, `alpha_engine/data/active_picks.json`, `alpha_engine/data/ml_reviver_picks.json`, `crypto_gainer_ml/tracker/enhanced_ml_picks.json`, `ml_crypto_predictor/enhanced_models/ab_tests/ab_test_report.json`, `ml_crypto_predictor/enhanced_models/results/current_regime.json`, `ml_crypto_predictor/enhanced_models/results/training_summary.json`, `updates/data/enhanced_ml_ab_test.json`, `updates/data/enhanced_ml_predictions.json`, `updates/data/enhanced_ml_regime.json`, `updates/data/enhanced_ml_training.json`

### `eq-forward-tracker.yml`

- **Name:** EQ forward tracker (EQ-04/EQ-05)
- **Triggers:** schedule:
- **Cron:** `47 5 * * *`
- **Jobs:** `track`
- **Scripts:** `/tmp/state_changed.py`, `docs/strategy_hub/hypothesis_links.js`, `reports/forward_observations.js`, `research/theory_lab/eq_forward_state.js`, `tools/eq_forward_tracker.py`
- **JSON I/O:** `docs/strategy_hub/hypothesis_links.json`, `reports/forward_observations.json`, `research/theory_lab/eq_forward_state.json`

### `equities-agent.yml`

- **Name:** Equities & Stocks Agent
- **Triggers:** schedule:
- **Cron:** `14 13 * * 1-5`, `14 21 * * 1-5`
- **Jobs:** `equities-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `non_crypto_agent/data/equities_picks.js`
- **JSON I/O:** `equities_picks.json`, `non_crypto_agent/data/equities_picks.json`

### `etf-agent.yml`

- **Name:** ETF Agent
- **Triggers:** schedule:
- **Cron:** `22 14 * * 1-5`
- **Jobs:** `etf-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `non_crypto_agent/data/etf_picks.js`
- **JSON I/O:** `non_crypto_agent/data/etf_picks.json`

### `etf-bond-scanner.yml`

- **Name:** ETF & Bond Scanner
- **Triggers:** schedule:
- **Cron:** `29 13 * * 1-5`, `29 14 * * 1-5`
- **Jobs:** `etf-scan`, `bond-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/active_picks_bond.js`, `alpha_engine/data/scanner_output/active_picks_bond.js`, `alpha_engine/data/scanner_output/active_picks_etf.js`, `audit_trail/dashboard_generator.py`, `scanner_output/active_picks_bond.js`
- **JSON I/O:** `active_picks.json`, `active_picks_bond.json`, `alpha_engine/data/active_picks.json`, `alpha_engine/data/active_picks_bond.json`, `alpha_engine/data/scanner_output/active_picks_bond.json`, `alpha_engine/data/scanner_output/active_picks_etf.json`, `scanner_output/active_picks_bond.json`

### `etf-forward-tracker.yml`

- **Name:** ETF forward tracker (ET-02/03/04/05/07)
- **Triggers:** schedule:
- **Cron:** `43 5 * * *`
- **Jobs:** `track`
- **Scripts:** `/tmp/state_changed.py`, `docs/strategy_hub/hypothesis_links.js`, `reports/forward_observations.js`, `research/theory_lab/etf_forward_state.js`, `tools/etf_forward_tracker.py`
- **JSON I/O:** `docs/strategy_hub/hypothesis_links.json`, `reports/forward_observations.json`, `research/theory_lab/etf_forward_state.json`

### `etf-trend-forward-month-end.yml`

- **Name:** ETF Trend Forward Clock (month-end)
- **Triggers:** schedule:
- **Cron:** `40 22 * * 2-6`
- **Jobs:** `month-end`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `reports/etf_trend_forward/positions.js`, `safe_commit_push.sh`, `tools/etf_trend_forward_clock.py`, `tools/etf_trend_price_refresh.py`
- **JSON I/O:** `positions.json`, `reports/etf_trend_forward/positions.json`

### `fast-stocks-competition.yml`

- **Name:** Fast Stocks Competition  High Frequency Scanner
- **Triggers:** workflow_dispatch
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `STOCKS/competition/fast_forward_picks.js`, `alpha_engine/strategies/mean_reversion_strategies.py`, `audit_trail/dashboard_generator.py`, `run_fast_competition.py`
- **JSON I/O:** `STOCKS/competition/fast_forward_picks.json`, `dashboard_payload.json`

### `fc-crypto-pro.yml`

- **Name:** FC-CRYPTO PRO Top Actionable Picks
- **Triggers:** workflow_dispatch:
- **Cron:** `53 */2 * * *`
- **Jobs:** `fc-crypto-pro`
- **Scripts:** `.github/scripts/safe_push.sh`, `battleground/data/active_picks.js`, `battleground/data/closed_picks.js`, `battleground/export_top_picks.py`, `data/fc_crypto_pro_picks.js`, `fc_crypto_pro.py`
- **JSON I/O:** `battleground/data/active_picks.json`, `battleground/data/closed_picks.json`, `data/fc_crypto_pro_picks.json`

### `feature-signals-hourly.yml`

- **Name:** Feature Signals — Non-LLM Emitters
- **Triggers:** schedule:
- **Cron:** `26 0,8,16 * * *`
- **Jobs:** `emit`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/feature_signals.js`, `audit_dashboard/data/feature_signals_latest.js`
- **JSON I/O:** `alpha_engine/data/feature_signals.json`, `audit_dashboard/data/feature_signals_latest.json`

### `feature-stability-check.yml`

- **Name:** Feature Stability Check (Weekly)
- **Triggers:** schedule:
- **Cron:** `23 6 * * 1`
- **Jobs:** `feature-stability`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/feature_correlation.js`, `alpha_engine/data/feature_dead_cleanup.js`, `alpha_engine/data/feature_dead_history.js`, `alpha_engine/data/feature_discovery.js`, `alpha_engine/data/feature_importance_history.js`, `alpha_engine/data/feature_stability_report.js`, `alpha_engine/feature_stability_monitor.py`
- **JSON I/O:** `alpha_engine/data/feature_correlation.json`, `alpha_engine/data/feature_dead_cleanup.json`, `alpha_engine/data/feature_dead_history.json`, `alpha_engine/data/feature_discovery.json`, `alpha_engine/data/feature_importance_history.json`, `alpha_engine/data/feature_stability_report.json`

### `feed-health.yml`

- **Name:** Feed Health Check
- **Triggers:** schedule:
- **Cron:** `35 */1 * * *`
- **Jobs:** `health`
- **Scripts:** `//findtorontoevents.ca/audit/data/dashboard_payload.js`, `audit_trail/data/dashboard_payload.js`, `audit_trail/feed_health_check.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_payload.json`, `audit_trail/data/dashboard_payload.json`, `dashboard_payload.json`

### `fetch-movies-v3.yml`

- **Name:** Refresh Movies Databases (50webs + GoDaddy)
- **Triggers:** schedule:
- **Cron:** `3 9 * * *`
- **Jobs:** `refresh`
- **Scripts:** `tools/run_movies_refresh.py`

### `fetch-movies.yml`

- **Name:** Fetch New Movies & TV Shows (Manual)
- **Triggers:** workflow_dispatch:
- **Jobs:** `refresh`
- **Scripts:** `tools/run_movies_refresh.py`

### `fix-battleground.yml`

- **Name:** Fix Battleground Deployment
- **Triggers:** workflow_dispatch:
- **Jobs:** `deploy-battleground`

### `fix-ghost-cards.yml`

- **Name:** Fix Ghost Cards & Thumbnails  All Sites
- **Triggers:** workflow_dispatch:
- **Jobs:** `patch`
- **Scripts:** `tools/patch_thumbnails.py`

### `forex-agent.yml`

- **Name:** Forex Agent
- **Triggers:** schedule:
- **Cron:** `25 0,8,13,17 * * 1-5`
- **Jobs:** `forex-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `non_crypto_agent/data/forex_picks.js`, `non_crypto_quality_gate.py`
- **JSON I/O:** `non_crypto_agent/data/forex_picks.json`

### `forex-smart-picks.yml`

- **Name:** Forex Smart Picks Scanner
- **Triggers:** schedule:
- **Cron:** `7 8,10,12,14 * * 1-5`
- **Jobs:** `forex-smart-picks`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/forex_smart_picks.py`
- **JSON I/O:** `alpha_engine/data/active_picks.json`

### `forward-benchmark-ledger.yml`

- **Name:** Forward Benchmark Ledger Refresh (Daily)
- **Triggers:** —
- **Cron:** `51 8 * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `//findtorontoevents.ca/audit/data/dashboard_data.js`, `audit_dashboard/data/benchmark_prices.js`, `audit_dashboard/data/dashboard_data.js`, `audit_dashboard/data/forward_clock.js`, `reports/pick_excess_returns.js`, `safe_push.sh`, `state/forward_test/ledger.js`, `tools/build_benchmark_prices.py`, `tools/build_forward_clock.py`, `tools/forward_tracker.py`, `tools/pick_excess.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `audit_dashboard/data/benchmark_prices.json`, `audit_dashboard/data/dashboard_data.json`, `audit_dashboard/data/forward_clock.json`, `dashboard_data.json`, `reports/pick_excess_returns.json`, `state/forward_test/ledger.json`

### `forward-ledger-sync.yml`

- **Name:** Forward Ledger — daily sync
- **Triggers:** schedule:
- **Cron:** `37 5 * * *`
- **Jobs:** `sync`
- **Scripts:** `-audit_dashboard/data/benchmark_prices.js`, `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `//findtorontoevents.ca/audit/data/dashboard_data.js`, `/tmp/benchmark_prices.js`, `/tmp/dashboard_data.js`, `audit_dashboard/data/benchmark_prices.js`, `audit_dashboard/data/dashboard_data.js`, `audit_dashboard/data/forward_clock.js`, `state/forward_test/ledger.js`, `tools/build_benchmark_prices.py`, `tools/build_forward_clock.py`, `tools/forward_tracker.py`
- **JSON I/O:** `-audit_dashboard/data/benchmark_prices.json`, `//findtorontoevents.ca/audit/data/dashboard_data.json`, `/tmp/benchmark_prices.json`, `/tmp/dashboard_data.json`, `audit_dashboard/data/benchmark_prices.json`, `audit_dashboard/data/dashboard_data.json`, `audit_dashboard/data/forward_clock.json`, `plan.json`, `state/forward_test/ledger.json`

### `forward-observations-ingest.yml`

- **Name:** forward observations ingest
- **Triggers:** schedule:
- **Cron:** `41 */6 * * *`
- **Jobs:** `ingest`
- **Scripts:** `/tmp/forward_ingest.js`, `/tmp/fwd_ping.js`, `audit_dashboard/data/audit3_ledger.js`, `reports/audit3_confirmatory.js`, `reports/forward_observations.js`, `tools/forward_growth_watchdog.py`
- **JSON I/O:** `/tmp/forward_ingest.json`, `/tmp/fwd_ping.json`, `audit_dashboard/data/audit3_ledger.json`, `reports/audit3_confirmatory.json`, `reports/forward_observations.json`

### `forward-signal-scanner.yml`

- **Name:** Forward Signal Scanner
- **Triggers:** schedule:
- **Cron:** `44 */2 * * *`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `discord_freshpicks_baby.py`, `incubator/backtest_results/forward_signals.js`, `incubator/backtest_team/forward_signal_scanner.py`
- **JSON I/O:** `incubator/backtest_results/forward_signals.json`

### `forward-test-new-strategies.yml`

- **Name:** Forward-Test New Strategies Tracker
- **Triggers:** schedule:
- **Cron:** `43 */6 * * *`
- **Jobs:** `forward-test`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/new_strategy_forward_results.js`, `alpha_engine/forward_test_new_strategies.py`, `safe_push.sh`, `tools/strategy_freeze_gate.py`
- **JSON I/O:** `alpha_engine/data/new_strategy_forward_results.json`, `freeze.json`

### `forward-tracking-v2.yml`

- **Name:** Forward Trade Tracking v2
- **Triggers:** schedule:
- **Cron:** `28 * * * *`
- **Jobs:** `track-signals`
- **Scripts:** `.github/scripts/safe_push.sh`, `KIMI_RISEOFTHECLAW/data/active_picks.js`, `alpha_engine/data/active_picks.js`, `forward_trade_executor_v2.py`, `genome/active_picks.js`, `genome/data/battleground_mutation_picks.js`, `genome/data/confluence_mutation_picks.js`, `genome/data/dna_winner_picks.js`, `genome/data/macd_mutation_picks.js`, `genome/data/momentum_scalp_picks.js`, `genome/data/mutation_lab_picks.js`, `genome/data/pumpwatch_mutation_picks.js`, `genome/data/pumpwatch_v2_picks.js`, `genome/data/rapid_fire_mutation_picks.js`, `genome/data/signal_engine_mutation_picks.js`, `predictions/data/active_predictions.js`
- **JSON I/O:** `KIMI_RISEOFTHECLAW/data/active_picks.json`, `alpha_engine/data/active_picks.json`, `forward_stats.json`, `genome/active_picks.json`, `genome/data/battleground_mutation_picks.json`, `genome/data/confluence_mutation_picks.json`, `genome/data/dna_winner_picks.json`, `genome/data/macd_mutation_picks.json`, `genome/data/momentum_scalp_picks.json`, `genome/data/mutation_lab_picks.json`, `genome/data/pumpwatch_mutation_picks.json`, `genome/data/pumpwatch_v2_picks.json`, `genome/data/rapid_fire_mutation_picks.json`, `genome/data/signal_engine_mutation_picks.json`, `predictions/data/active_predictions.json`

### `forward_test.yml`

- **Name:** Forward Test - Strategy Validation
- **Triggers:** schedule:
- **Cron:** `43 0,4,8,12,16,20 * * *`
- **Jobs:** `forward-test`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/survivor_backtest_results.js`, `results/forward_test_latest.js`
- **JSON I/O:** `alpha_engine/data/survivor_backtest_results.json`, `results/forward_test_latest.json`

### `fred-macro-refresh.yml`

- **Name:** FRED Macro Refresh
- **Triggers:** schedule:
- **Cron:** `57 */6 * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `github.sh`, `tools/data/fred_macro_context.js`, `tools/fred_macro_sidecar.py`
- **JSON I/O:** `tools/data/fred_macro_context.json`

### `funding-rate-collector.yml`

- **Name:** Funding-Rate Archive Collector
- **Triggers:** schedule:
- **Cron:** `42 0 * * *`
- **Jobs:** `collect`
- **Scripts:** `.github/scripts/safe_push.sh`, `tools/funding_rate_collector.py`

### `futures-agent.yml`

- **Name:** Futures Agent
- **Triggers:** schedule:
- **Cron:** `59 14 * * 1-5`, `59 22 * * 1-5`, `59 22 * * 0`
- **Jobs:** `futures-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `bond_scanner.py`, `etf_scanner.py`, `non_crypto_agent/data/futures_picks.js`
- **JSON I/O:** `non_crypto_agent/data/futures_picks.json`

### `fx-cost-overlap.yml`

- **Name:** fx-cost-overlap
- **Triggers:** schedule:
- **Cron:** `48 13 * * 1-5`, `56 13 * * 1-5`, `52 14 * * 1-5`, `57 14 * * 1-5`, `54 15 * * 1-5`, `58 15 * * 1-5`
- **Jobs:** `measure`
- **Scripts:** `.github/scripts/safe_push.sh`, `tools/fx_cost_sampler.py`

### `gainer-predictor.yml`

- **Name:** Gainer Predictor Scanner
- **Triggers:** schedule:
- **Cron:** `30,3 * * * *`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `incubator/agents/claude_code_01/data/gainer_scores_latest.js`, `incubator/agents/claude_code_01/gainer_data_pipeline.py`, `incubator/agents/claude_code_01/gainer_scoring_service.py`
- **JSON I/O:** `gainer_scores_latest.json`, `incubator/agents/claude_code_01/data/gainer_scores_latest.json`

### `gate-config-emit.yml`

- **Name:** Gate Config Emit
- **Triggers:** push:
- **Cron:** `16 5 * * *`
- **Jobs:** `emit`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/gate_config.js`, `audit_trail/quality_gates.py`, `quality_gates.py`, `safe_push.sh`, `tools/emit_gate_config.py`
- **JSON I/O:** `audit_dashboard/data/gate_config.json`, `gate_config.json`

### `genome-daily-pipeline.yml`

- **Name:** DNA Genome Daily Pipeline
- **Triggers:** push:
- **Cron:** `5 */3 * * *`
- **Jobs:** `data-collection`, `strategy-permutation`, `quality-scoring`, `deploy-to-ftp`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `alpha_engine/data/promotion_gate_report.js`, `dna_backtester.py`, `dna_engine.py`, `genome/active_picks.js`, `genome/data/battleground_mutation_picks.js`, `genome/data/confluence_mutation_picks.js`, `genome/data/dna_winner_picks.js`, `genome/data/macd_mutation_picks.js`, `genome/data/pumpwatch_mutation_picks.js`, `genome/data/pumpwatch_v2_picks.js`, `genome/data/rapid_fire_mutation_picks.js`, `genome/data/signal_engine_mutation_picks.js`, `genome/dna_confluence_mutations.py`, `genome/dna_macd_mutations.py`, `genome/dna_pumpwatch_mutations.py`, `genome/dna_pumpwatch_v2_mutations.py`, `genome/dna_rapid_fire_mutations.py`, `genome/dna_signal_engine_mutations.py`, `genome/dna_winner_mutations.py`, `ml_battleground/battleground_mutations.py`, `picks_generator.py`, `quality_engine.py`, `strategy_registry.py`
- **JSON I/O:** `active_picks.json`, `alpha_engine/data/promotion_gate_report.json`, `genome/active_picks.json`, `genome/data/battleground_mutation_picks.json`, `genome/data/confluence_mutation_picks.json`, `genome/data/dna_winner_picks.json`, `genome/data/macd_mutation_picks.json`, `genome/data/pumpwatch_mutation_picks.json`, `genome/data/pumpwatch_v2_picks.json`, `genome/data/rapid_fire_mutation_picks.json`, `genome/data/signal_engine_mutation_picks.json`, `promotion_gate_report.json`

### `genome-evolution.yml`

- **Name:** Strategy Genome Evolution
- **Triggers:** schedule:
- **Cron:** `45 6 * * 0`
- **Jobs:** `evolve`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/safe_push.sh`, `quant_lab/strategy_genome.py`

### `gha-failure-digest.yml`

- **Name:** GHA Failure Digest
- **Triggers:** schedule:
- **Cron:** `37 */2 * * *`
- **Jobs:** `digest`
- **Scripts:** `.md/.js`, `reports/gha_raw_logs_latest.js`, `tools/gha_raw_logs.py`
- **JSON I/O:** `.md/.json`, `reports/gha_raw_logs_latest.json`

### `gha-health-audit.yml`

- **Name:** gha-health-audit
- **Triggers:** workflow_dispatch:
- **Cron:** `37 */4 * * *`
- **Jobs:** `audit`
- **Scripts:** `GHACTIONS_LIVE/gha_health.js`, `tools/gha_health_audit.py`
- **JSON I/O:** `GHACTIONS_LIVE/gha_health.json`

### `gha-quality-framework.yml`

- **Name:** gha-quality-framework
- **Triggers:** workflow_dispatch:
- **Cron:** `13 */6 * * *`
- **Jobs:** `quality`
- **Scripts:** `.github/scripts/safe_push.sh`, `GHACTIONS_LIVE/gha_quality.js`, `GHACTIONS_LIVE/gha_quality_baseline.js`, `safe_push.sh`, `tools/gha_quality_framework.py`
- **JSON I/O:** `GHACTIONS_LIVE/gha_quality.json`, `GHACTIONS_LIVE/gha_quality_baseline.json`

### `gha-queue-audit.yml`

- **Name:** GHA queue & duration audit
- **Triggers:** schedule:
- **Cron:** `17 */4 * * *`
- **Jobs:** `audit`
- **Scripts:** `.github/scripts/safe_push.sh`, `reports/gha_queue_audit.js`, `tools/gha_queue_audit.py`
- **JSON I/O:** `reports/gha_queue_audit.json`

### `gha-scan-job.yml`

- **Name:** GHA scan job (reusable)
- **Triggers:** workflow_call:
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `inputs.py`

### `gha-skipped-run-gate.yml`

- **Name:** GHA Skipped-Run Gate
- **Triggers:** schedule:
- **Cron:** `21 */2 * * *`
- **Jobs:** `gate`
- **Scripts:** `reports/gha_skipped_latest_gate.js`, `tests/test_gha_skipped_latest_gate.py`, `tools/gha_skipped_latest_gate.py`
- **JSON I/O:** `reports/gha_skipped_latest_gate.json`

### `gha-stale-workflows-audit.yml`

- **Name:** GHA stale workflows audit
- **Triggers:** schedule:
- **Cron:** `9 5 * * *`
- **Jobs:** `scan`
- **Scripts:** `tools/check_workflow_sparse_safe_push.py`, `tools/find_stale_github_workflows.py`

### `gha-summary-report.yml`

- **Name:** gha-summary-report
- **Triggers:** workflow_dispatch:
- **Cron:** `50 */6 * * *`
- **Jobs:** `generate-and-publish`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `github.sh`, `reports/gha_actions_summary.js`, `tools/deploy_gha_summary.py`, `tools/generate_gha_summary_html.py`
- **JSON I/O:** `reports/gha_actions_summary.json`

### `gha-workflow-audit.yml`

- **Name:** gha-workflow-audit
- **Triggers:** workflow_dispatch:
- **Cron:** `17 6 * * *`
- **Jobs:** `audit`
- **Scripts:** `reports/gha_audit.js`, `scripts/gha_workflow_audit.py`
- **JSON I/O:** `reports/gha_audit.json`

### `gha-workflow-census.yml`

- **Name:** GHA Workflow Census
- **Triggers:** schedule:
- **Cron:** `17 */6 * * *`
- **Jobs:** `census`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `reports/gha_workflow_census.js`, `tools/gha_workflow_census.py`
- **JSON I/O:** `reports/gha_workflow_census.json`

### `ghcopilot-paper-monitor.yml`

- **Name:** GHCOPILOT prospective paper monitor
- **Triggers:** schedule:
- **Cron:** `20 * * * *`
- **Jobs:** `monitor`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/ghcopilot_paper.js`, `tests/test_ghcopilot_paper_monitor.py`, `tools/ghcopilot_paper_monitor.py`
- **JSON I/O:** `audit_dashboard/data/ghcopilot_paper.json`

### `goldmine-tracker.yml`

- **Name:** Goldmine Tracker - Archive & Maintain
- **Triggers:** schedule:
- **Cron:** `35 7 * * *`, `35 18 * * *`, `35 0 * * *`
- **Jobs:** `track-and-maintain`

### `growth-stock-screener-daily.yml`

- **Name:** Growth Stock Screener Daily
- **Triggers:** —
- **Cron:** `28 14 * * 1-5`
- **Jobs:** `run-growth-screener`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `alpha_engine/growth_stock_screener.py`, `audit_dashboard/data/growth_stock_picks.js`
- **JSON I/O:** `audit_dashboard/data/growth_stock_picks.json`

### `guard-bare-git-add.yml`

- **Name:** guard-bare-git-add
- **Triggers:** push:
- **Cron:** `17 7 * * *`
- **Jobs:** `guard`
- **Scripts:** `guard_ops_workflows.py`, `tools/build_forward_clock.py`, `tools/forward_tracker.py`, `tools/guard_bare_git_add.py`, `tools/test_guard_bare_git_add.py`

### `guard-ops-workflows.yml`

- **Name:** guard-ops-workflows
- **Triggers:** push:
- **Jobs:** `guard`
- **Scripts:** `tools/guard_ops_workflows.py`, `tools/test_guard_ops_workflows.py`

### `h004-backtest.yml`

- **Name:** H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data)
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `9 6 * * 1`
- **Jobs:** `h004-backtest`
- **Scripts:** `.github/scripts/safe_push.sh`, `/tmp/h004_verdict.js`, `github.sh`, `reports/hypothesis_registry.js`, `tools/h004_inventory_surprise_roll_yield.py`
- **JSON I/O:** `/tmp/h004_verdict.json`, `reports/hypothesis_registry.json`

### `h103-forward-logger.yml`

- **Name:** H-103 Forward Logger
- **Triggers:** schedule:
- **Cron:** `25 14 1 * *`
- **Jobs:** `log-h103-pick`
- **Scripts:** `.github/scripts/safe_push.sh`, `reports/hypothesis_registry.js`, `safe_push.sh`, `verified_strategies/paper_pilot/h103_forward_log.js`, `verified_strategies/paper_pilot/h103_forward_logger.py`
- **JSON I/O:** `reports/hypothesis_registry.json`, `verified_strategies/paper_pilot/h103_forward_log.json`

### `hc-parity.yml`

- **Name:** HC Evaluator Parity Test
- **Triggers:** schedule:
- **Cron:** `55 15 * * 1`
- **Jobs:** `hc-parity`
- **Scripts:** `//findtorontoevents.ca/audit/data/dashboard_data.js`, `audit_dashboard/data/dashboard_data.js`, `audit_dashboard/hc_filter.js`, `audit_trail/feed_membership.py`, `hc_gates_python.py`, `tools/data/hc_parity_baseline.js`, `tools/hc_gates_python.py`, `tools/hc_parity_test.js`, `tools/hc_parity_test.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `audit_dashboard/data/dashboard_data.json`, `dashboard_data.json`, `tools/data/hc_parity_baseline.json`

### `hierarchical-bayes.yml`

- **Name:** Hierarchical Bayesian Edge Update
- **Triggers:** schedule:
- **Cron:** `19 2 * * *`
- **Jobs:** `run-bayes`

### `hindsight-learner.yml`

- **Name:** Hindsight Learner  Hourly Winner Analysis
- **Triggers:** schedule:
- **Cron:** `13 * * * *`
- **Jobs:** `analyze`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/hindsight_log.js`, `alpha_engine/data/winner_analysis.js`, `alpha_engine/data/winner_history.js`, `alpha_engine/data/winner_patterns.js`
- **JSON I/O:** `alpha_engine/data/hindsight_log.json`, `alpha_engine/data/winner_analysis.json`, `alpha_engine/data/winner_history.json`, `alpha_engine/data/winner_patterns.json`

### `hoffman-tracker.yml`

- **Name:** Hoffman IRB Strategy Tracker
- **Triggers:** schedule:
- **Cron:** `14 */6 * * *`
- **Jobs:** `track`

### `honest-kill-switch.yml`

- **Name:** Honest Kill Switch
- **Triggers:** schedule:
- **Cron:** `49 */12 * * *`
- **Jobs:** `evaluate`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/honest_kill_switch.js`, `alpha_engine/honest_kill_switch.py`, `alpha_engine/strategy_kill_list.js`, `reports/blacklist_impact_simulation.js`, `tools/blacklist_impact_simulation.py`
- **JSON I/O:** `alpha_engine/data/honest_kill_switch.json`, `alpha_engine/strategy_kill_list.json`, `reports/blacklist_impact_simulation.json`

### `hourly-master-picks.yml`

- **Name:** Hourly Master Picks to Discord
- **Triggers:** schedule:
- **Cron:** `47 * * * *`
- **Jobs:** `send-master-picks`
- **Scripts:** `.github/scripts/safe_push.sh`, `scripts/send_top_picks_now.py`, `signal_aggregator/data/consensus_output.js`, `signal_aggregator/data/last_sent_cache.js`, `signal_aggregator/data/master_picks_history.js`, `signal_aggregator/data/master_picks_tracker.js`
- **JSON I/O:** `signal_aggregator/data/consensus_output.json`, `signal_aggregator/data/last_sent_cache.json`, `signal_aggregator/data/master_picks_history.json`, `signal_aggregator/data/master_picks_tracker.json`

### `hub-sync.yml`

- **Name:** Hub Data Sync
- **Triggers:** schedule:
- **Cron:** `6 * * * *`
- **Jobs:** `sync`
- **Scripts:** `.github/scripts/safe_push.sh`, `hub/js/consensus_engine.js`, `hub/js/quality_scorer.js`, `signal_recorder/export_hub_combos.py`

### `hypothesis-registry-guard.yml`

- **Name:** hypothesis-registry-guard
- **Triggers:** push:
- **Jobs:** `ids`
- **Scripts:** `/tmp/registry_before.js`, `reports/hypothesis_registry.js`, `tests/test_hypothesis_registry_ids.py`, `tests/test_registry_append_only.py`, `tools/check_registry_append_only.py`, `tools/gha_quality_framework.py`
- **JSON I/O:** `/tmp/registry_before.json`, `reports/hypothesis_registry.json`

### `hyro-bridge-regen.yml`

- **Name:** Hyro Quan Bridge Regen
- **Triggers:** —
- **Cron:** `27 5 * * *`
- **Jobs:** `regen`
- **Scripts:** `audit_dashboard/data/hyro_live_strategies.js`, `audit_dashboard/data/hyro_quan_bridge.js`, `tools/hyro_quan_bridge.py`
- **JSON I/O:** `audit_dashboard/data/hyro_live_strategies.json`, `audit_dashboard/data/hyro_quan_bridge.json`, `hyro_live_strategies.json`, `hyro_quan_bridge.json`

### `hyro-daily.yml`

- **Name:** Hyro daily (filter + backtest)
- **Triggers:** —
- **Cron:** `2 13 * * *`
- **Jobs:** `hyro`
- **Scripts:** `audit_dashboard/data/hyro_backtest_results.js`, `audit_dashboard/data/hyrotrader_picks.js`, `tools/hyro_backtest.py`, `tools/hyro_filter_from_dashboard.py`, `tools/hyrotrader_closed_picks_emitter.py`
- **JSON I/O:** `audit_dashboard/data/hyro_backtest_results.json`, `audit_dashboard/data/hyrotrader_picks.json`, `hyrotrader_closed_picks.json`, `hyrotrader_journal.json`, `hyrotrader_picks.json`

### `incidents-enhancements-nightly.yml`

- **Name:** Incidents + Enhancements — Nightly Page Render
- **Triggers:** schedule:
- **Cron:** `51 4 * * *`
- **Jobs:** `render`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/incidents_enhancements_feed.js`, `github.sh`, `tools/audit_pick_funnel/render_incidents_page.py`, `tools/audit_pick_funnel/seed_incidents_enhancements.py`, `tools/deploy_audit_files.py`
- **JSON I/O:** `audit_dashboard/data/incidents_enhancements_feed.json`, `strategy_tribunal_latest.json`

### `incubator-pipeline.yml`

- **Name:** Incubator Pipeline  Strategy Graduation
- **Triggers:** schedule:
- **Cron:** `51 6 * * *`
- **Jobs:** `incubator`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/incubator_paper_ready.js`, `alpha_engine/data/incubator_report.js`
- **JSON I/O:** `alpha_engine/data/incubator_paper_ready.json`, `alpha_engine/data/incubator_report.json`, `incubator_paper_ready.json`, `incubator_report.json`

### `incubator-strategies.yml`

- **Name:** ALPHA ENGINE - Incubator Strategies
- **Triggers:** schedule:
- **Cron:** `53 */2 * * *`
- **Jobs:** `incubator-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/incubator_picks.js`, `alpha_engine/incubator_strategies.py`
- **JSON I/O:** `alpha_engine/data/incubator_picks.json`

### `index-creator-content.yml`

- **Name:** Index All Creator Content
- **Triggers:** schedule:
- **Cron:** `47 3 * * *`
- **Jobs:** `index-content`
- **Scripts:** `/tmp/curl_index_batch.sh`, `/tmp/index_result_1.js`, `/tmp/index_result_2.js`, `/tmp/index_result_3.js`, `/tmp/index_result_4.js`, `/tmp/index_result_5.js`
- **JSON I/O:** `/tmp/index_result_1.json`, `/tmp/index_result_2.json`, `/tmp/index_result_3.json`, `/tmp/index_result_4.json`, `/tmp/index_result_5.json`

### `insider-trades-refresh.yml`

- **Name:** Insider Trades Refresh
- **Triggers:** schedule:
- **Cron:** `59 11 * * 1`
- **Jobs:** `refresh-insider`
- **Scripts:** `tools/refresh_insider_trades.py`

### `kalshi-snapshot.yml`

- **Name:** Kalshi snapshot (sports markets cache)
- **Triggers:** schedule:
- **Cron:** `20 */6 * * *`
- **Jobs:** `snapshot`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `safe_commit_push.sh`, `tools/kalshi_sports_fetch.py`, `tools/verify_kalshi_picks.py`

### `kimi-feb172026-live.yml`

- **Name:** KIMI_FEB172026 - Live Trading System
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `32 */2 * * *`, `32 */4 * * *`, `32 0 * * *`
- **Jobs:** `kimi-trading`
- **Scripts:** `.github/scripts/safe_push.sh`, `KIMI_FEB172026/data/active_picks.js`, `KIMI_FEB172026/data/forward_test_status.js`, `KIMI_FEB172026/data/freshpicks_sent.js`, `KIMI_FEB172026/data/signal_tracking.js`, `check_unified_status.py`, `data/freshpicks_gate_state.js`, `data/latest_signals.js`, `data/signal_tracking.js`, `data/system_status.js`, `data/unified_status.js`, `data/validation_results.js`, `deploy_underdog_strategies.py`, `unified_forward_test.py`
- **JSON I/O:** `KIMI_FEB172026/data/active_picks.json`, `KIMI_FEB172026/data/forward_test_status.json`, `KIMI_FEB172026/data/freshpicks_sent.json`, `KIMI_FEB172026/data/signal_tracking.json`, `active_picks.json`, `data/freshpicks_gate_state.json`, `data/latest_signals.json`, `data/signal_tracking.json`, `data/system_status.json`, `data/unified_status.json`, `data/validation_results.json`

### `kimi-fetch-movies.yml`

- **Name:** Kimi Fetch Movies/TV (Manual)
- **Triggers:** workflow_dispatch:
- **Jobs:** `refresh`
- **Scripts:** `tools/run_movies_refresh.py`

### `kimi-goldmine-collector.yml`

- **Name:** KIMI Goldmine Data Collection
- **Triggers:** schedule:
- **Cron:** `8 13,15,17,19 * * 1-5`, `8 */2 * * *`
- **Jobs:** `collect-and-update`
- **Scripts:** `.github/scripts/safe_push.sh`, `data/goldmine/meme_winners.js`, `data/goldmine/sports_picks.js`, `data/goldmine/stats.js`, `data/goldmine/stock_picks.js`, `data/goldmine/track_closed_trades.py`, `data/goldmine/unified_picks.js`
- **JSON I/O:** `data/goldmine/meme_winners.json`, `data/goldmine/sports_picks.json`, `data/goldmine/stats.json`, `data/goldmine/stock_picks.json`, `data/goldmine/unified_picks.json`

### `live-monitor-refresh.yml`

- **Name:** Live Trading Monitor  Auto Refresh
- **Triggers:** schedule:
- **Cron:** `42 * * * *`, `35 2 * * 0`
- **Jobs:** `live-refresh`, `hour-learning`

### `live_spike_trading.yml`

- **Name:** LIVE SPIKE TRADING - Autonomous Crypto Monitor
- **Triggers:** schedule:
- **Cron:** `40 */2 * * *`
- **Jobs:** `spike-trading`
- **Scripts:** `.github/scripts/safe_push.sh`, `data/spike_trader_active.js`, `live_spike_trader.py`
- **JSON I/O:** `data/spike_trader_active.json`, `spike_trading_results.json`

### `live_tracker.yml`

- **Name:** Live Picks Tracker
- **Triggers:** workflow_dispatch:
- **Cron:** `24 * * * *`
- **Jobs:** `update-dashboard`
- **Scripts:** `.github/scripts/safe_push.sh`, `dashboard/generate_dashboard.py`, `live_picks_tracker.py`

### `live_trading.yml`

- **Name:** Live Trading Bot
- **Triggers:** schedule:
- **Cron:** `1 */4 * * *`
- **Jobs:** `trade`
- **Scripts:** `.github/scripts/safe_push.sh`, `live_trading_bot.py`
- **JSON I/O:** `trading_results.json`

### `live_trading_canada.yml`

- **Name:** Live Trading Bot - Canada Edition
- **Triggers:** schedule:
- **Cron:** `12 */4 * * *`
- **Jobs:** `trade`
- **Scripts:** `.github/scripts/safe_push.sh`, `live_trading_bot_canada.py`
- **JSON I/O:** `performance_history.json`, `trading_results.json`

### `low-score-tracker.yml`

- **Name:** Low-Score Winner Tracker
- **Triggers:** schedule:
- **Cron:** `15 * * * *`
- **Jobs:** `track`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `//findtorontoevents.ca/audit/data/dashboard_payload.js`, `alpha_engine/data/low_score_tracking.js`, `audit_trail/data/dashboard_payload.js`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_payload.json`, `alpha_engine/data/low_score_tracking.json`, `audit_trail/data/dashboard_payload.json`, `dashboard_payload.json`

### `luxalgo-signals.yml`

- **Name:** LuxAlgo Signal Generator
- **Triggers:** schedule:
- **Cron:** `39 * * * *`
- **Jobs:** `generate-signals`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `battleground/data/luxalgo_active_picks.js`, `battleground/data/luxalgo_closed_picks.js`, `luxalgo_signal_generator.py`
- **JSON I/O:** `battleground/data/luxalgo_active_picks.json`, `battleground/data/luxalgo_closed_picks.json`

### `macd-rsi-m048-shadow-daily.yml`

- **Name:** macd_rsi_m048 Shadow Generator
- **Triggers:** schedule:
- **Cron:** `19 23 * * *`
- **Jobs:** `shadow-emit`
- **Scripts:** `verified_strategies/paper_pilot/macd_rsi_m048_pilot.py`, `verified_strategies/paper_pilot/macd_rsi_m048_shadow_generator.py`, `verified_strategies/paper_pilot/macd_rsi_m048_shadow_picks.js`, `verified_strategies/paper_pilot/macd_rsi_m048_state.js`
- **JSON I/O:** `verified_strategies/paper_pilot/macd_rsi_m048_shadow_picks.json`, `verified_strategies/paper_pilot/macd_rsi_m048_state.json`

### `market_beating.yml`

- **Name:** Market Beating System - Crypto & Forex Priority
- **Triggers:** schedule, push, workflow_dispatch
- **Cron:** `45 */2 * * *`
- **Jobs:** `market-beating`
- **Scripts:** `.github/scripts/safe_push.sh`, `market_beating_bot.py`, `signal_tracker.py`
- **JSON I/O:** `signals_database.json`, `tweak_history.json`, `validation_results.json`

### `masking-policy-lint.yml`

- **Name:** masking-policy-lint
- **Triggers:** pull_request:
- **Jobs:** `lint-masking`
- **Scripts:** `scripts/lint_workflow_masking.py`

### `master-automation-scheduler.yml`

- **Name:** Master Automation Scheduler
- **Triggers:** schedule:
- **Cron:** `11 * * * *`, `11 */4 * * *`, `43 3 * * *`, `47 0 * * 0`
- **Jobs:** `hourly-tasks`, `four-hourly-tasks`, `daily-tasks`, `weekly-tasks`
- **Scripts:** `.github/scripts/safe_push.sh`, `dna_engine_enhanced.py`, `forward_testing/models/training_report.js`, `picks_router.py`, `reports/ml/metrics.js`, `safe_push.sh`, `signal_aggregator/consensus_filtered.js`, `signal_aggregator/consensus_output.js`, `signal_aggregator/data/master_picks_history.js`, `signal_aggregator/data/master_picks_tracker.js`, `signal_aggregator/models/training_report.js`, `signal_aggregator/picks_router.py`, `tools/guard_bare_git_add.py`
- **JSON I/O:** `consensus_output.json`, `forward_testing/models/training_report.json`, `reports/ml/metrics.json`, `signal_aggregator/consensus_filtered.json`, `signal_aggregator/consensus_output.json`, `signal_aggregator/data/master_picks_history.json`, `signal_aggregator/data/master_picks_tracker.json`, `signal_aggregator/models/training_report.json`

### `master-picks-health.yml`

- **Name:** Master-Picks Health Score
- **Triggers:** schedule:
- **Cron:** `54 */4 * * *`
- **Jobs:** `send-health-score`
- **Scripts:** `signal_aggregator/send_health_score.py`

### `mega-mutation-tracker.yml`

- **Name:** Mega Mutation Live Tracker
- **Triggers:** schedule:
- **Cron:** `33 * * * *`
- **Jobs:** `track`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `audit_trail/data/dashboard_payload.js`, `battleground/data/incubator_ledger.js`, `genome/data/active_picks.js`, `genome/data/closed_picks.js`, `genome/data/mega_mutation_picks.js`, `genome/mega_mutation_live_tracker.py`, `tools/genome_to_raw_picks_sync.py`
- **JSON I/O:** `audit_trail/data/dashboard_payload.json`, `battleground/data/incubator_ledger.json`, `dashboard_payload.json`, `genome/data/active_picks.json`, `genome/data/closed_picks.json`, `genome/data/mega_mutation_picks.json`

### `meme-scanner-v2.yml`

- **Name:** Meme Coin Scanner v2  Fixed & Monitored
- **Triggers:** schedule:
- **Cron:** `6-59/10 * * * *`, `26 */3 * * *`, `26 * * * *`
- **Jobs:** `meme-scan`
- **Scripts:** `scripts/meme_scanner_monitor.py`

### `meme-scanner.yml`

- **Name:** Meme Coin Scanner Auto Scan & Resolve
- **Triggers:** schedule:
- **Cron:** `4 */2 * * *`, `4 */3 * * *`
- **Jobs:** `meme-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `data/meme_scanner_active.js`
- **JSON I/O:** `data/meme_scanner_active.json`

### `mercury2-retrain.yml`

- **Name:** Mercury 2  Weekly Retrain
- **Triggers:** schedule:
- **Cron:** `33 2 * * 0`
- **Jobs:** `retrain`
- **Scripts:** `.github/scripts/safe_push.sh`, `mercury2/data/training_summary.js`, `ml_battleground/baseline_metrics.js`, `ml_battleground/retrain_trigger.js`
- **JSON I/O:** `mercury2/data/training_summary.json`, `ml_battleground/baseline_metrics.json`, `ml_battleground/retrain_trigger.json`

### `mercury2-scan.yml`

- **Name:** Mercury 2  Signal Scanner
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `43 * * * *`
- **Jobs:** `scan`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/safe_push.sh`, `mercury2/audit_push.py`, `ml_battleground/baseline_metrics.js`, `ml_battleground/retrain_trigger.js`
- **JSON I/O:** `ml_battleground/baseline_metrics.json`, `ml_battleground/retrain_trigger.json`

### `meta-strategy.yml`

- **Name:** Meta-Strategy Permutation Engine
- **Triggers:** schedule:
- **Cron:** `20 * * * *`, `56 5,11,17,23 * * *`
- **Jobs:** `meta-strategy`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `alpha_engine/data/strategy_performance.js`, `battleground/data/combo_metrics.js`, `genome/data/unified_strategy_catalog.js`, `meta_strategy/data/unified_strategy_catalog.js`, `safe_push.sh`
- **JSON I/O:** `alpha_engine/data/strategy_performance.json`, `battleground/data/combo_metrics.json`, `combo_metrics.json`, `genome/data/unified_strategy_catalog.json`, `meta_strategy/data/unified_strategy_catalog.json`, `swarm_weights.json`

### `mirror-site.yml`

- **Name:** Mirror: findtorontoevents.ca  torontoevent.net
- **Triggers:** schedule:
- **Cron:** `22 */6 * * *`
- **Jobs:** `mirror`
- **Scripts:** `.github/scripts/assert_ftp_host.sh`

### `missed-opportunity-scan.yml`

- **Name:** Missed Opportunity Analyzer Hourly Self-Improvement
- **Triggers:** schedule:
- **Cron:** `22 * * * *`
- **Jobs:** `missed-opportunity-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/hourly_improvement_report.js`, `alpha_engine/data/missed_gainers_log.js`, `alpha_engine/data/wrong_guesses_log.js`, `alpha_engine/missed_opportunity_analyzer.py`
- **JSON I/O:** `alpha_engine/data/hourly_improvement_report.json`, `alpha_engine/data/missed_gainers_log.json`, `alpha_engine/data/wrong_guesses_log.json`

### `ml-battleground-f.yml`

- **Name:** ML Battleground System F (Claws of Doom)
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `29 * * * *`
- **Jobs:** `sync`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/safe_push.sh`, `//raw.githubusercontent.com/eltonaguiar/CLAWSOFDOOM/main/docs/active_picks.js`, `//raw.githubusercontent.com/eltonaguiar/CLAWSOFDOOM/main/docs/closed_picks.js`, `//raw.githubusercontent.com/eltonaguiar/CLAWSOFDOOM/main/docs/picks.js`, `//raw.githubusercontent.com/eltonaguiar/CLAWSOFDOOM/main/docs/picks_history.js`, `audit_push.py`, `ml_battleground/audit_push.py`, `ml_battleground/system_f_clawsofdoom/data/active_picks.js`, `ml_battleground/system_f_clawsofdoom/data/closed_picks.js`, `ml_battleground/system_f_clawsofdoom/data/picks.js`, `ml_battleground/system_f_clawsofdoom/data/picks_history.js`, `ml_battleground/system_f_clawsofdoom/data/scan_summary.js`
- **JSON I/O:** `//raw.githubusercontent.com/eltonaguiar/CLAWSOFDOOM/main/docs/active_picks.json`, `//raw.githubusercontent.com/eltonaguiar/CLAWSOFDOOM/main/docs/closed_picks.json`, `//raw.githubusercontent.com/eltonaguiar/CLAWSOFDOOM/main/docs/picks.json`, `//raw.githubusercontent.com/eltonaguiar/CLAWSOFDOOM/main/docs/picks_history.json`, `active_picks.json`, `closed_picks.json`, `ml_battleground/system_f_clawsofdoom/data/active_picks.json`, `ml_battleground/system_f_clawsofdoom/data/closed_picks.json`, `ml_battleground/system_f_clawsofdoom/data/picks.json`, `ml_battleground/system_f_clawsofdoom/data/picks_history.json`, `ml_battleground/system_f_clawsofdoom/data/scan_summary.json`, `picks.json`, `scan_summary.json`

### `ml-battleground-retrain.yml`

- **Name:** ML Battleground Daily Retrain
- **Triggers:** schedule:
- **Cron:** `28 4 * * *`
- **Jobs:** `retrain`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/safe_push.sh`, `//download.py`, `ml_battleground/retrain_summary.js`
- **JSON I/O:** `ml_battleground/retrain_summary.json`

### `ml-feedback-loop.yml`

- **Name:** ML Feedback Loop
- **Triggers:** schedule:
- **Cron:** `15 */6 * * *`
- **Jobs:** `feedback-check`
- **Scripts:** `.github/scripts/safe_push.sh`, `ml_battleground.sh`, `ml_battleground/baseline_metrics.js`, `ml_battleground/retrain_trigger.js`
- **JSON I/O:** `ml_battleground/baseline_metrics.json`, `ml_battleground/retrain_trigger.json`

### `ml-feedback-retrain.yml`

- **Name:** ML Feedback Retrain  Learn from Closed Trades
- **Triggers:** schedule:
- **Cron:** `14 */12 * * *`
- **Jobs:** `feedback-retrain`
- **Scripts:** `.github/scripts/safe_push.sh`, `/closed_picks.js`, `ml_crypto_predictor/enhanced_models/feedback_data/feedback_training_report.js`
- **JSON I/O:** `/closed_picks.json`, `ml_crypto_predictor/enhanced_models/feedback_data/feedback_training_report.json`

### `ml-forward-test.yml`

- **Name:** ML Forward Test 1745 Models
- **Triggers:** schedule:
- **Cron:** `55 */4 * * *`
- **Jobs:** `forward-test`
- **Scripts:** `.github/scripts/safe_push.sh`, `ml_crypto_predictor/enhanced_models/live_picks/active_picks.js`, `ml_crypto_predictor/enhanced_models/live_picks/closed_picks.js`
- **JSON I/O:** `closed_picks.json`, `ml_crypto_predictor/enhanced_models/live_picks/active_picks.json`, `ml_crypto_predictor/enhanced_models/live_picks/closed_picks.json`

### `ml-gatekeeper-train-ab.yml`

- **Name:** ML Gatekeeper Train A/B (Phase D)
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `41 19 * * *`
- **Jobs:** `train`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `//findtorontoevents.ca/audit/data/dashboard_data.js`, `audit_dashboard/data/dashboard_data.js`, `github.sh`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `audit_dashboard/data/dashboard_data.json`, `dashboard_data.json`

### `ml-health-monitor.yml`

- **Name:** ML System Health Monitor
- **Triggers:** schedule:
- **Cron:** `23 */6 * * *`
- **Jobs:** `health-check`
- **Scripts:** `scripts/ml_system_health.py`

### `ml-model-autotraining.yml`

- **Name:** ML Model Auto-Training
- **Triggers:** schedule:
- **Cron:** `35 */6 * * *`
- **Jobs:** `check-and-train`
- **Scripts:** `.github/scripts/safe_push.sh`, `forward_testing/models/training_report.js`, `reports/ml_training_report.js`, `signal_aggregator/models/training_report.js`, `tools/generate_shap_report.py`, `tools/model_regression_check.py`
- **JSON I/O:** `forward_testing/models/training_report.json`, `reports/ml_training_report.json`, `signal_aggregator/models/training_report.json`

### `ml-monthly-retrain.yml`

- **Name:** ML Monthly Full Retrain
- **Triggers:** schedule:
- **Cron:** `51 4 1 * *`
- **Jobs:** `full-retrain`
- **Scripts:** `.github/scripts/safe_push.sh`, `//download.py`, `ml_battleground.sh`

### `ml-staleness-watchdog.yml`

- **Name:** ML Model Staleness Watchdog
- **Triggers:** schedule:
- **Cron:** `35 13 * * *`
- **Jobs:** `check-freshness`
- **Scripts:** `/tmp/freshness.js`, `alpha_engine/auto_tuner.py`, `alpha_engine/crypto_ml_tuner.py`, `alpha_engine/ml_ranker.py`, `claude_gainer_ml/trigger_retraining.py`, `mercury2/trainer.py`, `ml_battleground/retrain_on_live.py`, `ml_crypto_predictor/enhanced_models/feedback_trainer.py`, `ml_gatekeeper/gatekeeper.py`, `tools/assert_model_freshness.py`
- **JSON I/O:** `/tmp/freshness.json`

### `ml-strategy-reviver.yml`

- **Name:** ML Strategy Reviver Bridge & Standalone
- **Triggers:** schedule:
- **Cron:** `2 */2 * * *`
- **Jobs:** `revive`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/ml_reviver_picks.js`, `alpha_engine/ml_reviver_merger.py`, `alpha_engine/ml_strategy_reviver.py`
- **JSON I/O:** `active_picks.json`, `alpha_engine/data/active_picks.json`, `alpha_engine/data/ml_reviver_picks.json`

### `model-picks-emission.yml`

- **Name:** Model Picks Emission (finpredict-v4 tactical allocation)
- **Triggers:** schedule:
- **Cron:** `26 1 * * *`
- **Jobs:** `emit`
- **Scripts:** `.github/scripts/safe_push.sh`, `2026-11-15_AM_plan/finpredict-v4/05_simulation/emit_tactical_picks.py`, `audit_dashboard/data/picks_now.js`, `audit_dashboard/data/picks_now_live_pnl.js`, `audit_dashboard/data/picks_now_model_finpredict_v4.js`, `save_picks_to_db.py`, `tools/live_pnl_tracker.py`, `tools/merge_model_picks.py`, `tools/save_picks_to_db.py`
- **JSON I/O:** `audit_dashboard/data/picks_now.json`, `audit_dashboard/data/picks_now_live_pnl.json`, `audit_dashboard/data/picks_now_model_finpredict_v4.json`, `picks_now.json`

### `momentum-catcher.yml`

- **Name:** MOMENTUM CATCHER - Real-time Pump Detector
- **Triggers:** schedule:
- **Cron:** `42,12 * * * *`
- **Jobs:** `momentum-scan`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/momentum_picks.js`, `data/active_picks.js`, `data/momentum_picks.js`
- **JSON I/O:** `active_picks.json`, `alpha_engine/data/active_picks.json`, `alpha_engine/data/momentum_picks.json`, `data/active_picks.json`, `data/momentum_picks.json`

### `momentum-scanner.yml`

- **Name:** MOMENTUM SCALP SCANNER - Dynamic Universe Expansion
- **Triggers:** schedule:
- **Cron:** `41 */4 * * *`
- **Jobs:** `momentum-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/check_top_picks_outcome.py`, `audit_dashboard/data/claude_top_picks.js`, `genome/data/momentum_scalp_picks.js`, `genome/data/top_gainers_scan.js`, `genome/data/tracked_live_picks.js`, `genome/mutation_lab/generate_tracked_picks.py`, `genome/mutation_lab/momentum_scalp_scanner.py`
- **JSON I/O:** `audit_dashboard/data/claude_top_picks.json`, `genome/data/momentum_scalp_picks.json`, `genome/data/top_gainers_scan.json`, `genome/data/tracked_live_picks.json`

### `momentum-tracker.yml`

- **Name:** MOMENTUM TRACKER - Real-Time Gainer Scanner
- **Triggers:** schedule:
- **Cron:** `50 * * * *`
- **Jobs:** `momentum-scan`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/safe_push.sh`, `alpha_engine/data/momentum_tracker_picks.js`, `alpha_engine/data/momentum_tracker_state.js`, `alpha_engine/momentum_tracker.py`
- **JSON I/O:** `alpha_engine/data/momentum_tracker_picks.json`, `alpha_engine/data/momentum_tracker_state.json`

### `money-ready-registry-gate.yml`

- **Name:** Money-Ready Registry Gate
- **Triggers:** —
- **Jobs:** `gate`
- **Scripts:** `alpha_engine/data/closed_picks.js`, `alpha_engine/money_ready_verdict.py`, `audit_dashboard/data/pf_registry.js`, `money_ready_verdict.py`, `tools/ci_gate_money_ready_vs_registry.py`
- **JSON I/O:** `alpha_engine/data/closed_picks.json`, `audit_dashboard/data/pf_registry.json`

### `money-ready-snapshot.yml`

- **Name:** Money-Ready Verdict Snapshot
- **Triggers:** schedule:
- **Cron:** `52 6 * * *`
- **Jobs:** `snapshot`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `audit_dashboard/data/money_ready_verdict.js`, `tools/money_ready_snapshot.py`
- **JSON I/O:** `audit_dashboard/data/money_ready_verdict.json`

### `monthly-calibrator-refit.yml`

- **Name:** Monthly Confidence Calibrator Refit (M-060)
- **Triggers:** schedule:
- **Cron:** `34 7 1 * *`
- **Jobs:** `refit-calibrators`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `alpha_engine/confidence_calibrator.py`, `alpha_engine/data/confidence_calibrators.js`, `github.sh`
- **JSON I/O:** `alpha_engine/data/confidence_calibrators.json`

### `monthly-tournament.yml`

- **Name:** Monthly DNA Tournament
- **Triggers:** schedule:
- **Cron:** `54 6 1 * *`
- **Jobs:** `tournament`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `genome/data/symbol_predictability.js`, `genome/data/tournament_results.js`, `genome/mega_mutation_tournament.py`
- **JSON I/O:** `genome/data/symbol_predictability.json`, `genome/data/tournament_results.json`

### `multi-asset-scanner.yml`

- **Name:** Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities
- **Triggers:** schedule:
- **Cron:** `14/30 * * * *`
- **Jobs:** `multi-asset-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `copy_trader_intel/cta_strategy_replicator.py`, `copy_trader_intel/multi_asset_bridge.py`, `copy_trader_intel/multi_asset_copytrader_scraper.py`, `copy_trader_intel/multi_asset_scorer.py`, `copy_trader_intel/pick_quality_monitor.py`, `copy_trader_intel/variation_portfolio_builder.py`

### `mutation-analysis-report.yml`

- **Name:** Mutation analysis report
- **Triggers:** —
- **Cron:** `13 6 * * 1`
- **Jobs:** `report`
- **Scripts:** `alpha_engine/data/closed_picks.js`, `github.sh`, `tools/matrix_diff.py`, `tools/mutation_analysis.py`
- **JSON I/O:** `alpha_engine/data/closed_picks.json`

### `mutation-lab.yml`

- **Name:** Mutation Lab  Strategy Evolution Pipeline
- **Triggers:** schedule:
- **Cron:** `31 */3 * * *`
- **Jobs:** `scout`, `mutate-amplify`, `mutate-invert`, `mutate-hybrid`, `promote`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `genome/data/mutation_lab_picks.js`, `genome/data/mutation_lab_summary.js`
- **JSON I/O:** `genome/data/mutation_lab_picks.json`, `genome/data/mutation_lab_summary.json`, `mutation_targets.json`

### `mutation-lifecycle-runner.yml`

- **Name:** Mutation Lifecycle Runner
- **Triggers:** schedule:
- **Cron:** `13 5 * * *`
- **Jobs:** `lifecycle`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/dna_mutations.js`, `tools/mutation_lifecycle_runner.py`
- **JSON I/O:** `alpha_engine/data/dna_mutations.json`, `dna_mutations.json`

### `mysql-stale-picks-resolver.yml`

- **Name:** MySQL Stale OPEN Picks Resolver
- **Triggers:** schedule:
- **Cron:** `25 4 * * *`
- **Jobs:** `resolve-stale-picks`
- **Scripts:** `tools/mysql_stale_picks_resolver.py`

### `mysql-trading-sync.yml`

- **Name:** MySQL Trading Picks Sync
- **Triggers:** schedule:
- **Cron:** `54 * * * *`
- **Jobs:** `sync`
- **Scripts:** `tools/standardize_statuses.py`

### `mysql_dedup_fix.yml`

- **Name:** MySQL Dedup Fix
- **Triggers:** workflow_dispatch:
- **Jobs:** `dedup`
- **Scripts:** `tools/mysql_dedup_fix.py`

### `news-video-healthcheck.yml`

- **Name:** \U0001F4FA News Video Health Check
- **Triggers:** schedule:
- **Cron:** `3 15 * * 1,4`
- **Jobs:** `check-streams`
- **Scripts:** `scripts/validate_news_videos.py`

### `no-stale-db-passwords.yml`

- **Name:** No stale DB passwords
- **Triggers:** pull_request:
- **Jobs:** `check-hardcoded-passwords`

### `non-crypto-ab-test.yml`

- **Name:** Non-Crypto A/B Portfolio Tracker
- **Triggers:** schedule:
- **Cron:** `14 13 * * 1-5`, `14 19 * * 1-5`, `14 1 * * 1-5`, `14 7 * * 1-5`
- **Jobs:** `ab-test`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/non_crypto_ab_history.js`, `alpha_engine/data/non_crypto_ab_report.js`
- **JSON I/O:** `alpha_engine/data/non_crypto_ab_history.json`, `alpha_engine/data/non_crypto_ab_report.json`

### `now-scanner.yml`

- **Name:** Rapid Fire - NOW Scanner
- **Triggers:** schedule:
- **Cron:** `34,4 * * * *`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `NOW.py`, `rapid_fire_data/active_picks.js`, `rapid_fire_data/pick_tracker.py`
- **JSON I/O:** `rapid_fire_data/active_picks.json`

### `obi-snapshot.yml`

- **Name:** OBI Hourly Snapshot
- **Triggers:** schedule:
- **Cron:** `39 * * * *`
- **Jobs:** `snapshot`
- **Scripts:** `.github/scripts/safe_commit_push.sh`

### `operator-review-today.yml`

- **Name:** Operator Review — Manual Candidates daily snapshot
- **Triggers:** —
- **Cron:** `19 7 * * *`
- **Jobs:** `snapshot`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/operator_review_today.js`, `safe_push.sh`, `tools/build_operator_review_today.py`, `tools/operator_review_seed.js`
- **JSON I/O:** `audit_dashboard/data/operator_review_today.json`, `dashboard_data.json`, `operator_review_today.json`, `tools/operator_review_seed.json`

### `ops-ftp-docroot-probe.yml`

- **Name:** Ops - FTP docroot probe (read-only)
- **Triggers:** workflow_dispatch:
- **Jobs:** `probe`

### `ops-ftp-docroot-test.yml`

- **Name:** Ops - FTP docroot test (write probe, delete probe)
- **Triggers:** workflow_dispatch:
- **Jobs:** `docroot`

### `ops-ftp-locate.yml`

- **Name:** Ops - FTP docroot locate (read-only)
- **Triggers:** workflow_dispatch:
- **Jobs:** `locate`

### `ops-ftp-matrix.yml`

- **Name:** Ops - FTP credential matrix probe (read-only)
- **Triggers:** workflow_dispatch:
- **Jobs:** `probe`

### `ops-ftp-names.yml`

- **Name:** Ops - filename block test (write probes, delete probes)
- **Triggers:** workflow_dispatch:
- **Jobs:** `names`

### `ops-ftp-php-test.yml`

- **Name:** Ops - FTP php-serve test (write probe, delete probe)
- **Triggers:** workflow_dispatch:
- **Jobs:** `php`

### `ops-htaccess-audit.yml`

- **Name:** Ops - htaccess audit (read-only)
- **Triggers:** workflow_dispatch:
- **Jobs:** `audit`

### `ops-log-audit.yml`

- **Name:** Ops - sharded audit of all workflows (self-hosted)
- **Triggers:** push:
- **Cron:** `5-59/30 * * * *`
- **Jobs:** `arm`
- **Scripts:** `matrix.sh`

### `optimize-score-thresholds.yml`

- **Name:** Optimize Score Thresholds
- **Triggers:** schedule:
- **Cron:** `3 3 * * *`
- **Jobs:** `optimize`
- **Scripts:** `.github/scripts/safe_push.sh`, `//findtorontoevents.ca/audit/data/dashboard_data.js`, `analysis/score_calibration.py`, `analysis/walkforward_optimizer.py`, `audit_dashboard/data/dashboard_data.js`, `data/context_rankings.js`, `data/score_thresholds.js`, `data/walkforward_results.js`, `engine/context_ranking.py`, `engine/dynamic_threshold.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `audit_dashboard/data/dashboard_data.json`, `dashboard_data.json`, `data/context_rankings.json`, `data/score_thresholds.json`, `data/walkforward_results.json`

### `outcome-resolver.yml`

- **Name:** Outcome Resolver  Validate Unresolved Picks
- **Triggers:** schedule:
- **Cron:** `47 */1 * * *`
- **Jobs:** `resolve-outcomes`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/active_picks_sync.py`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/closed_picks.js`, `alpha_engine/data/expired_picks_archive.js`, `alpha_engine/data/outcome_resolver_log.js`, `alpha_engine/outcome_resolver.py`, `alpha_engine/prune_active_picks.py`, `audit_trail/backfill_local_sources.py`, `backfill_local_sources.py`, `claude_gainer_ml/tracker/claude_live_picks.js`, `quan_engine/data/active_signals.js`, `rapid_fire_data/closed_picks.js`, `rapid_fire_data/now_picks.js`, `tools/at_signal_outcomes_volume_check.py`, `tools/audit_won_picks_auto.py`, `tools/resolve_stale_open_picks.py`
- **JSON I/O:** `active_picks.json`, `alpha_engine/data/active_picks.json`, `alpha_engine/data/closed_picks.json`, `alpha_engine/data/expired_picks_archive.json`, `alpha_engine/data/outcome_resolver_log.json`, `claude_gainer_ml/tracker/claude_live_picks.json`, `closed_picks.json`, `outcome_resolver_log.json`, `quan_engine/data/active_signals.json`, `rapid_fire_data/closed_picks.json`, `rapid_fire_data/now_picks.json`

### `overnight-mutations.yml`

- **Name:** Overnight Mutations
- **Triggers:** workflow_dispatch:
- **Cron:** `55 2 * * 6`
- **Jobs:** `mutate`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/massive_mutation_results.js`, `alpha_engine/run_massive_mutations.py`
- **JSON I/O:** `alpha_engine/data/massive_mutation_results.json`

### `panel-filename-guard.yml`

- **Name:** panel-filename-guard
- **Triggers:** push:
- **Jobs:** `guard`
- **Scripts:** `tests/test_panel_filename_guard.py`, `tools/check_panel_filename_resolution.py`

### `paper-pilot-daily.yml`

- **Name:** paper-pilot-daily
- **Triggers:** schedule:
- **Cron:** `31 13 * * *`
- **Jobs:** `run-paper-pilot`
- **Scripts:** `.github/scripts/safe_push.sh`, `/tmp/strategy_builds_2026-05-31/master_paper_pilot_harness.py`, `safe_push.sh`

### `parquet-ingest.yml`

- **Name:** Parquet Data Ingestion
- **Triggers:** schedule:
- **Cron:** `35 */4 * * *`
- **Jobs:** `ingest`
- **Scripts:** `.github/scripts/safe_push.sh`

### `pead-shadow-collector.yml`

- **Name:** H-002 PEAD Shadow Collector
- **Triggers:** schedule:
- **Cron:** `11 22 * * 1-5`
- **Jobs:** `collect-pead-shadow`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/pead_shadow_log.js`, `tools/earnings_calendar_fetcher.py`, `tools/pead_shadow_runner.py`
- **JSON I/O:** `active_picks.json`, `alpha_engine/data/pead_shadow_log.json`

### `peer-claim-verification.yml`

- **Name:** Peer claim verification (weekly)
- **Triggers:** schedule:
- **Cron:** `18 6 * * 1`
- **Jobs:** `verify`
- **Scripts:** `claims/verification_claims.js`, `reports/peer_claim_verification_latest.js`, `tools/verify_peer_claims.py`
- **JSON I/O:** `claims/verification_claims.json`, `reports/peer_claim_verification_latest.json`

### `penny-skyrocket-runner.yml`

- **Name:** Penny Skyrocket Detector
- **Triggers:** schedule:
- **Cron:** `34 14 * * 1-5`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/skyrocket_picks.js`, `alpha_engine/strategies/skyrocket_detector.py`, `skyrocket_detector/detector.py`
- **JSON I/O:** `alpha_engine/data/skyrocket_picks.json`, `skyrocket_picks.json`

### `penny-stock-picks.yml`

- **Name:** Penny Stock Daily Picks
- **Triggers:** schedule:
- **Cron:** `9 12 * * 1-5`
- **Jobs:** `penny-picks`, `track-picks`
- **Scripts:** `.github/scripts/safe_push.sh`, `findstocks/portfolio2/data/penny_picks_latest.js`, `penny_stock_picks.py`
- **JSON I/O:** `findstocks/portfolio2/data/penny_picks_latest.json`, `resp.json`

### `php52-compat-lint.yml`

- **Name:** PHP 5.2 Compatibility Lint
- **Triggers:** pull_request:
- **Jobs:** `lint`
- **Scripts:** `tests/test_php52_compat_lint.py`, `tools/php52_compat_lint.py`

### `php52-gate.yml`

- **Name:** PHP 5.2 gate (served surfaces)
- **Triggers:** pull_request:
- **Jobs:** `php52`
- **Scripts:** `tests/test_php52_goldmines.py`, `tools/validate_php52.py`

### `pick-data-quality-gate.yml`

- **Name:** Pick Data Quality Gate
- **Triggers:** schedule:
- **Cron:** `22 13 * * *`
- **Jobs:** `data-quality`
- **Scripts:** `alpha_engine/data/closed_picks.js`, `tools/backfill_provenance.py`, `tools/pick_data_quality_gate.py`, `tools/resolver_hygiene_check.py`
- **JSON I/O:** `alpha_engine/data/closed_picks.json`

### `pick-flow-snapshot-fast.yml`

- **Name:** Pick Flow Snapshot (Fast)
- **Triggers:** workflow_dispatch:
- **Jobs:** `snapshot`
- **Scripts:** `reports/pick_flow_snapshot.js`, `tools/pick_flow_snapshot.py`
- **JSON I/O:** `reports/pick_flow_snapshot.json`

### `pick-funnel-nightly.yml`

- **Name:** Pick Funnel — nightly
- **Triggers:** schedule:
- **Cron:** `36 4 * * *`
- **Jobs:** `funnel`
- **Scripts:** `.github/scripts/safe_push.sh`, `//findtorontoevents.ca/audit/data/dashboard_data.js`, `audit_dashboard/data/dashboard_data.js`, `audit_dashboard/data/nav_surface_edge_matrix.js`, `audit_dashboard/data/pick_funnel_90d.js`, `audit_dashboard/data/pick_funnel_rejected_universe.js`, `audit_dashboard/data/pick_funnel_today.js`, `audit_dashboard/data/pick_summary_stats_2w.js`, `audit_dashboard/data/pick_summary_stats_48h.js`, `audit_dashboard/data/strategy_ic_analysis.js`, `audit_dashboard/data/top_edges_per_class.js`, `build_ic_analysis.py`, `build_nav_surface_matrix.py`, `build_recency_summary.py`, `extract_funnel.py`, `safe_push.sh`, `tools/audit_pick_funnel/build_ic_analysis.py`, `tools/audit_pick_funnel/build_nav_surface_matrix.py`, `tools/audit_pick_funnel/build_recency_summary.py`, `tools/audit_pick_funnel/extract_funnel.py`, `tools/audit_pick_funnel/run_swarm_verdict.py`, `tools/audit_pick_funnel/top_edges.py`, `tools/deploy_audit_files.py`, `top_edges.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `audit_dashboard/data/dashboard_data.json`, `audit_dashboard/data/nav_surface_edge_matrix.json`, `audit_dashboard/data/pick_funnel_90d.json`, `audit_dashboard/data/pick_funnel_rejected_universe.json`, `audit_dashboard/data/pick_funnel_today.json`, `audit_dashboard/data/pick_summary_stats_2w.json`, `audit_dashboard/data/pick_summary_stats_48h.json`, `audit_dashboard/data/strategy_ic_analysis.json`, `audit_dashboard/data/top_edges_per_class.json`, `dashboard_data.json`, `nav_surface_edge_matrix.json`, `strategy_ic_analysis.json`

### `pick-monitor-30min.yml`

- **Name:** Pick Monitor & Price Validator (30min)
- **Triggers:** schedule:
- **Cron:** `25 */2 * * *`
- **Jobs:** `monitor-and-validate`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/pick_monitor_report.js`, `alpha_engine/data/price_validation_log.js`, `alpha_engine/pick_monitor.py`, `alpha_engine/price_validator.py`
- **JSON I/O:** `alpha_engine/data/active_picks.json`, `alpha_engine/data/pick_monitor_report.json`, `alpha_engine/data/price_validation_log.json`

### `picks-now-live-pnl.yml`

- **Name:** Picks-Now Live PnL (hourly)
- **Triggers:** schedule:
- **Cron:** `24 * * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/picks_now_live_pnl.js`, `audit_dashboard/data/picks_now_track_record.js`, `tools/build_picks_now_track_record.py`, `tools/ftp_deploy_picks_now.py`, `tools/live_pnl_tracker.py`, `tools/resolve_picks_now.py`
- **JSON I/O:** `audit_dashboard/data/picks_now_live_pnl.json`, `audit_dashboard/data/picks_now_track_record.json`, `picks_now_live_pnl.json`, `picks_now_track_record.json`

### `picks-now-refresh.yml`

- **Name:** Picks NOW Refresh
- **Triggers:** schedule:
- **Cron:** `27 6,12,18 * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `audit_dashboard/data/picks_now.js`, `audit_dashboard/data/picks_now_model_finpredict_v4.js`, `picks_now_professional.py`, `safe_commit_push.sh`, `tools/build_intrabar_sym_dir_stats.py`, `tools/ftp_deploy_picks_now.py`, `tools/genome_to_raw_picks_sync.py`, `tools/merge_model_picks.py`, `tools/picks_now_professional.py`, `tools/refresh_stock_ohlcv.py`, `tools/resolve_picks_now.py`, `tools/save_picks_to_db.py`
- **JSON I/O:** `audit_dashboard/data/picks_now.json`, `audit_dashboard/data/picks_now_model_finpredict_v4.json`, `picks_now.json`, `picks_now_model_finpredict_v4.json`

### `picks_dispatch.yml`

- **Name:** Crypto Picks Dispatch
- **Triggers:** schedule:
- **Cron:** `26 */4 * * *`
- **Jobs:** `dispatch`
- **Scripts:** `scripts/send_top_picks_now.py`

### `poc-picks-checkpoint.yml`

- **Name:** POC Picks Checkpoint (2-week reminder)
- **Triggers:** schedule:
- **Cron:** `18 21 18 7 *`, `18 21 20 7 *`
- **Jobs:** `checkpoint`
- **Scripts:** `.github/scripts/safe_push.sh`, `github.sh`, `tools/resolve_poc_picks.py`

### `pod-emission-audit.yml`

- **Name:** pod emission audit
- **Triggers:** schedule:
- **Cron:** `10 5 * * *`
- **Jobs:** `audit`
- **Scripts:** `reports/audit3_confirmatory.js`, `reports/pod_emission_audit.js`, `reports/pod_emission_baseline.js`, `tests/test_pod_emission_audit.py`, `tools/pod_emission_audit.py`
- **JSON I/O:** `reports/audit3_confirmatory.json`, `reports/pod_emission_audit.json`, `reports/pod_emission_baseline.json`

### `pod-equity-breakout-emit.yml`

- **Name:** POD-EQUITY-BREAKOUT emitter
- **Triggers:** workflow_dispatch
- **Jobs:** `emit`

### `pod-h201-forward-clock.yml`

- **Name:** H-201 Pod Forward Clock
- **Triggers:** schedule:
- **Cron:** `20 22 * * *`
- **Jobs:** `forward-clock`
- **Scripts:** `.github/scripts/safe_push.sh`, `safe_push.sh`, `tools/per_class_edge_harness.py`, `tools/pod_forward.py`, `tools/pod_status.py`
- **JSON I/O:** `_anchor.json`

### `polymarket-signals.yml`

- **Name:** Polymarket Prediction Market Signals (Multi-Asset)
- **Triggers:** schedule:
- **Cron:** `2,32 * * * *`
- **Jobs:** `polymarket-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/prediction_market_picks.js`, `alpha_engine/data/prediction_market_whales.js`, `alpha_engine/kalshi_signals.py`, `alpha_engine/polymarket_signals.py`, `alpha_engine/prediction_market_consensus.py`, `alpha_engine/prediction_market_whales.py`, `copy_trader_intel/data/polymarket_picks.js`, `copy_trader_intel/data/polymarket_trader_profiles.js`, `copy_trader_intel/polymarket_scraper.py`
- **JSON I/O:** `_signals.json`, `alpha_engine/data/prediction_market_picks.json`, `alpha_engine/data/prediction_market_whales.json`, `copy_trader_intel/data/polymarket_picks.json`, `copy_trader_intel/data/polymarket_trader_profiles.json`, `kalshi_signals.json`, `polymarket_signals.json`

### `populate-alpha-macro-daily.yml`

- **Name:** Populate alpha_macro Daily
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `7 21 * * *`
- **Jobs:** `populate`
- **Scripts:** `alpha_engine/populate_alpha_macro.py`

### `portfolio-tracker.yml`

- **Name:** portfolio-tracker
- **Triggers:** schedule:
- **Cron:** `7 * * * *`
- **Jobs:** `track`
- **Scripts:** `.github/scripts/safe_push.sh`, `safe_push.sh`, `tests/test_portfolio_tracker.py`, `tools/portfolio_tracker.py`

### `portfolio-trackers.yml`

- **Name:** Portfolio Trackers (Real Money + Theory)
- **Triggers:** schedule:
- **Cron:** `48 * * * *`
- **Jobs:** `track`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `alpha_engine/data/real_money_history.js`, `alpha_engine/data/real_money_portfolio.js`, `alpha_engine/data/theory_portfolios.js`, `alpha_engine/data/theory_portfolios_history.js`, `audit_dashboard/data/theory_tracker.js`, `tools/build_theory_tracker_sidecar.py`
- **JSON I/O:** `alpha_engine/data/real_money_history.json`, `alpha_engine/data/real_money_portfolio.json`, `alpha_engine/data/theory_portfolios.json`, `alpha_engine/data/theory_portfolios_history.json`, `audit_dashboard/data/theory_tracker.json`

### `pre-spike-scan.yml`

- **Name:** Pre-Spike Early Warning
- **Triggers:** schedule:
- **Cron:** `26 12,13,14 * * 1-5`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `STOCKS/competition/forward_picks.js`, `STOCKS/scanners/data/pre_spike_picks.js`, `pre_spike_detector.py`
- **JSON I/O:** `STOCKS/competition/forward_picks.json`, `STOCKS/scanners/data/pre_spike_picks.json`

### `prediction-market-agents.yml`

- **Name:** Prediction Market Agents
- **Triggers:** schedule:
- **Cron:** `12 */2 * * *`
- **Jobs:** `prediction-market-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/pm_macro_expansion_picks.js`, `copy_trader_intel/data/polymarket_picks.js`, `copy_trader_intel/data/polymarket_trader_profiles.js`, `tools/pm_macro_expansion.py`
- **JSON I/O:** `alpha_engine/data/active_picks.json`, `alpha_engine/data/pm_macro_expansion_picks.json`, `copy_trader_intel/data/polymarket_picks.json`, `copy_trader_intel/data/polymarket_trader_profiles.json`

### `prediction-quality-tracker.yml`

- **Name:** Prediction Quality Tracker
- **Triggers:** schedule:
- **Cron:** `37 * * * *`
- **Jobs:** `track-quality`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/prediction_quality_history.js`, `alpha_engine/prediction_quality_tracker.py`, `prediction_quality_tracker.py`
- **JSON I/O:** `alpha_engine/data/prediction_quality_history.json`

### `protected-path-guard.yml`

- **Name:** Protected Path Guard
- **Triggers:** push:
- **Jobs:** `guard`
- **Scripts:** `event.pull_request.head.sh`, `github.event.pull_request.base.sh`, `github.event.pull_request.head.sh`, `github.sh`, `safe_push.sh`, `tests/test_protected_path_guard.py`, `tools/protected_path_guard.py`

### `proven-strategies-scanner.yml`

- **Name:** Proven Strategies Scanner
- **Triggers:** schedule:
- **Cron:** `50 */2 * * *`
- **Jobs:** `scan`
- **Scripts:** `../alpha_engine/data/active_picks.js`, `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/beaten_majors_picks.js`, `alpha_engine/data/rel_strength_picks.js`, `alpha_engine/data/rsi_cap_picks.js`, `data/active_picks.js`, `data/proven_strategy_picks.js`, `proven_strategies.py`, `proven_strategies/data/proven_strategy_picks.js`
- **JSON I/O:** `../alpha_engine/data/active_picks.json`, `active_picks.json`, `alpha_engine/data/active_picks.json`, `alpha_engine/data/beaten_majors_picks.json`, `alpha_engine/data/rel_strength_picks.json`, `alpha_engine/data/rsi_cap_picks.json`, `data/active_picks.json`, `data/proven_strategy_picks.json`, `proven_strategies/data/proven_strategy_picks.json`, `proven_strategy_picks.json`

### `provenance-verify.yml`

- **Name:** provenance-verify
- **Triggers:** schedule:
- **Cron:** `53 * * * *`
- **Jobs:** `verify`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/production_scanner.py`, `alpha_engine/provenance_hook.py`, `reports/provenance/status.js`, `safe_push.sh`, `tools/provenance_ledger.py`, `tools/provenance_reconcile.py`, `tools/provenance_resolver.py`
- **JSON I/O:** `forward_observations.json`, `reports/provenance/status.json`, `resolved_closed_picks_net.json`, `status.json`

### `prune-strategy-performance.yml`

- **Name:** Prune strategy_performance.json (30d)
- **Triggers:** schedule:
- **Cron:** `7 3 * * *`
- **Jobs:** `prune`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/strategy_performance.js`, `tools/prune_strategy_performance.py`
- **JSON I/O:** `alpha_engine/data/strategy_performance.json`, `strategy_performance.json`

### `qa-market-validation.yml`

- **Name:** QA Market Validation
- **Triggers:** schedule:
- **Cron:** `13 * * * *`
- **Jobs:** `qa-validation`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `/tmp/freshest_picks.js`, `alpha_engine/equity_price_failover.py`, `audit_dashboard/data/picks_now_live_pnl.js`, `audit_dashboard/data/qa_market_validation.js`, `safe_commit_push.sh`, `tools/qa_ledger.py`
- **JSON I/O:** `/tmp/freshest_picks.json`, `audit_dashboard/data/picks_now_live_pnl.json`, `audit_dashboard/data/qa_market_validation.json`

### `quan-engine-live.yml`

- **Name:** QUAN ENGINE - Live Autonomous Scanner
- **Triggers:** schedule:
- **Cron:** `43,13 * * * *`
- **Jobs:** `quan-engine`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `alpha_engine/outcome_resolver.py`, `quan_engine/audit_push.py`, `quan_engine/data/active_signals.js`, `quan_engine/data/market_analysis.js`, `safe_push.sh`
- **JSON I/O:** `quan_engine/data/active_signals.json`, `quan_engine/data/market_analysis.json`

### `quant-auditor-deep-nightly.yml`

- **Name:** Quant Auditor (deep nightly)
- **Triggers:** —
- **Cron:** `40 6 * * *`
- **Jobs:** `audit`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/dashboard_data.js`, `safe_push.sh`, `tmp/audit/result.js`, `tools/audit/schema_review_v1_2.js`
- **JSON I/O:** `audit_dashboard/data/dashboard_data.json`, `tmp/audit/result.json`, `tools/audit/schema_review_v1_2.json`

### `quant-auditor-fast-pr.yml`

- **Name:** Quant Auditor (fast PR check)
- **Triggers:** —
- **Jobs:** `audit`
- **Scripts:** `alpha_engine/config.py`, `alpha_engine/forward_validator.py`, `alpha_engine/outcome_resolver.py`, `alpha_engine/regime_position_sizer.py`, `alpha_engine/score_booster.py`, `alpha_engine/smart_picks_engine.py`, `alpha_engine/walkforward_validator.py`, `audit_dashboard/data/dashboard_data.js`, `audit_trail/check_asset_quality_gate.py`, `audit_trail/dashboard_generator.py`, `audit_trail/quality_gates.py`, `audit_trail/quality_monitor.py`, `audit_trail/transaction_cost_model.py`, `audit_trail/universal_pick_resolver.py`, `tmp/audit/result.js`, `tools/audit/schema_review_v1_2.js`
- **JSON I/O:** `audit_dashboard/data/dashboard_data.json`, `tmp/audit/result.json`, `tools/audit/schema_review_v1_2.json`

### `quick-guess-ml.yml`

- **Name:** Quick Guess ML Agent
- **Triggers:** schedule:
- **Cron:** `13 * * * *`
- **Jobs:** `quick-guess`
- **Scripts:** `.github/scripts/safe_push.sh`, `safe_push.sh`

### `rapid-validation-CLAUDECODE_Feb152026.yml`

- **Name:** Rapid Validation Engine
- **Triggers:** schedule:
- **Cron:** `19 */4 * * *`
- **Jobs:** `rapid-validation`

### `real_2hour_challenge.yml`

- **Name:** REAL 2-HOUR CHALLENGE - Live Market Data
- **Triggers:** workflow_dispatch
- **Jobs:** `real-challenge`
- **Scripts:** `.github/scripts/safe_push.sh`, `real_2hour_challenge.py`
- **JSON I/O:** `REAL_CHALLENGE_RESULTS.json`

### `realtime-challenge.yml`

- **Name:** realtime-challenge
- **Triggers:** schedule:
- **Cron:** `12-59/15 * * * *`
- **Jobs:** `cycle`
- **Scripts:** `.github/scripts/safe_push.sh`, `safe_push.sh`, `tools/realtime_challenge.py`

### `recommended-portfolio.yml`

- **Name:** Recommended Portfolio Generator
- **Triggers:** schedule:
- **Cron:** `41 * * * *`
- **Jobs:** `generate-portfolio`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/recommended_portfolio.js`, `alpha_engine/generate_recommended_portfolio.py`
- **JSON I/O:** `alpha_engine/data/recommended_portfolio.json`

### `refresh-creator-updates.yml`

- **Name:** Refresh Creator Updates
- **Triggers:** schedule:
- **Cron:** `39 2 * * *`
- **Jobs:** `refresh-updates`
- **Scripts:** `/tmp/refresh_result.js`, `/tmp/refresh_result_meta.js`
- **JSON I/O:** `/tmp/refresh_result.json`, `/tmp/refresh_result_meta.json`

### `refresh-top-movies.yml`

- **Name:** Refresh Top Movies Data
- **Triggers:** schedule:
- **Cron:** `44 */6 * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_push.sh`, `TORONTOEVENTS_ANTIGRAVITY/shared/top-movies.js`, `tools/scrapers/top_movies_scraper.py`
- **JSON I/O:** `TORONTOEVENTS_ANTIGRAVITY/shared/top-movies.json`

### `regime-detector.yml`

- **Name:** Daily Regime Detection + Position Sizing
- **Triggers:** schedule:
- **Cron:** `30 20 * * 1-5`, `43 14 * * 0`
- **Jobs:** `regime-detection`, `meta-labeler-training`
- **Scripts:** `meta_labeler.py`, `position_sizer.py`, `regime_detector.py`

### `regime-terminal.yml`

- **Name:** Regime Terminal  HMM Live Scanner
- **Triggers:** schedule:
- **Cron:** `36,6 * * * *`
- **Jobs:** `regime-scan`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `STOCKS/competition/.regime_cache.js`, `alpha_engine/data/hmm_regime.js`, `regime_terminal/data/active_signals.js`, `regime_terminal/data/regime_state.js`
- **JSON I/O:** `STOCKS/competition/.regime_cache.json`, `active_signals.json`, `alpha_engine/data/hmm_regime.json`, `hmm_regime.json`, `regime_cache.json`, `regime_state.json`, `regime_terminal/data/active_signals.json`, `regime_terminal/data/regime_state.json`

### `research-orchestrator.yml`

- **Name:** Research Orchestrator (weekly)
- **Triggers:** —
- **Cron:** `29 6 * * 6`
- **Jobs:** `research`
- **Scripts:** `.github/scripts/safe_push.sh`, `safe_push.sh`, `tools/swarm/swarm_run.py`

### `resolver-step5-6-backfill.yml`

- **Name:** Resolver Step 5-6 — at_raw_picks Backfill
- **Triggers:** workflow_dispatch:
- **Jobs:** `backfill`
- **Scripts:** `universal_pick_resolver.py`

### `resolver-step7-apply.yml`

- **Name:** Resolver Step 7 — active_picks_sync APPLY
- **Triggers:** workflow_dispatch:
- **Jobs:** `apply-sync`
- **Scripts:** `alpha_engine/active_picks_sync.py`, `alpha_engine/data/closed_picks.js`
- **JSON I/O:** `alpha_engine/data/closed_picks.json`

### `riseoftheclaw-weekly-backtest.yml`

- **Name:** [RiseOfTheClaw] Weekly Backtest + Elimination
- **Triggers:** schedule:
- **Cron:** `39 3 * * 0`
- **Jobs:** `backtest`
- **Scripts:** `KIMI_RISEOFTHECLAW/backtest_engine.py`, `KIMI_RISEOFTHECLAW/data/backtest_detail.js`, `KIMI_RISEOFTHECLAW/data/backtest_rankings.js`, `data/backtest_rankings.js`
- **JSON I/O:** `KIMI_RISEOFTHECLAW/data/backtest_detail.json`, `KIMI_RISEOFTHECLAW/data/backtest_rankings.json`, `backtest_rankings.json`, `data/backtest_rankings.json`

### `robust-edge-miner.yml`

- **Name:** robust-edge-miner
- **Triggers:** —
- **Cron:** `41 */12 * * *`
- **Jobs:** `mine`
- **Scripts:** `reports/entry_cell_scan_robust_latest.js`, `tools/mine_entry_condition_cells.py`
- **JSON I/O:** `reports/entry_cell_scan_robust_latest.json`

### `rsi5070-forward-snapshot.yml`

- **Name:** rsi5070 Forward-Test Snapshot (Daily)
- **Triggers:** —
- **Cron:** `40 7 * * *`
- **Jobs:** `snapshot`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `audit_dashboard/data/crypto_rsi5070_us_forward_status.js`, `audit_dashboard/data/entry_conditions_forward.js`, `safe_push.sh`, `tools.rsi5070_forward_tracker.py`, `tools/crypto_rsi5070_forward_tracker.py`, `tools/stamp_entry_conditions.py`
- **JSON I/O:** `audit_dashboard/data/crypto_rsi5070_us_forward_status.json`, `audit_dashboard/data/entry_conditions_forward.json`, `crypto_rsi5070_us_forward_status.json`, `dashboard_data.json`, `entry_conditions_forward.json`

### `runner-smoke-test-linux.yml`

- **Name:** Runner Smoke Test (Linux)
- **Triggers:** workflow_dispatch:
- **Jobs:** `probe`

### `runner-smoke-test.yml`

- **Name:** RUNNER SMOKE TEST (temporary)
- **Triggers:** workflow_dispatch:
- **Jobs:** `smoke`

### `schema-drift-audit.yml`

- **Name:** Schema Drift Audit
- **Triggers:** schedule:
- **Cron:** `40 3 * * *`
- **Jobs:** `schema-check`
- **Scripts:** `tools/db_schema_snapshot.py`

### `schema-drift-watchdog.yml`

- **Name:** Schema Drift Watchdog
- **Triggers:** schedule:
- **Cron:** `50 9 * * *`
- **Jobs:** `drift-check`

### `scrape-events.yml`

- **Name:** Scrape events
- **Triggers:** workflow_dispatch:
- **Cron:** `58 4 * * *`, `58 3 * * *`
- **Jobs:** `gate`, `scrape`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/fix_orphan_submodules.sh`, `.github/scripts/safe_push.sh`, `TORONTOEVENTS_ANTIGRAVITY/metadata.js`, `add_missing_events.py`, `data/metadata.js`, `github.sh`, `next/events.js`, `next/metadata.js`, `tools/scrape_and_sync_events.py`
- **JSON I/O:** `TORONTOEVENTS_ANTIGRAVITY/metadata.json`, `data/metadata.json`, `events.json`, `last_update.json`, `metadata.json`, `next/events.json`, `next/metadata.json`

### `sec-edgar-fetch.yml`

- **Name:** SEC EDGAR  Insider Trades & 13F Holdings
- **Triggers:** schedule:
- **Cron:** `6 13 * * 1-5`, `6 6 * * 0`
- **Jobs:** `sec-fetch`

### `secret-rotation-reminder.yml`

- **Name:** Secret Rotation Reminder
- **Triggers:** schedule:
- **Cron:** `6 9 1 * *`
- **Jobs:** `create-rotation-reminder`

### `secret-scan.yml`

- **Name:** Secret Scan (M-043)
- **Triggers:** —
- **Cron:** `41 4 * * *`
- **Jobs:** `pr-secret-scan`, `scheduled-secret-scan`
- **Scripts:** `/tmp/gitleaks-git.js`, `/tmp/gitleaks-head.js`
- **JSON I/O:** `/tmp/gitleaks-git.json`, `/tmp/gitleaks-head.json`

### `self_optimizing_trading.yml`

- **Name:** Self-Optimizing Trading Bot - Auto-Validates & Tweaks
- **Triggers:** schedule, push, workflow_dispatch
- **Cron:** `13 */4 * * *`
- **Jobs:** `trade`
- **Scripts:** `.github/scripts/safe_push.sh`, `self_optimizing_bot.py`
- **JSON I/O:** `performance_history.json`, `trading_results.json`

### `send-accountability-reminders.yml`

- **Name:** Send Accountability Reminders
- **Triggers:** schedule:
- **Cron:** `20 * * * *`
- **Jobs:** `send-reminders`
- **Scripts:** `/tmp/reminder_response.js`
- **JSON I/O:** `/tmp/reminder_response.json`

### `sidecar-status-update.yml`

- **Name:** Sidecar Status Markdown Update
- **Triggers:** schedule:
- **Cron:** `32 */4 * * *`
- **Jobs:** `render`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `//findtorontoevents.ca/audit/data/dashboard_data.js`, `audit_dashboard/data/dashboard_data.js`, `github.sh`, `tools/render_sidecar_status_md.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `audit_dashboard/data/dashboard_data.json`, `dashboard_data.json`

### `sign-coherence-gate.yml`

- **Name:** Sign-Coherence Gate
- **Triggers:** schedule:
- **Cron:** `33 4 * * *`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_trail/sign_coherence_check.py`, `audit_trail/sign_flip_purge.py`, `reports/sign_coherence_2026-06-02.js`
- **JSON I/O:** `reports/sign_coherence_2026-06-02.json`, `steps.scan.outputs.json`

### `signal-engine.yml`

- **Name:** Crypto Signal Engine
- **Triggers:** schedule:
- **Cron:** `39,9 * * * *`, `40 2 * * *`
- **Jobs:** `signal-engine`
- **Scripts:** `.github/notify-failure.sh`, `.github/scripts/safe_push.sh`, `crypto_signal_engine/audit_push.py`, `crypto_signal_engine/data/active_picks.js`
- **JSON I/O:** `crypto_signal_engine/data/active_picks.json`

### `signal-integrator.yml`

- **Name:** Signal Integrator - Isolated Source Aggregator
- **Triggers:** schedule:
- **Cron:** `24 * * * *`
- **Jobs:** `integrate`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/integration_report.js`, `alpha_engine/isolated_signal_integrator.py`
- **JSON I/O:** `alpha_engine/data/integration_report.json`

### `signal-quality-monitor.yml`

- **Name:** Signal Quality Monitor
- **Triggers:** schedule:
- **Cron:** `14 * * * *`
- **Jobs:** `monitor-quality`
- **Scripts:** `.github/scripts/safe_push.sh`, `reports/quality/latest.js`
- **JSON I/O:** `reports/quality/latest.json`

### `signal-recorder.yml`

- **Name:** Signal Recorder
- **Triggers:** schedule:
- **Cron:** `33 * * * *`, `3 4 * * *`
- **Jobs:** `record-signals`
- **Scripts:** `.github/scripts/safe_push.sh`, `signal_recorder/combo_engine.py`, `signal_recorder/export_hub_combos.py`, `signal_recorder/forward_test_picks.py`, `signal_recorder/outcome_tracker.py`, `signal_recorder/system_scanner.py`, `signal_recorder/tv_technicals.py`

### `signal_tracking.yml`

- **Name:** Signal Tracking & Validation - Beat the Market
- **Triggers:** schedule, push, workflow_dispatch
- **Cron:** `35 */2 * * *`
- **Jobs:** `track-and-validate`
- **Scripts:** `.github/scripts/safe_push.sh`, `self_optimizing_bot.py`, `signal_tracker.py`
- **JSON I/O:** `signals_database.json`, `tweak_history.json`, `validation_results.json`

### `simulation-picks-resolver.yml`

- **Name:** AI Hedge Fund Simulation — Weekly Pick Resolution
- **Triggers:** schedule:
- **Cron:** `29 23 * * 6`
- **Jobs:** `resolve-simulation-picks`

### `skyrocket-detector.yml`

- **Name:** Skyrocket Detector  Live Scanner
- **Triggers:** schedule:
- **Cron:** `4 * * * *`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`

### `sleeve-daily.yml`

- **Name:** sleeve daily marks
- **Triggers:** schedule:
- **Cron:** `17 22 * * *`
- **Jobs:** `marks`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `audit_dashboard/data/sleeve_daily.js`, `audit_dashboard/data/sleeve_summary.js`, `paper_trading/data/sleeves_state.js`, `safe_commit_push.sh`, `tools/sleeve_daily_summary.py`
- **JSON I/O:** `audit_dashboard/data/sleeve_daily.json`, `audit_dashboard/data/sleeve_summary.json`, `paper_trading/data/sleeves_state.json`

### `smart-money-tracker.yml`

- **Name:** \U0001F9E0 Smart Money Intelligence
- **Triggers:** schedule:
- **Cron:** `20 11 * * 1-5`, `20 14 * * 0`
- **Jobs:** `finnhub-data`, `sec-13f`, `social-sentiment`, `consensus`
- **Scripts:** `insider_tracker.py`, `sec_13f_tracker.py`, `wsb_sentiment.py`

### `smart-picks-tracker.yml`

- **Name:** Smart Picks Tracker
- **Triggers:** schedule:
- **Cron:** `20 * * * *`
- **Jobs:** `track`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `alpha_engine/data/smart_picks.js`, `alpha_engine/data/smart_picks_history.js`, `alpha_engine/smart_picks_engine.py`, `alpha_engine/smart_picks_tracker.py`, `smart_picks_engine.py`
- **JSON I/O:** `alpha_engine/data/smart_picks.json`, `alpha_engine/data/smart_picks_history.json`, `smart_picks.json`

### `social-prediction-tracker.yml`

- **Name:** Social Media Prediction Tracker
- **Triggers:** schedule:
- **Cron:** `55 */2 * * *`
- **Jobs:** `track-predictions`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `data/leaderboard.js`, `predictions/audit_push.py`, `scrapers/coincodex_scraper.py`, `scrapers/coinmarketcap_scraper.py`, `scrapers/crypto_community_scraper.py`, `scrapers/currents_kol_scraper.py`, `scrapers/eventregistry_kol_scraper.py`, `scrapers/fourchan_scraper.py`, `scrapers/gnews_kol_scraper.py`, `scrapers/kalshi_scraper.py`, `scrapers/limitless_scraper.py`, `scrapers/mediastack_kol_scraper.py`, `scrapers/messari_kol_scraper.py`, `scrapers/newsapi_kol_scraper.py`, `scrapers/polymarket_scraper.py`, `scrapers/reddit_scraper.py`, `scrapers/stocktwits_scraper.py`, `scrapers/substack_kol_scraper.py`, `scrapers/telegram_kol_scraper.py`, `scrapers/thenewsapi_kol_scraper.py`, `scrapers/tradingview_scraper.py`, `scrapers/twitter_scraper.py`, `scrapers/web_kol_scraper.py`, `scrapers/youtube_kol_scraper.py` … (+3)
- **JSON I/O:** `data/leaderboard.json`

### `social_investigation.yml`

- **Name:** Social Media Algo Trader Investigation
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `24 12 * * *`
- **Jobs:** `investigate-traders`
- **Scripts:** `.github/scripts/safe_push.sh`, `social_trader_database.py`
- **JSON I/O:** `social_traders.json`

### `specialized-scanners.yml`

- **Name:** Specialized Scanners - Rocket, Short Engine, TSMOM
- **Triggers:** schedule:
- **Cron:** `32 1,5,9,13,17,21 * * *`
- **Jobs:** `run-scanners`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/rocket_picks.js`, `alpha_engine/data/short_dominant_picks.js`, `alpha_engine/data/tsmom_picks.js`, `alpha_engine/rocket_scanner.py`, `alpha_engine/short_dominant_engine.py`, `alpha_engine/tsmom_strategy.py`
- **JSON I/O:** `alpha_engine/data/rocket_picks.json`, `alpha_engine/data/short_dominant_picks.json`, `alpha_engine/data/tsmom_picks.json`

### `spike-scanner.yml`

- **Name:** Spike Scanner
- **Triggers:** schedule:
- **Cron:** `26 */2 * * *`
- **Jobs:** `scan`

### `sports-betting-refresh.yml`

- **Name:** Sports Betting  Odds Refresh & Auto-Settle
- **Triggers:** workflow_dispatch
- **Jobs:** `odds-refresh`, `custom-sports-update`
- **Scripts:** `.sql/.sh`, `/tmp/odds_probe.js`, `/tmp/today.js`, `alpha_engine/data/sports_prediction_market_signals.js`, `backfill/sports_custom_picks.js`, `live-monitor/backfill/sports_prediction_market_signals.js`, `live-monitor/balldontlie_odds_fallback.py`, `live-monitor/betway_ca_scraper.py`, `live-monitor/cfl_odds_scraper.py`, `live-monitor/highlightly_odds_fallback.py`, `live-monitor/multi_source_odds_fallback.py`, `live-monitor/nfl_odds_scraper.py`, `live-monitor/nhl_nba_odds_fallback.py`, `live-monitor/nhl_odds_scraper.py`, `live-monitor/oddsharvester_clv_backfill.py`, `live-monitor/olg_line_checker.py`, `live-monitor/olg_prolineplus_scraper.py`, `live-monitor/sportsbetting_lib/backtest_runner.py`, `live-monitor/sportsdataverse_backfill.py`, `live-monitor/thesportsdb_schedule_gate.py`, `prediction_market_agents/sports_prediction_market_bridge.py`, `tools/update_custom_sports_picks.py`, `update_custom_sports_picks.py`
- **JSON I/O:** `/tmp/odds_probe.json`, `/tmp/today.json`, `alpha_engine/data/sports_prediction_market_signals.json`, `backfill/sports_custom_picks.json`, `live-monitor/backfill/sports_prediction_market_signals.json`, `sports_custom_picks.json`

### `sports-data-snapshots.yml`

- **Name:** Sports data snapshots
- **Triggers:** workflow_dispatch
- **Jobs:** `snapshot`
- **Scripts:** `live-monitor/data/nhl_goalies_today.js`, `live-monitor/data/tennis_elo_ratings.js`, `live-monitor/tennis_elo_engine.py`, `tools/pinnacle_anchor_scrape.py`, `tools/scrapers/nhl_goalie_scraper.py`
- **JSON I/O:** `live-monitor/data/nhl_goalies_today.json`, `live-monitor/data/tennis_elo_ratings.json`, `nhl_goalies_today.json`, `tennis_elo_ratings.json`

### `sports-forensics-weekly.yml`

- **Name:** Sports Forensics Weekly
- **Triggers:** workflow_dispatch
- **Jobs:** `forensics`
- **Scripts:** `tools/validate_sports_api_schema.py`

### `sports-prediction-market-sync.yml`

- **Name:** Sports Prediction Market Sync
- **Triggers:** workflow_dispatch
- **Jobs:** `sync`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `alpha_engine/data/sports_prediction_market_signals.js`, `alpha_engine/sports_prediction_market_sync.py`, `backfill/sports_prediction_market_signals.js`
- **JSON I/O:** `alpha_engine/data/sports_prediction_market_signals.json`, `backfill/sports_prediction_market_signals.json`

### `sports-smoke-and-e2e.yml`

- **Name:** Sports endpoint smoke + Playwright
- **Triggers:** pull_request:
- **Jobs:** `smoke`, `deploy-guard`
- **Scripts:** `config/auto_place_policy.js`, `live-monitor/sports-betting.js`, `tests/sports_betting_js_errors.spec.js`, `tests/test_sports_endpoints_smoke.py`, `tools/deploy_sports_files.sh`
- **JSON I/O:** `config/auto_place_policy.json`

### `spy-data-refresh.yml`

- **Name:** SPY 20d Return Refresh
- **Triggers:** schedule:
- **Cron:** `43 6 * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/spy_20d_return.js`, `tools/fetch_spy_20d_return.py`
- **JSON I/O:** `alpha_engine/data/spy_20d_return.json`

### `stale-branch-cleanup.yml`

- **Name:** Stale Branch Cleanup
- **Triggers:** schedule:
- **Cron:** `31 6 * * 1`
- **Jobs:** `cleanup`

### `statistical_validation.yml`

- **Name:** Statistical Rigor Validation - Thousands of Signals
- **Triggers:** schedule, workflow_dispatch
- **Cron:** `23 0 * * *`
- **Jobs:** `statistical-validation`
- **Scripts:** `.github/scripts/safe_push.sh`, `statistical_validator.py`

### `stock-picks-writer.yml`

- **Name:** stock_picks writer (legacy table backfill)
- **Triggers:** schedule:
- **Cron:** `30 13 * * *`
- **Jobs:** `write`
- **Scripts:** `audit_dashboard/data/stocksunify2_active_picks.js`, `data/daily-stocks.js`, `tests/test_stock_picks_writer.py`, `tools/stock_picks_writer.py`, `tools/sync_stocksunify2.py`
- **JSON I/O:** `audit_dashboard/data/stocksunify2_active_picks.json`, `data/daily-stocks.json`

### `stocks-daily-stocksunify.yml`

- **Name:** STOCKSUNIFY Daily Stock Picks
- **Triggers:** schedule:
- **Cron:** `32 21 * * 1-5`
- **Jobs:** `generate`
- **Scripts:** `.github/scripts/safe_push.sh`, `STOCKSUNIFY/data/daily-stocks.js`, `STOCKSUNIFY/package-lock.js`
- **JSON I/O:** `STOCKSUNIFY/data/daily-stocks.json`, `STOCKSUNIFY/package-lock.json`, `daily-stocks.json`

### `stocks-daily.yml`

- **Name:** Daily Stock Picks Generator (STOCKSUNIFY)
- **Triggers:** schedule:
- **Cron:** `41 21 * * 1-5`
- **Jobs:** `generate`
- **Scripts:** `.github/scripts/safe_push.sh`, `STOCKSUNIFY/data/daily-stocks.js`
- **JSON I/O:** `STOCKSUNIFY/data/daily-stocks.json`, `daily-stocks.json`

### `stocksunify2-ledger-port.yml`

- **Name:** STOCKSUNIFY2 Ledger Port (in-repo)
- **Triggers:** schedule:
- **Cron:** `24 21 * * 1-5`
- **Jobs:** `generate-ledger`
- **Scripts:** `.github/scripts/safe_push.sh`, `data/daily-stocks.js`
- **JSON I/O:** `data/daily-stocks.json`

### `stocksunify2-pull.yml`

- **Name:** STOCKSUNIFY2 daily-stocks sync (in-repo ledger)
- **Triggers:** schedule:
- **Cron:** `14 13 * * *`
- **Jobs:** `pull`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `audit_dashboard/data/stocksunify2_active_picks.js`, `data/daily-stocks.js`, `github.sh`, `tools/sync_stocksunify2.py`
- **JSON I/O:** `audit_dashboard/data/stocksunify2_active_picks.json`, `data/daily-stocks.json`

### `strategy-exploration.yml`

- **Name:** Strategy Exploration (Scheduled)
- **Triggers:** schedule:
- **Cron:** `12 */6 * * *`
- **Jobs:** `explore`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `docs/strategy_hub/strategies.js`, `docs/strategy_hub/strategies_hub.js`, `tools/ci_anchor_gate.py`, `tools/cron_explore_strategies.py`
- **JSON I/O:** `docs/strategy_hub/strategies.json`, `docs/strategy_hub/strategies_hub.json`

### `strategy-forward-tester.yml`

- **Name:** Strategy Forward Tester
- **Triggers:** schedule:
- **Cron:** `47 */2 * * *`
- **Jobs:** `forward-test`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/strategies/connors_rsi2.py`, `alpha_engine/strategies/new_strategies/forex_carry.py`, `alpha_engine/strategies/new_strategies/tsmom.py`, `tools/data/strategy_prover_results.js`, `tools/strategy_prover/strategy_prover.py`
- **JSON I/O:** `tools/data/strategy_prover_results.json`

### `strategy-funnel-hourly.yml`

- **Name:** Strategy Funnel Hourly Refresh
- **Triggers:** schedule:
- **Cron:** `31 * * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_push.sh`, `audit_dashboard/data/strategy_funnel_data.js`
- **JSON I/O:** `audit_dashboard/data/strategy_funnel_data.json`, `strategy_funnel_data.json`

### `strategy-health-monitor.yml`

- **Name:** Strategy Health Monitor
- **Triggers:** schedule:
- **Cron:** `34 */4 * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_push.sh`, `strategy_health/data/banned_strategies.js`
- **JSON I/O:** `banned_strategies.json`, `strategy_health/data/banned_strategies.json`

### `strategy-health-report.yml`

- **Name:** Strategy Health Report
- **Triggers:** schedule:
- **Cron:** `52 8 * * *`
- **Jobs:** `report`

### `strategy-hub-db-publish.yml`

- **Name:** strategy-hub-db-publish
- **Triggers:** schedule:
- **Cron:** `25 * * * *`
- **Jobs:** `publish`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `docs/strategy_hub/forward_progress.js`, `safe_commit_push.sh`, `tools/hub_forward_progress.py`, `tools/hub_prereg_forward.py`, `tools/strategy_hub.py`
- **JSON I/O:** `docs/strategy_hub/forward_progress.json`

### `strategy-perf-by-class-rebuild.yml`

- **Name:** Strategy Perf By Class Rebuild
- **Triggers:** schedule:
- **Cron:** `22 13 * * *`
- **Jobs:** `rebuild`
- **Scripts:** `audit_dashboard/data/strategy_perf_by_class.js`, `tools/export_strategy_perf_by_class.py`, `tools/rebuild_strategy_stats_all_classes.py`
- **JSON I/O:** `audit_dashboard/data/strategy_perf_by_class.json`, `strategy_perf_by_class.json`

### `strategy-performance-no-regression.yml`

- **Name:** strategy_performance.json no-regression guard
- **Triggers:** pull_request:
- **Jobs:** `check`
- **Scripts:** `alpha_engine/data/strategy_performance.js`, `alpha_engine/forward_validator.py`, `github.event.pull_request.base.sh`, `github.event.pull_request.head.sh`, `tools/prune_strategy_performance.py`
- **JSON I/O:** `alpha_engine/data/strategy_performance.json`, `strategy_performance.json`

### `strategy-tribunal.yml`

- **Name:** Strategy Kill Tribunal
- **Triggers:** schedule:
- **Cron:** `53 14 * * 5`
- **Jobs:** `tribunal`
- **Scripts:** `.github/scripts/safe_push.sh`, `/audit/data/strategy_tribunal_latest.js`, `audit_dashboard/data/strategy_tribunal_latest.js`, `audit_trail/data/emitter_audit.js`, `tools/strategy_kill_tribunal.py`
- **JSON I/O:** `/audit/data/strategy_tribunal_latest.json`, `audit_dashboard/data/strategy_tribunal_latest.json`, `audit_trail/data/emitter_audit.json`

### `sustained-gainer-scan.yml`

- **Name:** Sustained Gainer Confluence Scanner
- **Triggers:** schedule:
- **Cron:** `25,55 * * * *`
- **Jobs:** `sustained-gainer`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/sustained_gainer_state.js`, `alpha_engine/sustained_gainer_algorithm.py`
- **JSON I/O:** `alpha_engine/data/sustained_gainer_state.json`

### `swarm-janitor.yml`

- **Name:** swarm-janitor
- **Triggers:** schedule:
- **Cron:** `12 4 * * *`
- **Jobs:** `janitor`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `github.sh`, `tools/swarm/swarm_janitor.py`

### `swarm-pick-review.yml`

- **Name:** Swarm Pick Review (resolve + weekly + patterns + tournament promotion)
- **Triggers:** schedule:
- **Cron:** `48 3 * * *`
- **Jobs:** `refresh`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `.github/scripts/safe_push.sh`, `audit_dashboard/data/swarm_leaderboard.js`, `audit_dashboard/data/swarm_pattern_tags.js`, `audit_dashboard/data/swarm_picks.js`, `github.sh`, `tools/ai_attribution/build_ai_leaderboard.py`, `tools/swarm/outcome_resolver_swarm.py`, `tools/swarm/pattern_miner.py`, `tools/swarm/promote_tournament_picks.py`, `tools/swarm/swarm_pick_schema.py`, `tools/swarm/weekly_review.py`
- **JSON I/O:** `audit_dashboard/data/swarm_leaderboard.json`, `audit_dashboard/data/swarm_pattern_tags.json`, `audit_dashboard/data/swarm_picks.json`, `swarm_picks.json`

### `swarm-sync-v2.yml`

- **Name:** Swarm State Sync
- **Triggers:** schedule:
- **Cron:** `4/30 * * * *`
- **Jobs:** `sync`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `github.sh`, `safe_push.sh`, `tools/swarm_sync.py`
- **JSON I/O:** `agent_shared_memory.json`, `agent_swarm_state.json`

### `swing_screener_daily.yml`

- **Name:** UEPS Swing Screener Daily
- **Triggers:** —
- **Cron:** `11 14 * * 1-5`
- **Jobs:** `run-swing-screener`
- **Scripts:** `alpha_engine/data/swing_picks.js`, `alpha_engine/data/swing_screener_picks.js`, `alpha_engine/equity_price_failover.py`, `alpha_engine/swing_screener_runner.py`, `audit_dashboard/data/swing_screener_picks.js`
- **JSON I/O:** `alpha_engine/data/swing_picks.json`, `alpha_engine/data/swing_screener_picks.json`, `audit_dashboard/data/swing_screener_picks.json`

### `system-health-check.yml`

- **Name:** System Health Check
- **Triggers:** schedule:
- **Cron:** `36 */2 * * *`
- **Jobs:** `health-check`
- **Scripts:** `.github/scripts/safe_push.sh`, `circuit_breaker_system.py`, `data_fetcher_enhanced.py`, `forward_testing/signal_quality_ml.py`, `forward_trade_executor_v2.py`, `reports/health/latest.js`, `risk_management/position_sizer.py`, `signal_aggregator/integrations.py`, `signal_aggregator/ml_consensus.py`
- **JSON I/O:** `reports/health/latest.json`

### `taste-profile-scan.yml`

- **Name:** Taste Profile Scanner
- **Triggers:** workflow_dispatch:
- **Cron:** `42 3 * * 0`
- **Jobs:** `scan`
- **Scripts:** `favcreators/public/taste-profile/taste_profile.js`, `tools/deploy_to_ftp.py`, `tools/taste_profile_scanner.py`
- **JSON I/O:** `favcreators/public/taste-profile/taste_profile.json`, `taste_profile.json`

### `test-fast.yml`

- **Name:** Test Fast Variants
- **Triggers:** workflow_dispatch:
- **Jobs:** `test`

### `test-portfolios.yml`

- **Name:** Test Portfolios  Hourly Strategy Validation
- **Triggers:** schedule:
- **Cron:** `16 * * * *`
- **Jobs:** `run`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `battleground/data/test_portfolios.js`, `battleground/test_portfolios.py`
- **JSON I/O:** `battleground/data/test_portfolios.json`

### `top-gainers-scan.yml`

- **Name:** Top Gainers Spike Scanner
- **Triggers:** schedule:
- **Cron:** `34,4 13-19 * * 1-5`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `STOCKS/competition/forward_picks.js`, `STOCKS/scanners/data/top_gainers_picks.js`, `STOCKS/scanners/top_gainers_scanner.py`
- **JSON I/O:** `STOCKS/competition/forward_picks.json`, `STOCKS/scanners/data/top_gainers_picks.json`

### `torontoevent-algorithm-refresh.yml`

- **Name:** [torontoevent.net] Algorithm Competition Refresh
- **Triggers:** schedule:
- **Cron:** `58 10 * * 0`
- **Jobs:** `refresh-competition`
- **Scripts:** `.github/scripts/assert_ftp_host.sh`, `.github/scripts/safe_push.sh`, `STOCKS/competition/competition-crypto.js`, `STOCKS/competition/competition-forex.js`, `STOCKS/competition/competition-meme_coins.js`, `STOCKS/competition/competition-penny_stocks.js`, `STOCKS/competition/competition-results.js`, `STOCKS/competition/competition-slim.js`, `STOCKS/competition/competition-stocks.js`, `STOCKS/competition/forward_picks.js`, `STOCKS/competition/run_competition.py`
- **JSON I/O:** `STOCKS/competition/competition-crypto.json`, `STOCKS/competition/competition-forex.json`, `STOCKS/competition/competition-meme_coins.json`, `STOCKS/competition/competition-penny_stocks.json`, `STOCKS/competition/competition-results.json`, `STOCKS/competition/competition-slim.json`, `STOCKS/competition/competition-stocks.json`, `STOCKS/competition/forward_picks.json`, `competition-results.json`, `competition-slim.json`

### `torontoevent-backtest-and-deploy.yml`

- **Name:** [torontoevent.net] Run Backtests & Deploy Dashboards
- **Triggers:** schedule:
- **Cron:** `22 6 * * *`, `7-59/15 14-21 * * 1-5`, `22 */4 * * 0,6`
- **Jobs:** `backtest`
- **Scripts:** `.github/scripts/safe_push.sh`, `//torontoevent.net/kimi-claw/data/dashboard_data.js`, `//torontoevent.net/kimi-claw/data/tier1_summary.js`, `KIMI_CLAW_RESEARCH_FEB162026/backtest_framework.py`, `KIMI_CLAW_RESEARCH_FEB162026/generate_dashboard_data.py`, `KIMI_CLAW_RESEARCH_FEB162026/run_tier1_backtest.py`, `KIMI_CLAW_RESEARCH_FEB162026/strategies_tier1.py`, `KIMI_RISEOFTHECLAW/live_scanner.py`, `generate_dashboard_data.py`, `live_scanner.py`
- **JSON I/O:** `//torontoevent.net/kimi-claw/data/dashboard_data.json`, `//torontoevent.net/kimi-claw/data/tier1_summary.json`

### `torontoevent-deploy-competition.yml`

- **Name:** [torontoevent.net] Deploy Competition to Live Site
- **Triggers:** push:
- **Jobs:** `deploy`
- **Scripts:** `.github/scripts/assert_ftp_host.sh`, `STOCKS/competition/competition-crypto.js`, `STOCKS/competition/competition-forex.js`, `STOCKS/competition/competition-meme_coins.js`, `STOCKS/competition/competition-penny_stocks.js`, `STOCKS/competition/competition-slim.js`, `STOCKS/competition/competition-stocks.js`, `STOCKS/competition/forward_picks.js`, `backtest_cursor.py`, `cross_aggregation/data/consensus_outcomes.js`, `cross_aggregation/data/super_signals.js`, `simpleton_backtest.py`, `simpleton_backtester.py`
- **JSON I/O:** `STOCKS/competition/competition-crypto.json`, `STOCKS/competition/competition-forex.json`, `STOCKS/competition/competition-meme_coins.json`, `STOCKS/competition/competition-penny_stocks.json`, `STOCKS/competition/competition-slim.json`, `STOCKS/competition/competition-stocks.json`, `STOCKS/competition/forward_picks.json`, `cross_aggregation/data/consensus_outcomes.json`, `cross_aggregation/data/super_signals.json`

### `torontoevent-deploy-live-monitor.yml`

- **Name:** [torontoevent.net] Deploy Live Monitor APIs
- **Triggers:** push:
- **Jobs:** `deploy`
- **Scripts:** `.github/scripts/assert_ftp_host.sh`

### `torontoevent-deploy-riseoftheclaw.yml`

- **Name:** [torontoevent.net] Deploy Rise of the Claw
- **Triggers:** schedule:
- **Cron:** `17/30 * * * *`
- **Jobs:** `deploy`
- **Scripts:** `KIMI_RISEOFTHECLAW/live_scanner.py`, `KIMI_RISEOFTHECLAW/signal_tracker.py`, `data/live_competition.js`, `data/scan_runs.js`
- **JSON I/O:** `data/live_competition.json`, `data/scan_runs.json`

### `torontoevent-goldmine-tracker.yml`

- **Name:** [torontoevent.net] Goldmine Tracker - Archive & Maintain
- **Triggers:** schedule:
- **Cron:** `15 7 * * *`, `15 18 * * *`, `15 0 * * *`
- **Jobs:** `track-and-maintain`

### `torontoevent-rapid-validation.yml`

- **Name:** [torontoevent.net] Rapid Validation Engine
- **Triggers:** schedule:
- **Cron:** `57 * * * *`
- **Jobs:** `rapid-validation`

### `torontoevent-spike-scanner.yml`

- **Name:** [torontoevent.net] Spike Scanner
- **Triggers:** schedule:
- **Cron:** `29/30 * * * *`
- **Jobs:** `scan`

### `track-quick-picks.yml`

- **Name:** Track Quick Pick Portfolios
- **Triggers:** schedule:
- **Cron:** `57 23 * * 1-5`, `57 12 * * 0`
- **Jobs:** `track-portfolios`

### `traditional-test-portfolios.yml`

- **Name:** Traditional Test Portfolios (5-8)
- **Triggers:** schedule:
- **Cron:** `43 13 * * 1-5`, `43 19 * * 1-5`, `43 1 * * 1-5`, `43 7 * * 1-5`
- **Jobs:** `run-portfolios`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/traditional_portfolio_results.js`, `alpha_engine/data/traditional_portfolio_state.js`
- **JSON I/O:** `alpha_engine/data/traditional_portfolio_results.json`, `alpha_engine/data/traditional_portfolio_state.json`

### `tribunal-runtime-gate.yml`

- **Name:** Tribunal Runtime Gate
- **Triggers:** —
- **Jobs:** `runs-for-real`
- **Scripts:** `//findtorontoevents.ca/audit/data/dashboard_data.js`, `//findtorontoevents.ca/audit/data/dashboard_payload.js`, `audit_dashboard/data/dashboard_data.js`, `tools/assert_tribunal_runs.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `//findtorontoevents.ca/audit/data/dashboard_payload.json`, `audit_dashboard/data/dashboard_data.json`

### `tv-paper-tpsl-watchdog.yml`

- **Name:** TV Paper TP/SL Watchdog
- **Triggers:** schedule:
- **Cron:** `26,41,56,11 * * * *`
- **Jobs:** `audit`
- **Scripts:** `alpha_engine/data/tv_paper_positions_snapshot.js`, `tools/tv_paper_tpsl_audit.py`
- **JSON I/O:** `alpha_engine/data/tv_paper_positions_snapshot.json`

### `tv-strategy-scanner.yml`

- **Name:** TradingView Strategy Scanner
- **Triggers:** schedule:
- **Cron:** `22 */4 * * *`
- **Jobs:** `scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `tv_strategy_scanner.py`

### `ueps-pick-runner.yml`

- **Name:** UEPS Pick Runner
- **Triggers:** —
- **Cron:** `43 */4 * * *`
- **Jobs:** `run-ueps-pickers`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/equity_price_failover.py`, `audit_dashboard/data/ueps_picks.js`, `dashboard_generator.py`, `safe_push.sh`, `tools/run_ueps_pickers.py`
- **JSON I/O:** `active_picks.json`, `alpha_engine/data/active_picks.json`, `audit_dashboard/data/ueps_picks.json`, `ueps_picks.json`

### `ueps_smoke_tests.yml`

- **Name:** UEPS Smoke Tests
- **Triggers:** —
- **Jobs:** `ueps-pytest`
- **Scripts:** `_resolver.py`, `alpha_engine/dividend_history_fetcher.py`, `alpha_engine/earnings_calendar_fetcher.py`, `alpha_engine/fundamentals_fetcher.py`, `alpha_engine/long_term_pick_contract.py`, `alpha_engine/swing_resolver.py`, `alpha_engine/swing_screener.py`, `alpha_engine/thesis_resolver.py`, `alpha_engine/value_screener.py`, `screener.py`, `steps.py`, `tests/test_dividend_history_fetcher.py`, `tests/test_earnings_calendar_fetcher.py`, `tests/test_fundamentals_fetcher.py`, `tests/test_long_term_pick_contract.py`, `tests/test_swing_resolver.py`, `tests/test_swing_screener.py`, `tests/test_thesis_resolver.py`, `tests/test_value_backtest.py`, `tests/test_value_screener.py`

### `universe-expander.yml`

- **Name:** ALPHA ENGINE - Universe Expander
- **Triggers:** schedule:
- **Cron:** `24 */4 * * *`
- **Jobs:** `expand-universe`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/universe_expansion.js`, `alpha_engine/gainer_universe_expander.py`
- **JSON I/O:** `alpha_engine/data/universe_expansion.json`

### `update-creator-news.yml`

- **Name:** Update Creator News
- **Triggers:** schedule:
- **Cron:** `33 */2 * * *`
- **Jobs:** `update-news`
- **Scripts:** `/tmp/result.js`
- **JSON I/O:** `/tmp/result.json`

### `validate-hf-asset-class.yml`

- **Name:** Validate HF by asset class
- **Triggers:** —
- **Cron:** `35 6 * * *`
- **Jobs:** `validate`
- **Scripts:** `alpha_engine/conviction_stack.py`, `audit_trail/data/dashboard_hc_parity.js`, `audit_trail/data/hf_asset_class_report.js`, `audit_trail/data/tier_significance.js`, `config/hf_conviction_tiers.js`, `tests/test_dashboard_hc_rules.py`, `tests/test_hf_pick_contracts.py`, `tests/test_hf_validation_stats.py`, `tools/dashboard_hc_rules.py`, `tools/hf_pick_contracts.py`, `tools/hf_validation_stats.py`, `tools/tier_significance.py`, `tools/validate_dashboard_parity.py`, `tools/validate_hf_by_asset_class.py`
- **JSON I/O:** `audit_trail/data/dashboard_hc_parity.json`, `audit_trail/data/hf_asset_class_report.json`, `audit_trail/data/tier_significance.json`, `config/hf_conviction_tiers.json`

### `validation-gates.yml`

- **Name:** Validation Gates (P0.0h)
- **Triggers:** pull_request:
- **Jobs:** `validation-gates`
- **Scripts:** `alpha_engine/money_ready_verdict.py`, `audit_dashboard/data/dashboard_data.js`, `scripts/lint_workflow_masking.py`, `tests/test_anti_overfit_gate_2026_11_20.py`, `tests/test_anti_overfit_validator.py`, `tests/test_anti_overfit_wireup.py`, `tests/test_profit_program_math_2026_11_20.py`, `tests/test_profit_program_policies_2026_11_20.py`, `tests/test_purge_zero_pnl_picks.py`, `tools/pbo_cscv.py`, `tools/run_anti_overfit_audit.py`, `tools/wfe.py`
- **JSON I/O:** `audit_dashboard/data/dashboard_data.json`

### `value_resolver_quarterly.yml`

- **Name:** UEPS Value Resolver Quarterly
- **Triggers:** —
- **Cron:** `35 7 1 */3 *`
- **Jobs:** `run-value-resolver`
- **Scripts:** `alpha_engine/data/long_term_value_closures.js`, `alpha_engine/data/value_resolver_closures.js`, `alpha_engine/equity_price_failover.py`, `alpha_engine/value_resolver_runner.py`, `audit_dashboard/data/value_resolver_closures.js`
- **JSON I/O:** `alpha_engine/data/long_term_value_closures.json`, `alpha_engine/data/value_resolver_closures.json`, `audit_dashboard/data/value_resolver_closures.json`

### `value_screener_weekly.yml`

- **Name:** UEPS Value Screener Weekly
- **Triggers:** —
- **Cron:** `27 6 * * 1`
- **Jobs:** `run-value-screener`
- **Scripts:** `alpha_engine/data/long_term_value_picks.js`, `alpha_engine/data/value_screener_picks.js`, `alpha_engine/equity_price_failover.py`, `alpha_engine/value_screener_runner.py`, `audit_dashboard/data/value_screener_picks.js`, `tests/test_ueps_workflow_yaml.py`
- **JSON I/O:** `alpha_engine/data/long_term_value_picks.json`, `alpha_engine/data/value_screener_picks.json`, `audit_dashboard/data/value_screener_picks.json`

### `verification-tests.yml`

- **Name:** Verification Tests
- **Triggers:** —
- **Jobs:** `verification-tests`
- **Scripts:** `alpha_engine/audit3_tribunal.py`, `audit_trail/excluded_cohorts.py`, `claims/verification_claims.js`, `test_capacity_model.py`, `tests/test_capacity_model.py`, `tests/test_check_dossier_citations.py`, `tests/test_check_excluded_summary.py`, `tests/test_coverage_limits_doc.py`, `tests/test_dossier_coverage_caveats.py`, `tests/test_edge_research_tally_consistency.py`, `tests/test_excluded_cohorts_summary.py`, `tests/test_excluded_rows_wiring.py`, `tests/test_pmc_promotion_consistency.py`, `tests/test_verify_peer_claims.py`, `tools/capacity_model.py`, `tools/check_dossier_citations.py`, `tools/check_excluded_summary.py`, `tools/pmc_pilot_monitor.py`, `tools/prediction_market_consensus_pilot.py`, `tools/track_pmc_paper_pilot.py`, `tools/verify_peer_claims.py`
- **JSON I/O:** `claims/verification_claims.json`

### `verified-pilot-daily.yml`

- **Name:** Verified pilot daily
- **Triggers:** schedule:
- **Cron:** `53 6 * * *`
- **Jobs:** `pilot`
- **Scripts:** `.github/scripts/assert_no_conflict_markers.sh`, `.github/scripts/safe_push.sh`, `audit_dashboard/data/strategy_admissibility.js`, `audit_dashboard/data/verified_edge_status.js`, `reports/crypto_wf_forward_stats_latest.js`, `reports/etf_forward_stats_latest.js`, `reports/faber_forward_stats_latest.js`, `reports/pilot_forward_dashboard.js`, `reports/pilot_forward_summary.js`, `reports/verified_pilots_daily_latest.js`, `safe_push.sh`, `tools/run_verified_pilots_daily.py`, `tools/strategy_admissibility_report.py`, `verified_strategies/WALKFORWARD_REPORT.js`, `verified_strategies/paper_pilot/crypto_wf_hyro_paper_log.js`, `verified_strategies/paper_pilot/crypto_wf_hyro_state.js`, `verified_strategies/paper_pilot/etf_dual_momentum_closed.js`, `verified_strategies/paper_pilot/etf_dual_momentum_paper_log.js`, `verified_strategies/paper_pilot/etf_dual_momentum_state.js`, `verified_strategies/paper_pilot/etf_forward_stats.js`, `verified_strategies/paper_pilot/faber_taa_paper_log.js`, `verified_strategies/paper_pilot/faber_taa_positions.js`, `verified_strategies/paper_pilot/forex_carry_g10_paper_log.js`, `verified_strategies/paper_pilot/forex_carry_g10_state.js`
- **JSON I/O:** `audit_dashboard/data/strategy_admissibility.json`, `audit_dashboard/data/verified_edge_status.json`, `reports/crypto_wf_forward_stats_latest.json`, `reports/etf_forward_stats_latest.json`, `reports/faber_forward_stats_latest.json`, `reports/pilot_forward_dashboard.json`, `reports/pilot_forward_summary.json`, `reports/verified_pilots_daily_latest.json`, `verified_strategies/WALKFORWARD_REPORT.json`, `verified_strategies/paper_pilot/crypto_wf_hyro_paper_log.json`, `verified_strategies/paper_pilot/crypto_wf_hyro_state.json`, `verified_strategies/paper_pilot/etf_dual_momentum_closed.json`, `verified_strategies/paper_pilot/etf_dual_momentum_paper_log.json`, `verified_strategies/paper_pilot/etf_dual_momentum_state.json`, `verified_strategies/paper_pilot/etf_forward_stats.json`, `verified_strategies/paper_pilot/faber_taa_paper_log.json`, `verified_strategies/paper_pilot/faber_taa_positions.json`, `verified_strategies/paper_pilot/forex_carry_g10_paper_log.json`, `verified_strategies/paper_pilot/forex_carry_g10_state.json`

### `volatile-alt-scanner.yml`

- **Name:** VOLATILE ALT SCANNER Hyperliquid High-Vol Alts
- **Triggers:** schedule:
- **Cron:** `24 * * * *`
- **Jobs:** `volatile-alt-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/volatile_alt_picks.js`, `alpha_engine/volatile_alt_scanner.py`
- **JSON I/O:** `alpha_engine/data/active_picks.json`, `alpha_engine/data/volatile_alt_picks.json`

### `walk-forward-backtest.yml`

- **Name:** Walk-Forward Backtest (Weekly)
- **Triggers:** schedule:
- **Cron:** `15 8 * * 0`
- **Jobs:** `walk-forward`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/forex_walk_forward_results.js`, `alpha_engine/data/institutional_backtest_report.js`, `alpha_engine/data/walk_forward_results.js`, `alpha_engine/data/wf_audit_picks.js`, `alpha_engine/forex_walk_forward_builtins.py`, `alpha_engine/generate_wf_audit_picks.py`, `alpha_engine/walk_forward_backtester.py`, `backtest_results/walk_forward_results.js`
- **JSON I/O:** `alpha_engine/data/forex_walk_forward_results.json`, `alpha_engine/data/institutional_backtest_report.json`, `alpha_engine/data/walk_forward_results.json`, `alpha_engine/data/wf_audit_picks.json`, `backtest_results/walk_forward_results.json`

### `walkforward-gate.yml`

- **Name:** walkforward-gate
- **Triggers:** pull_request:
- **Jobs:** `gate`
- **Scripts:** `alpha_engine/data/backtest_forward_correlation.js`, `alpha_engine/data/walkforward_results.js`, `tests/test_walkforward_gate.py`, `tools/check_walkforward_gate.py`
- **JSON I/O:** `alpha_engine/data/backtest_forward_correlation.json`, `alpha_engine/data/walkforward_results.json`

### `weekly-filter.yml`

- **Name:** Weekly Real-Money Filter
- **Triggers:** schedule:
- **Cron:** `1 6 * * 1`
- **Jobs:** `run-filter`
- **Scripts:** `.github/scripts/safe_commit_push.sh`, `safe_commit_push.sh`, `tools/edge_filter_engine_v3.py`

### `weekly-scorecard.yml`

- **Name:** weekly-scorecard
- **Triggers:** schedule:
- **Cron:** `17 6 * * 1`
- **Jobs:** `scorecard`
- **Scripts:** `.github/scripts/safe_push.sh`, `safe_push.sh`, `tools/weekly_scorecard.py`

### `weekly-stock-simulation.yml`

- **Name:** Weekly Exhaustive Stock Simulation
- **Triggers:** schedule:
- **Cron:** `56 6 * * 0`
- **Jobs:** `run-exhaustive-simulation`

### `weekly-strategy-scorecard.yml`

- **Name:** Weekly Strategy Scorecard
- **Triggers:** schedule:
- **Cron:** `11 0 * * 0`
- **Jobs:** `scorecard`
- **Scripts:** `.github/scripts/safe_push.sh`, `tools/data/strategy_prover_results.js`, `tools/strategy_prover/drift_monitor.py`, `tools/strategy_prover/strategy_prover.py`
- **JSON I/O:** `tools/data/strategy_prover_results.json`

### `weekly_score_quartile_spread.yml`

- **Name:** Weekly score quartile spread
- **Triggers:** —
- **Cron:** `49 14 * * 1`
- **Jobs:** `quartile-spread`
- **Scripts:** `//findtorontoevents.ca/audit/data/dashboard_data.js`, `analyze_audit_scores_vs_pnl.py`, `audit_dashboard/data/dashboard_data.js`, `tools/data/score_pnl_analysis.js`, `tools/weekly_score_quartile_regression.py`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_data.json`, `audit_dashboard/data/dashboard_data.json`, `dashboard_data.json`, `tools/data/score_pnl_analysis.json`

### `what-worked-insights.yml`

- **Name:** What Worked Active Picks Insights
- **Triggers:** schedule:
- **Cron:** `49 */4 * * *`
- **Jobs:** `what-worked`
- **Scripts:** `.github/scripts/safe_push.sh`, `//findtorontoevents.ca/audit/data/dashboard_payload.js`, `alpha_engine/data/what_worked.js`, `alpha_engine/what_worked.py`, `audit_trail/data/dashboard_payload.js`
- **JSON I/O:** `//findtorontoevents.ca/audit/data/dashboard_payload.json`, `alpha_engine/data/what_worked.json`, `audit_trail/data/dashboard_payload.json`, `dashboard_payload.json`

### `winner-pattern-scanner.yml`

- **Name:** Winner Pattern Precursor Scanner
- **Triggers:** schedule:
- **Cron:** `22,52 * * * *`
- **Jobs:** `winner-pattern-scan`
- **Scripts:** `.github/scripts/safe_push.sh`, `alpha_engine/data/active_picks.js`, `alpha_engine/data/precursor_history.js`, `alpha_engine/data/precursor_picks.js`, `alpha_engine/winner_pattern_strategy.py`
- **JSON I/O:** `alpha_engine/data/active_picks.json`, `alpha_engine/data/precursor_history.json`, `alpha_engine/data/precursor_picks.json`

### `won-pnl-contradiction-backfill.yml`

- **Name:** Won PNL Contradiction Backfill
- **Triggers:** workflow_dispatch:
- **Jobs:** `backfill`
- **Scripts:** `audit_won_picks_auto.py`, `tools/audit_won_picks_auto.py`
- **JSON I/O:** `Z.json`

### `workflow-lint.yml`

- **Name:** Workflow lint (actionlint)
- **Triggers:** push:
- **Jobs:** `actionlint`
- **Scripts:** `scripts/lint_workflow_masking.py`, `tools/gha_queue_scheduled_runs.py`, `tools/gha_stagger_minute_zero.py`

### `worldclass-intelligence.yml`

- **Name:** World-Class Intelligence  Daily Pipeline
- **Triggers:** schedule:
- **Cron:** `30 11 * * 1-5`, `55 14 * * 0`
- **Jobs:** `worldclass-intelligence`
- **Scripts:** `congress_tracker.py`, `cusum_detector.py`, `finbert_sentiment.py`, `hmm_regime.py`, `hyperparam_optimizer.py`, `macro_intelligence.py`, `meta_labeling.py`, `onchain_analytics.py`, `options_flow.py`, `portfolio_optimizer.py`, `signal_bundles.py`, `transfer_entropy_analyzer.py`, `walk_forward_validator.py`, `worldquant_alphas.py`

### `worldclass-pipeline.yml`

- **Name:** World-Class Algorithm Pipeline
- **Triggers:** schedule:
- **Cron:** `45 20 * * 1-5`, `8 15 * * 0`
- **Jobs:** `regime`, `alphas`, `bundles`, `intelligence`, `validate`, `summary`
- **Scripts:** `congress_tracker.py`, `cusum_detector.py`, `finbert_sentiment.py`, `fred_macro.py`, `meta_labeler.py`, `onchain_analytics.py`, `options_flow.py`, `portfolio_optimizer.py`, `position_sizer.py`, `regime_detector.py`, `signal_bundles.py`, `transfer_entropy_analyzer.py`, `walk_forward_validator.py`, `worldquant_alphas.py`

### `wsl-runner-manager.yml`

- **Name:** WSL Runner Manager
- **Triggers:** workflow_dispatch:
- **Jobs:** `manage-runner`, `check-status`
- **Scripts:** `run.sh`
