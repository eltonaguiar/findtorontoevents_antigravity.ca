# GHA quality framework (Q1-Q10)

<<<<<<< HEAD
<<<<<<< HEAD
- workflows scanned: 421 (parse errors: 0)
- aggregate score: 96.0/100
- blocking violations: 77
=======
- workflows scanned: 415 (parse errors: 0)
- aggregate score: 95.5/100
- blocking violations: 84
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
- workflows scanned: 421 (parse errors: 0)
- aggregate score: 96.4/100
- blocking violations: 54
>>>>>>> origin/main
- runtime signals merged: True

## Findings by rule

| Rule | Name | Severity | Count |
|---|---|---|---|
<<<<<<< HEAD
| Q1 | cron-stampede | P2 | 60 |
| Q2 | unpinned-action | P1 | 0 |
| Q3 | write-all-default | P1 | 25 |
| Q4 | self-push-without-skip-ci | P2 | 4 |
| Q5 | duplicate-producer | P0 | 21 |
<<<<<<< HEAD
| Q6 | orphan-artifact | P2 | 166 |
| Q7 | silent-failure | P0 | 29 |
| Q8 | missing-timeout | P1 | 2 |
=======
| Q6 | orphan-artifact | P2 | 171 |
| Q7 | silent-failure | P0 | 34 |
| Q8 | missing-timeout | P1 | 4 |
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
| Q9 | secret-sprawl | P2 | 18 |
| Q10 | dead-schedule | P2 | 29 |
=======
| Q1 | cron-stampede | P2 | 59 |
| Q2 | unpinned-action | P1 | 0 |
| Q3 | write-all-default | P1 | 6 |
| Q4 | self-push-without-skip-ci | P2 | 4 |
| Q5 | duplicate-producer | P0 | 19 |
| Q6 | orphan-artifact | P2 | 162 |
| Q7 | silent-failure | P0 | 29 |
| Q8 | missing-timeout | P1 | 0 |
| Q9 | secret-sprawl | P2 | 19 |
| Q10 | dead-schedule | P2 | 28 |
>>>>>>> origin/main
| Q11 | dispatch-default-shadows-var | P2 | 1 |

## Blocking findings

