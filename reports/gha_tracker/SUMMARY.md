# GitHub Actions job tracker — summary

Generated 2026-12-07 20:04 UTC from the API.

- Workflows: **415**
- Runs recorded: **816**
- Jobs recorded: **884**
- Jobs with extracted log text: **842**

Full data: `reports/gha_tracker/gha_job_tracker.sqlite3`
Logs: `reports/gha_tracker/logs/<run_id>/<job_id>.log.gz`

## Masked failures — green run, failed step

A step failed under `continue-on-error`, so the job and run still say `success`.

_None recorded._

## Findings by category

| Category | Severity | Hits | In green runs | Workflows |
|---|---|---|---|---|
| `module_not_found` | high | 27 | 26 | 14 |
| `http_401_403` | high | 19 | 19 | 9 |
| `asset_class_mismatch` | high | 5 | 5 | 2 |
| `symbol_lookup_failed` | high | 3 | 3 | 1 |
| `http_404` | medium | 27 | 25 | 14 |
| `missing_file` | medium | 14 | 14 | 8 |
| `rate_limited` | medium | 13 | 13 | 7 |
| `timeout` | medium | 3 | 3 | 2 |
| `empty_result` | medium | 1 | 1 | 1 |

## Symbol / asset-class mismatch evidence

- `.github/workflows/outcome-resolver.yml`: 2026-12-07T18:54:26.5149405Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-07T18:54:26.5151399Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T19:00:29.7744829Z 2026-12-07T19:00:29 [WARNING] STOCKS#7 mistag override: pick 705 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T19:00:29.7749683Z 2026-12-07T19:00:29 [WARNING] STOCKS#7 mistag override: pick 750 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T19:00:29.7756191Z 2026-12-07T19:00:29 [WARNING] STOCKS#7 mistag override: pick 800 symbol=TSLA upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)

## Symbol lookup failures

- `.github/workflows/signal-recorder.yml`: 2026-12-07T18:39:59.6468595Z   MATICUSDT/1h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T18:39:59.6469773Z   MATICUSDT/4h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T18:39:59.6470567Z   MATICUSDT/1d: Exchange or symbol not found.

## Coverage and limitations

- Workflows disabled on GitHub: **11**
- Workflows with no run in the window: **3** (never triggered, or disabled)
- Jobs with **no log retained**: **42** (GitHub expires run logs; a 410 means gone)

A job with no log cannot be cleared: it is *unverified*, not passing. The
`##[notice]`/comment filter drops echoed source lines and pytest skip lines,
which removes the common false positives but also any real failure quoted
inside a comment block.

## Workflows with a non-success latest run

Check each against its previous run before treating it as live: a single
`startup_failure` that the next scheduled run clears is transient GitHub
scheduling, not a repo defect.

- `.github/workflows/alpha-gainer-capture.yml` (startup_failure, 2026-12-07T19:23:51Z)
- `.github/workflows/clear-channel-command.yml` (failure, 2026-11-26T18:26:08Z)
- `.github/workflows/cross-aggregator.yml` (startup_failure, 2026-12-07T19:23:34Z)
- `.github/workflows/hc-parity.yml` (failure, 2026-12-07T15:56:55Z)
- `.github/workflows/master-automation-scheduler.yml` (startup_failure, 2026-12-07T19:24:34Z)
- `.github/workflows/momentum-catcher.yml` (startup_failure, 2026-12-07T19:24:28Z)
- `.github/workflows/ops-log-audit.yml` (startup_failure, 2026-12-07T19:14:19Z)
- `.github/workflows/signal-quality-monitor.yml` (startup_failure, 2026-12-07T19:23:46Z)
- `.github/workflows/skyrocket-detector.yml` (startup_failure, 2026-12-07T19:11:51Z)
