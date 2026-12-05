# Per-candidate evaluation — findtorontoevents.ca

Source: `eltonaguiar/findtorontoevents.ca` (HEAD at evaluation time).
Target: `eltonaguiar/findtorontoevents_antigravity.ca` (main, HEAD at evaluation time).

Verdict key: **SKIP-duplicative** = capability already present in target;
**SKIP-unportable** = no portable code exists in source tree.

| # | Source workflow | Source implementation | Verdict | Evidence in target |
|---|-----------------|----------------------|---------|--------------------|
| 1 | `alpha-suite-daily-refresh.yml` | curl → `findstocks/api/{alpha_refresh,alpha_fetch,alpha_engine}.php` | SKIP-duplicative | `alpha-engine-daily-picks.yml`, `alpha-quant-stack.yml`, `alpha-engine-live.yml` workflows; `alpha_engine/macro_data_pipeline.py`, `fundamentals_fetcher.py`, `alpha_engine/factors/` cover macro/fundamentals/factor compute + daily picks |
| 2 | `daily-mutualfund-refresh.yml` | curl → `findmutualfunds/api/{daily_refresh,fetch_nav}.php` | SKIP-duplicative | `alpha_engine/mutual_fund_nav.py` (NAV layer: universe, `fetch_nav`, batch `fetch_navs`, 12h cache) + `alpha_engine/mf_screener.py` + `tests/test_mutual_fund_nav.py`. Source app is site-hosted PHP, not portable into Python monorepo |
| 3 | `forward-test-daily.yml` | `STOCKS/competition/forward_test.py` generate/resolve/status | SKIP-duplicative | `alpha_engine/forward_test.py` (Layer 6 entry point), `live_forward_test.py`, `forward_validator.py`, `forward_observations.py`, `sync_forward_test_picks.py`, `alpha_engine/outcome_resolver.py` |
| 4 | `refresh-stocks-portfolio.yml` | curl → `findstocks/portfolio2/api/*` (import_picks, fetch_prices, fetch_dividends_earnings, track_portfolio, horizon_picks, backtest, whatif, learning, rolling_perf, kelly_sizing, paper_trade, circuit_breaker, consolidated_picks, daytrader_sim, consensus_performance) | SKIP-duplicative | Each orchestrated capability exists in target: price fetch `alpha_engine/equity_price_failover.py` + `crypto_data_failover.py` + `forex_price_failover.py`; dividends/earnings `earnings_calendar_fetcher.py` + `dividend_history_fetcher.py`; portfolio tracking `portfolio_tracker_1x.py`/`20x.py`/`portfolio_manager.py`; backtest `alpha_engine/backtest*`; what-if `consensus_what_if.py`; learning adjust `online_learner.py`/`auto_tuner.py`; Kelly `kelly_position_sizer.py`; paper trading `portfolio_tracker_*`; circuit breakers `circuit_breaker_aggregator.py` + `drawdown_circuit_breaker.py`; consensus `strategy_consensus_matrix.py`; daytrader sim `dashboard_pick_trader.py` |
| 5 | `scraper_cron.yml` | `scripts/yahoo_scraper.py`, `scripts/investing_scraper.py` | SKIP-duplicative | Target `scripts/yahoo_scraper.py` and `scripts/investing_scraper.py` are **byte-identical** (`diff -q` rc=0). Events scraping covered by target `scrape-events.yml` |
| 6 | `send-event-notifications.yml` | curl → `fc/api/send_event_notifications.php` (daily/weekly subscriber event digest) | SKIP-unportable | Backend PHP exists only deployed on findtorontoevents.ca; present in **neither** repo's source tree, so no code to port. Target's notification/DM infrastructure already covered by `favcreators/docs/api/accountability/*` and Discord bots |
| 7 | `send-goal-followups.yml` | curl → `fc/api/accountability/goal_followup.php` | SKIP-duplicative | Accountability/goal-followup system already fully present in target: `favcreators/docs/api/accountability/goal_followup.php`, `goal_followup_optout.php`, `send_reminders.php`, `reminder_settings.php`, `setup_reminder_tables.php`, plus workflow `send-accountability-reminders.yml` hitting the same production endpoint |

## Additional inventory notes

- The source repo's `scripts/` quant library (`commission_eliminator.py`,
  `consensus_engine.py`, `regime_detector.py`, `position_sizer.py`,
  `options_flow.py`, `sec_13f_tracker.py`, `finbert_sentiment.py`, etc.)
  has direct equivalents under the target's `alpha_engine/` stack.
- Source `favcreators/public/api/accountability/*` mirrors the target's
  `favcreators/docs/api/accountability/*` (same feature already ported).
- Remaining source workflows (worldclass-pipeline, sports-betting-refresh,
  smart-money-tracker, goldmine-tracker, sec-edgar-fetch, meme-scanner,
  weekly-stock-simulation, etc.) are quant/scanning pipelines whose target
  equivalents exist across `alpha_engine/`, `scanners/`, and
  `.github/workflows/` (e.g. `worldclass-intelligence.yml`, `smart-money-tracker.yml`,
  `sec-edgar-fetch.yml`, `weekly-stock-simulation.yml`).

## Files added by this PR

- `port_reviews/findtorontoevents-ca/README.md`
- `port_reviews/findtorontoevents-ca/EVALUATION.md`