| Rule | Workflow | Detail |
|---|---|---|
<<<<<<< HEAD
| Q3 | Backfill OHLCV Features | pushes to the repo but declares no `permissions:` |
| Q3 | Backfill Missing Audit Trail Sources | pushes to the repo but declares no `permissions:` |
| Q3 | Run Backtests & Deploy Dashboards | pushes to the repo but declares no `permissions:` |
| Q3 | Benchmark Comparison  Daily | pushes to the repo but declares no `permissions:` |
| Q3 | Breakout Arena  3 Approaches | pushes to the repo but declares no `permissions:` |
| Q3 | Claude Code Gainer ML Tracker | pushes to the repo but declares no `permissions:` |
| Q3 | Crypto Gainer ML Live Tracker | pushes to the repo but declares no `permissions:` |
| Q3 | Deploy Vetted Master-Picks | pushes to the repo but declares no `permissions:` |
| Q3 | Enhanced ML Crypto Train & Predict | pushes to the repo but declares no `permissions:` |
| Q3 | Forward Signal Scanner | pushes to the repo but declares no `permissions:` |
| Q3 | Funding-Rate Archive Collector | pushes to the repo but declares no `permissions:` |
| Q3 | Gainer Predictor Scanner | pushes to the repo but declares no `permissions:` |
| Q3 | Gate Config Emit | pushes to the repo but declares no `permissions:` |
| Q3 | Strategy Genome Evolution | pushes to the repo but declares no `permissions:` |
| Q3 | GHA scan job (reusable) | pushes to the repo but declares no `permissions:` |
| Q3 | KIMI Goldmine Data Collection | pushes to the repo but declares no `permissions:` |
| Q3 | Meta-Strategy Permutation Engine | pushes to the repo but declares no `permissions:` |
| Q3 | ML Forward Test 1745 Models | pushes to the repo but declares no `permissions:` |
| Q3 | Overnight Mutations | pushes to the repo but declares no `permissions:` |
| Q3 | Skyrocket Detector  Live Scanner | pushes to the repo but declares no `permissions:` |
| Q3 | SPY 20d Return Refresh | pushes to the repo but declares no `permissions:` |
| Q3 | swarm-janitor | pushes to the repo but declares no `permissions:` |
| Q3 | [torontoevent.net] Run Backtests & Deploy Dashboards | pushes to the repo but declares no `permissions:` |
| Q3 | TradingView Strategy Scanner | pushes to the repo but declares no `permissions:` |
=======
| Q3 | Benchmark Comparison  Daily | pushes to the repo but declares no `permissions:` |
| Q3 | Claude Code Gainer ML Tracker | pushes to the repo but declares no `permissions:` |
| Q3 | Strategy Genome Evolution | pushes to the repo but declares no `permissions:` |
| Q3 | Overnight Mutations | pushes to the repo but declares no `permissions:` |
| Q3 | [torontoevent.net] Run Backtests & Deploy Dashboards | pushes to the repo but declares no `permissions:` |
>>>>>>> origin/main
| Q3 | Weekly Strategy Scorecard | pushes to the repo but declares no `permissions:` |
| Q5 | (repo) | 2 workflows write OPTIMIZATION_REPORT.md |
| Q5 | (repo) | 2 workflows write REAL_CHALLENGE_FINAL.md |
| Q5 | (repo) | 2 workflows write REAL_CHALLENGE_RESULTS.json |
| Q5 | (repo) | 2 workflows write STOCKS/competition/forward_picks.json |
| Q5 | (repo) | 2 workflows write STOCKSUNIFY/data/daily-stocks.json |
| Q5 | (repo) | 2 workflows write alpha_engine/data/active_picks.json |
<<<<<<< HEAD
| Q5 | (repo) | 2 workflows write audit_dashboard/data/ai_tournament_model_summary.json |
| Q5 | (repo) | 2 workflows write audit_dashboard/data/ai_tournament_picks_latest.json |
=======
>>>>>>> origin/main
| Q5 | (repo) | 3 workflows write copy_trader_intel/data/polymarket_picks.json |
| Q5 | (repo) | 3 workflows write copy_trader_intel/data/polymarket_trader_profiles.json |
| Q5 | (repo) | 2 workflows write daily-stocks.json |
| Q5 | (repo) | 6 workflows write data/freshpicks_gate_state.json |
| Q5 | (repo) | 2 workflows write genome/active_picks.json |
| Q5 | (repo) | 2 workflows write ml_battleground/retrain_trigger.json |
| Q5 | (repo) | 3 workflows write signal_aggregator/data/master_picks_history.json |
| Q5 | (repo) | 3 workflows write signal_aggregator/data/master_picks_tracker.json |
| Q5 | (repo) | 2 workflows write signals_database.json |
| Q5 | (repo) | 2 workflows write tmp/audit/result.json |
| Q5 | (repo) | 4 workflows write trading_results.json |
| Q5 | (repo) | 2 workflows write tweak_history.json |
| Q5 | (repo) | 2 workflows write validation_results.json |
| Q7 | A/B Analysis + Zero-PnL Audit | gate-shaped step swallows failure: Verify all Tier-2 winners DB vs dashboard PF/WR/n |
| Q7 | A/B Analysis + Zero-PnL Audit | gate-shaped step swallows failure: Run CT=F friction-adjusted ROR MC + DSR gate |
| Q7 | ALPHA ENGINE - Live Autonomous Scanner | gate-shaped step swallows failure: Verify audit sources staleness |
| Q7 | Unified Audit Dashboard | gate-shaped step swallows failure: Run Hyro QuanBridge (refresh regime + ensemble + risk gate) |
<<<<<<< HEAD
<<<<<<< HEAD
=======
| Q7 | Audit Drift Telemetry | gate-shaped step swallows failure: Pending SPA governance check |
| Q7 | Audit Drift Telemetry | gate-shaped step swallows failure: Data source health check (C-008) |
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
| Q7 | Cross-System Signal Aggregator | gate-shaped step swallows failure: Forward-test top picks |
| Q7 | Daily Miracle DayTrades Scan | gate-shaped step swallows failure: Verify miracle dashboard |
| Q7 | Daily Picks Snapshot  Crypto, Forex & Stocks | gate-shaped step swallows failure: Verify crypto picks |
| Q7 | Daily Picks Snapshot  Crypto, Forex & Stocks | gate-shaped step swallows failure: Verify momentum picks |
| Q7 | Daily Picks Snapshot  Crypto, Forex & Stocks | gate-shaped step swallows failure: Verify recent wins |
<<<<<<< HEAD
<<<<<<< HEAD
=======
| Q7 | Daily Stock Data Refresh | gate-shaped step swallows failure: Verify report page loads |
| Q7 | Daily Stock Data Refresh | gate-shaped step swallows failure: Verify cached report data |
| Q7 | DB Freshness Guardian | gate-shaped step swallows failure: Run DB freshness check |
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
| Q7 | DB Sync: findtorontoevents.ca  torontoevent.net | gate-shaped step swallows failure: Verify export script deployed |
| Q7 | Deals & Freebies  Verify & Refresh | gate-shaped step swallows failure: Verify deals API health |
| Q7 | Deals & Freebies  Verify & Refresh | gate-shaped step swallows failure: Verify birthday freebies |
| Q7 | Deals & Freebies  Verify & Refresh | gate-shaped step swallows failure: Verify free today |
| Q7 | Deals & Freebies  Verify & Refresh | gate-shaped step swallows failure: Verify Canadian deals |
| Q7 | Deals & Freebies  Verify & Refresh | gate-shaped step swallows failure: Verify deals page loads |
| Q7 | Deals & Freebies  Verify & Refresh | gate-shaped step swallows failure: Verify search functionality |
| Q7 | Deploy Battleground to FTP | gate-shaped step swallows failure: Verify URLs |
| Q7 | Deploy FindCryptoPairs to FTP | gate-shaped step swallows failure: Verify URLs |
| Q7 | Live Trading Monitor  Auto Refresh | gate-shaped step swallows failure: Check circuit breakers |
| Q7 | Meme Coin Scanner v2  Fixed & Monitored | gate-shaped step swallows failure: Health Check |
| Q7 | Meta-Strategy Permutation Engine | gate-shaped step swallows failure: Run autopoietic health check |
| Q7 | Meta-Strategy Permutation Engine | gate-shaped step swallows failure: Update forward test matches (real price validation) |
| Q7 | Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities | gate-shaped step swallows failure: Step 5: Quality monitor  validate non-crypto pick quality |
| Q7 | Pick Data Quality Gate | gate-shaped step swallows failure: Run pick-data-quality gate |
| Q7 | SEC EDGAR  Insider Trades & 13F Holdings | gate-shaped step swallows failure: Check conviction picks (multi-fund overlap) |
| Q7 | Sports Betting  Odds Refresh & Auto-Settle | gate-shaped step swallows failure: Check active sports |
| Q7 | Sports Betting  Odds Refresh & Auto-Settle | gate-shaped step swallows failure: Credit usage check |
| Q7 | [torontoevent.net] Deploy Live Monitor APIs | gate-shaped step swallows failure: Verify endpoints on torontoevent.net |
| Q7 | [torontoevent.net] Deploy Rise of the Claw | gate-shaped step swallows failure: Verify deployment |
<<<<<<< HEAD
<<<<<<< HEAD
| Q8 | audit3 Health Monitor | 1 job(s) without timeout-minutes |
| Q8 | Deploy BESTIEJOB page | 1 job(s) without timeout-minutes |
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

