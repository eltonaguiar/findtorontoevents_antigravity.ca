# GitHub Actions job tracker — summary

Generated 2026-12-09 01:11 UTC from the API.

- Workflows: **423**
- Runs recorded: **4464**
- Jobs recorded: **5104**
- Jobs with extracted log text: **4108**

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
| `.github/workflows/backfill.yml` | 48062175061 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-alpha-dashboard.yml` | 45865569412 | {"1": 1, "2": 1, "3": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-fc-api-env-godaddy.yml` | 45749865015 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-fc-api-hotfix.yml` | 45749868103 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/deploy-fc-frontend.yml` | 45865586041 | {"1": 1, "2": 1, "3": 0} -> final attempt passed after a retry |
| `.github/workflows/gha-skipped-run-gate.yml` | 48003412645 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/gha-skipped-run-gate.yml` | 48176096395 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/model-picks-emission.yml` | 47729189860 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/qa-market-validation.yml` | 48092037617 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/qa-market-validation.yml` | 48183822901 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/quan-engine-live.yml` | 48091812260 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/quan-engine-live.yml` | 48169142890 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/quan-engine-live.yml` | 48179949229 | {"1": 1, "2": 0} -> final attempt passed after a retry |
| `.github/workflows/real_2hour_challenge.yml` | 45750376573 | {"1": 1, "2": 0} -> final attempt passed after a retry |

## Findings by category

| Category | Severity | Hits | In green runs | Workflows |
|---|---|---|---|---|
| `http_401_403` | high | 208 | 207 | 17 |
| `module_not_found` | high | 193 | 190 | 27 |
| `asset_class_mismatch` | high | 48 | 48 | 2 |
| `symbol_lookup_failed` | high | 3 | 3 | 1 |
| `http_404` | medium | 464 | 454 | 43 |
| `missing_file` | medium | 173 | 165 | 16 |
| `rate_limited` | medium | 134 | 134 | 10 |
| `timeout` | medium | 101 | 70 | 31 |
| `empty_result` | medium | 22 | 22 | 6 |
| `flaky_retry_pass` | medium | 16 | 16 | 10 |

## Findings mined under a superseded workflow file

The workflow's YAML changed after these findings were recorded, so the job
graph that produced the logs is not the one that runs now. A changed file is
re-mined automatically (next collection pass, or `--remine-yaml-changed`);
rows still listed here were not reached by that re-mine.

_None: every stored finding was mined against the current file._

Last workflow-file change detected: 2026-12-08T16:30:39Z.

## Symbol / asset-class mismatch evidence

- `.github/workflows/outcome-resolver.yml`: 2026-12-07T23:54:47.4662342Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-07T23:54:47.4663545Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T23:59:49.1402704Z 2026-12-07T23:59:49 [WARNING] STOCKS#7 mistag override: pick 705 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T23:59:49.1413462Z 2026-12-07T23:59:49 [WARNING] STOCKS#7 mistag override: pick 750 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-07T23:59:49.1425658Z 2026-12-07T23:59:49 [WARNING] STOCKS#7 mistag override: pick 800 symbol=TSLA upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-08T07:54:37.0209037Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-08T07:54:37.0211395Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-08T07:59:49.4292013Z 2026-12-08T07:59:49 [WARNING] STOCKS#7 mistag override: pick 705 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-08T07:59:49.4307243Z 2026-12-08T07:59:49 [WARNING] STOCKS#7 mistag override: pick 750 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-08T07:59:49.4323822Z 2026-12-08T07:59:49 [WARNING] STOCKS#7 mistag override: pick 800 symbol=TSLA upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-08T11:54:13.2047682Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/outcome-resolver.yml`: 2026-12-08T11:54:13.2050277Z [backfill_local_sources] asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX (symbol disproves crypto; see updates/2026-12-06-asset-class-crypto-mistag.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-08T12:00:43.7853479Z 2026-12-08T12:00:43 [WARNING] STOCKS#7 mistag override: pick 705 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-08T12:00:43.7858148Z 2026-12-08T12:00:43 [WARNING] STOCKS#7 mistag override: pick 750 symbol=RIOT upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)
- `.github/workflows/mysql-trading-sync.yml`: 2026-12-08T12:00:43.7865302Z 2026-12-08T12:00:43 [WARNING] STOCKS#7 mistag override: pick 800 symbol=TSLA upstream category=crypto but classifier=equity — overriding to equity (refs: reports/stocks_7_equity_mistag_investigation_2026-05-31.md)

## Symbol lookup failures

- `.github/workflows/signal-recorder.yml`: 2026-12-07T23:38:19.1931811Z   MATICUSDT/1h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T23:38:19.1932372Z   MATICUSDT/4h: Exchange or symbol not found.
- `.github/workflows/signal-recorder.yml`: 2026-12-07T23:38:19.1932887Z   MATICUSDT/1d: Exchange or symbol not found.

## Coverage and limitations

- Workflows retired (file deleted/renamed off the default branch, excluded): **0**
- Workflows disabled on GitHub: **10**
- Workflows known only from the API (no local file, schedule not read): **4**
- Workflows declared in a local file but unknown to GitHub (state NULL, never runs): **0**
- Workflows with no run in the window: **6** (never triggered, or disabled)
- Jobs with **no log retained**: **996** (GitHub expires run logs; a 410 means gone)

A job with no log cannot be cleared: it is *unverified*, not passing. The
`##[notice]`/comment filter drops echoed source lines and pytest skip lines,
which removes the common false positives but also any real failure quoted
inside a comment block.

## Workflows with a non-success latest run

Check each against its previous run before treating it as live: a single
`startup_failure` that the next scheduled run clears is transient GitHub
scheduling, not a repo defect.

- `.github/workflows/ai-tournament-pipeline.yml` (skipped, 2026-12-08T16:06:04Z)
- `.github/workflows/queue-reaper-selftest.yml` (cancelled, 2026-12-08T05:20:53Z)

## Scheduled workflows that are disabled on GitHub

These declare a cron but will never fire until re-enabled. They look
scheduled in a file-only inventory; `state` comes from the API.

| Workflow | Cron | Last run |
|---|---|---|
| `.github/workflows/ai-tournament-pipeline.yml` | `33 12 * * *` | 2026-12-08T16:06:04Z |
