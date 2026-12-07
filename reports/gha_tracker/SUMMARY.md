# GitHub Actions job tracker — summary

Generated 2026-12-07 21:12 UTC from the API.

- Workflows: **415**
- Runs recorded: **1072**
- Jobs recorded: **1191**
- Jobs with extracted log text: **1126**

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
| `.github/workflows/deploy-alpha-dashboard.yml` | 45865569412 | {"1": 1, "2": 1, "3": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-fc-api-env-godaddy.yml` | 45749865015 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-fc-api-hotfix.yml` | 45749868103 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-fc-frontend.yml` | 45865586041 | {"1": 1, "2": 1, "3": 0} -> final attempt passed after a retry |
| `.github/workflows/model-picks-emission.yml` | 47729189860 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/real_2hour_challenge.yml` | 45750376573 | {"1": 1, "2": 0} -> final attempt passed after a retry |

## Findings by category

| Category | Severity | Hits | In green runs | Workflows |
|---|---|---|---|---|
| `module_not_found` | high | 42 | 41 | 15 |
| `http_401_403` | high | 27 | 27 | 10 |
| `asset_class_mismatch` | high | 10 | 10 | 2 |
| `symbol_lookup_failed` | high | 6 | 6 | 1 |
| `http_404` | medium | 43 | 41 | 15 |
| `rate_limited` | medium | 17 | 17 | 6 |
| `missing_file` | medium | 16 | 16 | 6 |
| `timeout` | medium | 7 | 4 | 3 |
| `flaky_retry_pass` | medium | 6 | 6 | 6 |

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

## Symbol lookup failures

- `.github/workflows/signal-recorder.yml`: 2026-12-07T18:39:59.6468595Z   MATICUSDT/1h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T18:39:59.6469773Z   MATICUSDT/4h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T18:39:59.6470567Z   MATICUSDT/1d: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T20:39:45.9972380Z   MATICUSDT/1h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T20:39:45.9972770Z   MATICUSDT/4h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T20:39:45.9973086Z   MATICUSDT/1d: Exchange or symbol not found.

## Coverage and limitations

- Workflows disabled on GitHub: **11**
- Workflows with no run in the window: **3** (never triggered, or disabled)
- Jobs with **no log retained**: **65** (GitHub expires run logs; a 410 means gone)

A job with no log cannot be cleared: it is *unverified*, not passing. The
`##[notice]`/comment filter drops echoed source lines and pytest skip lines,
which removes the common false positives but also any real failure quoted
inside a comment block.

## Workflows with a non-success latest run

Check each against its previous run before treating it as live: a single
`startup_failure` that the next scheduled run clears is transient GitHub
scheduling, not a repo defect.

- `.github/workflows/clear-channel-command.yml` (failure, 2026-11-26T18:26:08Z)
- `.github/workflows/crypto-intraday-sim.yml` (failure, 2026-12-07T20:41:27Z)
- `.github/workflows/hc-parity.yml` (failure, 2026-12-07T15:56:55Z)