## Lowest-scoring workflows

| Workflow | Score |
|---|---|
| Deals & Freebies  Verify & Refresh | 0 |
| Daily Picks Snapshot  Crypto, Forex & Stocks | 25 |
<<<<<<< HEAD
| Meta-Strategy Permutation Engine | 40 |
| Cross-System Signal Aggregator | 48 |
| A/B Analysis + Zero-PnL Audit | 50 |
<<<<<<< HEAD
| Sports Betting  Odds Refresh & Auto-Settle | 50 |
| ALPHA ENGINE - Live Autonomous Scanner | 60 |
| Unified Audit Dashboard | 69 |
=======
| Audit Drift Telemetry | 50 |
| Daily Stock Data Refresh | 50 |
| Sports Betting  Odds Refresh & Auto-Settle | 50 |
| Unified Audit Dashboard | 59 |
| ALPHA ENGINE - Live Autonomous Scanner | 60 |
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
| Cross-System Signal Aggregator | 48 |
| A/B Analysis + Zero-PnL Audit | 50 |
| Meta-Strategy Permutation Engine | 50 |
| Sports Betting  Odds Refresh & Auto-Settle | 50 |
| ALPHA ENGINE - Live Autonomous Scanner | 60 |
| Unified Audit Dashboard | 69 |
>>>>>>> origin/main
| Verified pilot daily | 70 |
| Meme Coin Scanner v2  Fixed & Monitored | 72 |
| Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities | 72 |
| [torontoevent.net] Deploy Rise of the Claw | 72 |
| Regime Terminal  HMM Live Scanner | 73 |
<<<<<<< HEAD
<<<<<<< HEAD
| Claude Code Gainer ML Tracker | 75 |
| Daily Miracle DayTrades Scan | 75 |
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f

## Advisory findings (P2)

