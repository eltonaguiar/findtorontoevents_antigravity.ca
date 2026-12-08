# GitHub Actions job tracker — summary

Generated 2026-12-08 12:42 UTC from the API.

- Workflows: **420**
- Runs recorded: **2192**
- Jobs recorded: **2495**
- Jobs with extracted log text: **2302**

Full data: `reports/gha_tracker/gha_job_tracker.sqlite3`
Logs: `reports/gha_tracker/logs/<run_id>/<job_id>.log.gz`

## Masked failures — green run, failed step

A step failed under `continue-on-error`, so the job and run still say `success`.

_None recorded._

## Fail-then-pass (retried to green)

A red run that was re-run until it went green. `filter=all` is required to
see this at all: the jobs API defaults to the latest attempt.

| Workflow | Run | Attempts |
|---|---|---|
| `.github/workflows/backfill.yml` | 48041784494 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/backfill.yml` | 48021599757 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-alpha-dashboard.yml` | 45865569412 | {"1": 1, "2": 1, "3": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-fc-api-env-godaddy.yml` | 45749865015 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-fc-api-hotfix.yml` | 45749868103 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-fc-frontend.yml` | 45865586041 | {"1": 1, "2": 1, "3": 0} -> final attempt passed after a retry |
| `.github/workflows/gha-skipped-run-gate.yml` | 48003412645 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/model-picks-emission.yml` | 47729189860 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/real_2hour_challenge.yml` | 45750376573 | {"1": 1, "2": 0} -> final attempt passed after a retry |

## Findings by category

| Category | Severity | Hits | In green runs | Workflows |
|---|---|---|---|---|
| `module_not_found` | high | 72 | 70 | 12 |
| `http_401_403` | high | 45 | 45 | 7 |
| `asset_class_mismatch` | high | 25 | 25 | 2 |
| `symbol_lookup_failed` | high | 9 | 9 | 1 |
| `http_404` | medium | 103 | 99 | 16 |
| `missing_file` | medium | 53 | 46 | 7 |
| `rate_limited` | medium | 39 | 39 | 6 |
| `flaky_retry_pass` | medium | 9 | 9 | 8 |
| `timeout` | medium | 7 | 4 | 2 |
| `empty_result` | medium | 1 | 1 | 1 |

## Symbol / asset-class mismatch evidence

- `.github/workflows/outcome-resolver.yml`: 2026-12-07T18:54:26.5149405Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-07T18:54:26.5151399Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T19:00:29.7744829Z 2026-12-07T19:00:29 [WARNING] STOCKS#7 mistag override: pick 705 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T19:00:29.7749683Z 2026-12-07T19:00:29 [WARNING] STOCKS#7 mistag override: pick 750 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T19:00:29.7756191Z 2026-12-07T19:00:29 [WARNING] STOCKS#7 mistag override: pick 800 symbol=TSLA upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T21:00:00.6292178Z 2026-12-07T21:00:00 [WARNING] STOCKS#7 mistag override: pick 705 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T21:00:00.6305017Z 2026-12-07T21:00:00 [WARNING] STOCKS#7 mistag override: pick 750 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T21:00:00.6324382Z 2026-12-07T21:00:00 [WARNING] STOCKS#7 mistag override: pick 800 symbol=TSLA upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-07T20:54:30.1937653Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-07T20:54:30.1939717Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T23:59:49.1402704Z 2026-12-07T23:59:49 [WARNING] STOCKS#7 mistag override: pick 705 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T23:59:49.1413462Z 2026-12-07T23:59:49 [WARNING] STOCKS#7 mistag override: pick 750 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T23:59:49.1425658Z 2026-12-07T23:59:49 [WARNING] STOCKS#7 mistag override: pick 800 symbol=TSLA upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-07T23:54:47.4662342Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-07T23:54:47.4663545Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)

## Symbol lookup failures

- `.github/workflows/signal-recorder.yml`: 2026-12-07T18:39:59.6468595Z   MATICUSDT/1h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T18:39:59.6469773Z   MATICUSDT/4h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T18:39:59.6470567Z   MATICUSDT/1d: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T20:39:45.9972380Z   MATICUSDT/1h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T20:39:45.9972770Z   MATICUSDT/4h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T20:39:45.9973086Z   MATICUSDT/1d: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T23:38:19.1931811Z   MATICUSDT/1h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T23:38:19.1932372Z   MATICUSDT/4h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T23:38:19.1932887Z   MATICUSDT/1d: Exchange or symbol not found.

## Coverage and limitations

- Workflows disabled on GitHub: **11**
- Workflows with no run in the window: **4** (never triggered, or disabled)
- Jobs with **no log retained**: **193** (GitHub expires run logs; a 410 means gone)

A job with no log cannot be cleared: it is *unverified*, not passing. The
`##[notice]`/comment filter drops echoed source lines and pytest skip lines,
which removes the common false positives but also any real failure quoted
inside a comment block.

## Workflows with a non-success latest run

Check each against its previous run before treating it as live: a single
`startup_failure` that the next scheduled run clears is transient GitHub
scheduling, not a repo defect.

- `.github/workflows/clear-channel-command.yml` (failure, 2026-11-26T18:26:08Z)
- `.github/workflows/correlation-monitor.yml` (cancelled, 2026-12-08T06:47:46Z)
- `.github/workflows/eq-forward-tracker.yml` (failure, 2026-12-08T05:48:36Z)
- `.github/workflows/etf-forward-tracker.yml` (failure, 2026-12-08T05:44:23Z)
- `.github/workflows/gha-quality-framework.yml` (failure, 2026-12-08T12:22:58Z)
- `.github/workflows/gha-summary-report.yml` (failure, 2026-12-08T06:52:50Z)
- `.github/workflows/money-ready-snapshot.yml` (cancelled, 2026-12-08T06:55:17Z)
- `.github/workflows/queue-reaper-selftest.yml` (cancelled, 2026-12-08T05:20:53Z)
- `.github/workflows/weekly-stock-simulation.yml` (failure, 2026-12-08T06:38:24Z)
