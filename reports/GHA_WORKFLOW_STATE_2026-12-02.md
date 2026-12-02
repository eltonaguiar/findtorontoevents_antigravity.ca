# GitHub Actions — per-workflow state, 2026-12-02

**403 live workflows** on `origin/main`. The API returns 413 records: 403 live + 7 tombstones (deleted files whose records persist) + 3 `dynamic/*` (Dependabot, Pages, Copilot — not files). Every live workflow has an API record; none are invisible.

Log text is read from the API ZIP because `gh run view --log` returns 0 bytes on this host.
**343 of 403 live workflows have real log text**; the rest are stated as gaps, not passes.

| verdict (live only) | workflows |
|---|---|
| LOG_READ | 285 |
| PARTLY_SKIPPED | 59 |
| NOT_SCANNED | 28 |
| LOG_UNAVAILABLE | 21 |
| NO_RUN | 4 |
| no_jobs | 3 |
| FAILED_STEP | 3 |

latest conclusion (live only): success 363, no run 24, in_progress 9, failure 3, pending 2, cancelled 2

## Workflows needing action

| workflow | latest | streak | runs | verdict | failed steps | skipped | errors | warnings | log |
|---|---|---|---|---|---|---|---|---|---|
| Clear Channel Command | failure | — | 0 | FAILED_STEP | Clear Channel | 1 | 0 | 0 | 26553 ch |
| gha-quality-framework | failure | 1x failure | 1 | FAILED_STEP | Gate on NEW blocking violations (basel | 2 | 0 | 0 | 60170 ch |
| QA Market Validation | failure | 1x success | 2 | FAILED_STEP | Run QA ledger | 1 | 0 | 0 | NOT READ |
| rsi5070 Forward-Test Snapshot (Daily) | success | — | 0 | LOG_READ | — | — | 4 | 2 | 90004 ch |
| Signal Recorder | success | 1x success | 1 | PARTLY_SKIPPED | — | 3 | 0 | 0 | 62961 ch |
| Forward-Test New Strategies Tracker | success | — | 0 | PARTLY_SKIPPED | — | 2 | 1 | 1 | 26769 ch |
| Meta-Strategy Permutation Engine | success | 1x success | 1 | PARTLY_SKIPPED | — | 9 | 1 | 0 | 67531 ch |
| Resolver Step 5-6 — at_raw_picks Backfill | success | — | 0 | PARTLY_SKIPPED | — | 1 | 3 | 0 | 44284 ch |
| RUNNER SMOKE TEST (temporary) | success | — | 0 | PARTLY_SKIPPED | — | 1 | 1 | 2 | 26322 ch |
| Sports Betting  Odds Refresh & Auto-Settle | success | — | 0 | PARTLY_SKIPPED | — | 7 | 1 | 1 | 97030 ch |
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
| No stale DB passwords | success | 18x success | 18 | LOG_READ | — | — | 1 | 0 | 39464 ch |
| Operator Review — Manual Candidates daily snap | success | — | 0 | LOG_READ | — | — | 1 | 1 | 78511 ch |
| Outcome Resolver  Validate Unresolved Picks | success | 1x success | 1 | LOG_READ | — | — | 1 | 6 | 113063 ch |
| Peer claim verification (weekly) | success | — | 0 | LOG_READ | — | — | 1 | 1 | 94365 ch |
| Picks NOW Refresh | success | — | 0 | LOG_READ | — | — | 1 | 1 | 187748 ch |
| POD-EQUITY-BREAKOUT emitter | success | — | 0 | LOG_READ | — | — | 2 | 0 | 29014 ch |
| provenance-verify | success | 1x success | 1 | LOG_READ | — | — | 1 | 1 | 59630 ch |
| Quant Auditor (deep nightly) | success | — | 0 | LOG_READ | — | — | 1 | 4 | 52820 ch |
| Quant Auditor (fast PR check) | success | — | 0 | LOG_READ | — | — | 2 | 2 | 34898 ch |
| robust-edge-miner | success | — | 0 | LOG_READ | — | — | 1 | 1 | 34919 ch |
| Schema Drift Watchdog | success | — | 0 | LOG_READ | — | — | 4 | 1 | 30380 ch |
| Sign-Coherence Gate | success | — | 0 | LOG_READ | — | — | 4 | 1 | 34464 ch |
| sleeve daily marks | success | — | 0 | LOG_READ | — | — | 1 | 1 | 32865 ch |
| Sports Prediction Market Sync | success | — | 0 | LOG_READ | — | — | 1 | 0 | 24563 ch |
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
| Crypto Signal Engine | success | 3x success | 3 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 97444 ch |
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
| Mutation Lifecycle Runner | success | 1x success | 1 | PARTLY_SKIPPED | — | 2 | 0 | 0 | 23095 ch |
| Optimize Score Thresholds | success | — | 0 | PARTLY_SKIPPED | — | 6 | 0 | 0 | 31446 ch |
| Pick Data Quality Gate | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 24950 ch |
| QUAN ENGINE - Live Autonomous Scanner | success | 3x success | 3 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 105301 ch |
| SEC EDGAR  Insider Trades & 13F Holdings | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 9340 ch |
| Secret Rotation Reminder | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 23564 ch |
| Signal Quality Monitor | success | 2x success | 2 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 66444 ch |
| Sports endpoint smoke + Playwright | success | — | 0 | PARTLY_SKIPPED | — | 2 | 0 | 4 | 74025 ch |
| stock_picks writer (legacy table backfill) | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 24759 ch |
| Strategy Genome Evolution | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | 54003 ch |
| Strategy Kill Tribunal | success | — | 0 | PARTLY_SKIPPED | — | 1 | 0 | 0 | NOT READ |
| UEPS Swing Screener Daily | success | — | 0 | PARTLY_SKIPPED | — | 2 | 0 | 0 | NOT READ |

## Error lines inside runs reported as success

**No stale DB passwords** (`success`)
    Grep for stale hardcoded DB passwords	Fail if stale password literals found	2026-12-02T06:49:52.3156878Z [36;1m    echo "::error::Stale hardcoded DB password found (pattern: $PAT)

**Operator Review — Manual Candidates daily snapshot** (`success`)
    2026-12-01T07:38:48.7254977Z [36;1m# fail-closed. Any drift here surfaces a `:::error:::` warning in the[0m

**Outcome Resolver  Validate Unresolved Picks** (`success`)
    resolve-outcomes	Mirror resolved outcomes to MySQL at_signal_outcomes (INC	2026-12-02T07:07:42.7060668Z [36;1m  echo "::error title=at_signal_outcomes_mirror::backfill_local_sourc

**Peer claim verification (weekly)** (`success`)
    2026-11-30T06:48:40.1041588Z [36;1mecho "::error title=peer-claim-verification::could not push the weekly refresh"[0m

**Picks NOW Refresh** (`success`)
    refresh	Freshness assert (fail***LOUD if picks_now.json was NOT regenerated)	2026-12-02T06:55:55.4420295Z [36;1m    print(f'::error title=picks_now_stale::picks_now.json was NOT r

**POC Picks Checkpoint (2-week reminder)** (`success`)
    2026-11-26T08:29:00.9797673Z Traceback (most recent call last):

**POD-EQUITY-BREAKOUT emitter** (`success`)
    2026-11-27T01:41:52.2925019Z [36;1mtest "$n" -gt 0 \|\| { echo "::error::price cache empty after refresh"; exit 1; }[0m
    2026-11-27T01:41:52.3097508Z [36;1mtest "$n" -gt 0 \|\| { echo "::error::dry run produced 0 rows - refusing to write"; exit 1; }[0m

**provenance-verify** (`success`)
    verify	Commit status + ANCHOR the head sha	2026-12-02T07:07:02.6736895Z [36;1m    echo "::error::could not push provenance status after 5 attempts"[0m

**Quant Auditor (deep nightly)** (`success`)
    audit	Validate result against output schema	2026-12-02T07:01:18.2889463Z [36;1m    print('::error::output failed schema validation:', e.message); sys.exit(1)[0m

**Quant Auditor (fast PR check)** (`success`)
    2026-12-01T11:48:27.1323432Z [36;1m    print('::error::output failed schema validation:', e.message)[0m
    2026-12-01T11:48:30.4372738Z [36;1m    print('::error::quant-auditor-fast verdict: REJECT')[0m

**Resolver Step 5-6 — at_raw_picks Backfill** (`success`)
    2026-11-26T02:14:19.4038927Z [36;1m  echo "::error::confirm input must be exactly 'APPLY-BACKFILL' (got 'APPLY-BACKFILL'). Aborting."[0m
    2026-11-26T02:14:19.5337053Z [36;1m    print("::error::No DB password in env (MYSQL_PASSWORD / AUDIT_DB_PASS secret unset).")[0m

**robust-edge-miner** (`success`)
    2026-12-02T01:08:12.4584975Z [36;1m    print(f'::error title=miner_no_output::scan JSON unreadable: {e}'); sys.exit(1)[0m

**rsi5070 Forward-Test Snapshot (Daily)** (`success`)
    2026-12-01T07:52:57.4951033Z [36;1m        print(f'::error::missing required field {k}', file=sys.stderr)[0m
    2026-12-01T07:52:57.4953003Z [36;1m    print(f'::error::wr_pct_last30d is None despite n_last30d={d[\"n_last30d\"]}>0', file=sys.stderr)[0m

**RUNNER SMOKE TEST (temporary)** (`success`)
    2026-11-26T20:47:29.2330305Z [36;1m  echo "::error::checkout missing .github/workflows"[0m

**Schema Drift Watchdog** (`success`)
    2026-12-01T09:56:10.5539817Z [36;1m    print('::error::No baseline schema file found under schemas/')[0m
    2026-12-01T09:56:10.5553863Z [36;1m    print(f'::error::SCHEMA_DRIFT_REMOVED {c}')[0m


## Not reviewed

| workflow | why |
|---|---|
| AI Tournament Pipeline — Daily Picks + DB Ingest | LOG_UNAVAILABLE — failed to get run log: HTTP 410: Server Error (https://api.github.com/ |
| ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds | LOG_UNAVAILABLE — log zip unreadable: File is not a zip file |
| Real-Time Battle Test - Eliminate Losers, Optimize | LOG_UNAVAILABLE — failed to get run log: HTTP 410: Server Error (https://api.github.com/ |
| DNA Genome Daily Pipeline | LOG_UNAVAILABLE — log zip unreadable: File is not a zip file |
| Rapid Fire - NOW Scanner | LOG_UNAVAILABLE — run 46832154487 is still in progress; logs will be available when it i |
| Polymarket Prediction Market Signals (Multi-Asset) | LOG_UNAVAILABLE — run 46831849503 is still in progress; logs will be available when it i |
| Regime Terminal  HMM Live Scanner | LOG_UNAVAILABLE — run 46832446462 is still in progress; logs will be available when it i |
| Skyrocket Detector  Live Scanner | LOG_UNAVAILABLE — run 46832424564 is still in progress; logs will be available when it i |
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

- `.github/workflows/db-secret-scan.yml` (DB Secret Scan) last failure
- `.github/workflows/mermaid-test-deploy.yml` (Mermaid Test Deploy) last failure
- `.github/workflows/ops-arm64-fleet-validation.yml` (Ops - ARM64 fleet validation) last success
- `.github/workflows/ops-laptop-ssh-setup.yml` (Ops - laptop SSH setup) last failure
- `.github/workflows/ops-laptop-ssh-tunnel.yml` (Ops - laptop sshd in WSL + reverse tunnel) last failure
- `.github/workflows/ops-laptop-wsl-addkey.yml` (Ops - laptop WSL authorise desktop key) last success
- `.github/workflows/ops-laptop-wsl-probe.yml` (Ops - laptop WSL probe) last success