- Q1 (repo): 5 workflows share cron minute :1
- Q1 (repo): 6 workflows share cron minute :10
- Q1 (repo): 8 workflows share cron minute :11
- Q1 (repo): 6 workflows share cron minute :12
<<<<<<< HEAD
- Q1 (repo): 8 workflows share cron minute :13
=======
- Q1 (repo): 7 workflows share cron minute :13
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
- Q1 (repo): 12 workflows share cron minute :14
- Q1 (repo): 10 workflows share cron minute :15
- Q1 (repo): 4 workflows share cron minute :16
- Q1 (repo): 6 workflows share cron minute :17
- Q1 (repo): 5 workflows share cron minute :18
- Q1 (repo): 6 workflows share cron minute :19
- Q1 (repo): 6 workflows share cron minute :2
- Q1 (repo): 11 workflows share cron minute :20
- Q1 (repo): 2 workflows share cron minute :21
- Q1 (repo): 8 workflows share cron minute :22
<<<<<<< HEAD
- Q1 (repo): 8 workflows share cron minute :23
=======
- Q1 (repo): 7 workflows share cron minute :23
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
- Q1 (repo): 8 workflows share cron minute :24
- Q1 (repo): 8 workflows share cron minute :25
- Q1 (repo): 8 workflows share cron minute :26
- Q1 (repo): 4 workflows share cron minute :27
- Q1 (repo): 4 workflows share cron minute :28
- Q1 (repo): 8 workflows share cron minute :29
- Q1 (repo): 6 workflows share cron minute :3
- Q1 (repo): 4 workflows share cron minute :30
- Q1 (repo): 4 workflows share cron minute :31
- Q1 (repo): 10 workflows share cron minute :32
- Q1 (repo): 9 workflows share cron minute :33
- Q1 (repo): 6 workflows share cron minute :34
- Q1 (repo): 2 workflows share cron minute :34,4
- Q1 (repo): 13 workflows share cron minute :35
- Q1 (repo): 2 workflows share cron minute :36
- Q1 (repo): 5 workflows share cron minute :37
<<<<<<< HEAD
- Q1 (repo): 4 workflows share cron minute :38
=======
- Q1 (repo): 3 workflows share cron minute :38
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
- Q1 (repo): 5 workflows share cron minute :39
- Q1 (repo): 4 workflows share cron minute :4
- Q1 (repo): 10 workflows share cron minute :40
- Q1 (repo): 3 workflows share cron minute :40,10
<<<<<<< HEAD
- Q1 (repo): 17 workflows share cron minute :41
=======
- Q1 (repo): 18 workflows share cron minute :41
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
- Q1 (repo): 6 workflows share cron minute :42
- Q1 (repo): 12 workflows share cron minute :43
=======
| Claude Code Gainer ML Tracker | 75 |
| Daily Miracle DayTrades Scan | 75 |

## Advisory findings (P2)

- Q1 (repo): 13 workflows share cron minute :1
- Q1 (repo): 6 workflows share cron minute :10
- Q1 (repo): 6 workflows share cron minute :11
- Q1 (repo): 5 workflows share cron minute :12
- Q1 (repo): 6 workflows share cron minute :13
- Q1 (repo): 11 workflows share cron minute :14
- Q1 (repo): 8 workflows share cron minute :15
- Q1 (repo): 3 workflows share cron minute :16
- Q1 (repo): 8 workflows share cron minute :17
- Q1 (repo): 4 workflows share cron minute :18
- Q1 (repo): 6 workflows share cron minute :19
- Q1 (repo): 10 workflows share cron minute :2
- Q1 (repo): 8 workflows share cron minute :20
- Q1 (repo): 3 workflows share cron minute :21
- Q1 (repo): 7 workflows share cron minute :22
- Q1 (repo): 6 workflows share cron minute :23
- Q1 (repo): 5 workflows share cron minute :24
- Q1 (repo): 6 workflows share cron minute :25
- Q1 (repo): 5 workflows share cron minute :26
- Q1 (repo): 4 workflows share cron minute :27
- Q1 (repo): 4 workflows share cron minute :28
- Q1 (repo): 9 workflows share cron minute :29
- Q1 (repo): 11 workflows share cron minute :3
- Q1 (repo): 5 workflows share cron minute :30
- Q1 (repo): 4 workflows share cron minute :31
- Q1 (repo): 7 workflows share cron minute :32
- Q1 (repo): 6 workflows share cron minute :33
- Q1 (repo): 7 workflows share cron minute :34
- Q1 (repo): 2 workflows share cron minute :34,4
- Q1 (repo): 13 workflows share cron minute :35
- Q1 (repo): 3 workflows share cron minute :36
- Q1 (repo): 5 workflows share cron minute :37
- Q1 (repo): 4 workflows share cron minute :38
- Q1 (repo): 4 workflows share cron minute :39
- Q1 (repo): 6 workflows share cron minute :4
- Q1 (repo): 9 workflows share cron minute :40
- Q1 (repo): 14 workflows share cron minute :41
- Q1 (repo): 6 workflows share cron minute :42
- Q1 (repo): 12 workflows share cron minute :43
- Q1 (repo): 3 workflows share cron minute :44
>>>>>>> origin/main
