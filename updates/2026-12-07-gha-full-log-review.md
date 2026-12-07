# Full GitHub Actions log review — 415 workflows, 816 runs, 842 job logs

**Date:** 2026-12-07
**Tool:** [`tools/gha_job_tracker.py`](../tools/gha_job_tracker.py)
**Index:** `reports/gha_tracker/gha_job_tracker.sqlite3`
**Logs:** `reports/gha_tracker/logs/<run_id>/<job_id>.log.gz`
**Generated summary:** [`reports/gha_tracker/SUMMARY.md`](../reports/gha_tracker/SUMMARY.md)

## Why a log review and not a badge check

A green check is not evidence. Three failure classes never surface in
`gh run list`:

1. **Masked failures** — a step fails under `continue-on-error: true`; the job
   and the run still report `success`.
2. **Provider/asset-class mismatches** — a stock ticker resolved against a
   crypto API, or vice versa. The run stays green because the strategy layer
   swallows the miss.
3. **Warning rot** — 429s with no retry, missing input files, retired
   endpoints. Each one is individually harmless and collectively hides the next
   real break.

So this pass downloaded the actual log text for **every** run, passing ones
included, and mined it.

## Scope actually covered

| Measure | Value |
|---|---|
| Workflows in repo | 415 |
| Workflows visible via API | 425 |
| Runs recorded (last 2 per workflow) | 816 |
| Jobs recorded | 884 |
| Jobs with extracted log text | **842** (95%) |
| Jobs with no retained log | 42 (GitHub 410-expired) |
| Workflows disabled on GitHub | 11 |

42 jobs could not be cleared. They are **unverified, not passing** — see
"Limitations".

## Masked failures: none fired

`continue-on-error` steps are declared in the YAML and were checked against
every job's step conclusions. **No step failed under `continue-on-error` in any
of the 816 runs.** The masking risk is latent, not active.

## Fail-then-pass: 6 workflows were red, then re-run to green

The jobs API defaults to `filter=latest`, which returns **only the final
attempt**. Every red attempt that was re-run until it went green is therefore
erased from a naive sweep — the workflow reads as permanently healthy. Querying
`/runs/{id}/jobs?filter=all` and grouping by `run_attempt` recovers it:

| Workflow | Failed jobs per attempt |
|---|---|
| `deploy-alpha-dashboard.yml` | 1 → 1 → 0 |
| `deploy-fc-frontend.yml` | 1 → 1 → 0 |
| `deploy-fc-api-env-godaddy.yml` | 1 → 0 |
| `deploy-fc-api-hotfix.yml` | 1 → 0 |
| `model-picks-emission.yml` | 1 → 0 |
| `real_2hour_challenge.yml` | 1 → 0 |

Five of the six are deploys or emission jobs — the class of workflow where a
flake is most expensive, because a re-run that eventually succeeds can publish a
half-built artefact in the attempt that failed. These are recorded as
`flaky_retry_pass`, **not** as success.

Across the whole pass: 15 jobs came from attempt 2 or 3, and 271 rows written
before `filter=all` was adopted were backfilled rather than defaulted to
attempt 1 — writing 1 would assert "never retried" about a run that was
retried.

## Real defects found (all in green runs)

### 1. Stock tickers queried against a crypto API — confirmed

`[RIDER KLINES] CryptoCompare failed for AMD: HTTP Error 401: Unauthorized`

- `.github/workflows/alpha-engine-fast.yml`
- `.github/workflows/alpha-engine-live.yml`
- `.github/workflows/dynamic-alpha-engine.yml`

**AMD is Advanced Micro Devices** — an equity — being asked of CryptoCompare, a
crypto data provider. It fails **401**, so the klines rider silently produces
nothing for any stock symbol it is handed. This is the exact defect class
described as "stocks looked up against a crypto API", and it is active in three
workflows.

### 2. `MATICUSDT` no longer resolves

`.github/workflows/signal-recorder.yml`, three timeframes:

```
MATICUSDT/1h: Exchange or symbol not found.
MATICUSDT/4h: Exchange or symbol not found.
MATICUSDT/1d: Exchange or symbol not found.
```

Polygon migrated MATIC → POL. The recorder keeps requesting the dead symbol,
records nothing, and exits green. Symbol lists need updating (and a
`not found` -> loud failure, since a recorder that records nothing should never
report success).

### 3. Producer still mistags asset class upstream

- `.github/workflows/mysql-trading-sync.yml`:
  `STOCKS#7 mistag override: pick 705 symbol=RIOT upstream category=crypto but classifier=equity`
  — also picks 750 (`RIOT`) and 800 (`TSLA`). Equities arrive labelled `crypto`.
- `.github/workflows/outcome-resolver.yml`:
  `asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX`

The downstream correctors work, which is why the run is green. The **producer
is still wrong**, so every consumer that does not re-classify inherits it. This
is the same class as `updates/2026-12-06-asset-class-crypto-mistag.md`; that fix
covered the resolver, not the producer.

### 4. `fredapi` / `pandas_datareader` are not installed where they are used

```
fredapi failed for DTWEXBGS: No module named 'fredapi'
pandas_datareader failed for DTWEXBGS: No module named 'pandas_datareader'
fredapi failed for DGS10: No module named 'fredapi'
```

`.github/workflows/alpha-engine-fast.yml`, `alpha-engine-live.yml`,
`dynamic-alpha-engine.yml`. **DTWEXBGS** (dollar index) and **DGS10** (10-year
yield) are macro inputs; both silently fall back to nothing in every run. If
those series feed regime or macro filters, the strategies are running without
them and no one is told.

### 5. Exchange/API geo blocks (403)

- `.github/workflows/coinglass-scanner.yml` — `api.bybit.com` `account-ratio`
  and `funding/history` both `403 (no retry)`
- `.github/workflows/baby-strat-forward-paper.yml` — bybit `instruments-info`
  `403 Forbidden`
- `.github/workflows/alpha-engine-fast.yml` — `community-api.coinmetrics.io`
  `403`

Consistent with the earlier OKX/Bybit geoblock work: the runner's egress IP is
refused by these venues. These are not repo bugs, but they mean every
Bybit/CoinMetrics-derived input is **empty** in CI.

### 6. Futures endpoint called on a spot-only host

`.github/workflows/coinglass-scanner.yml`:
`GET https://data-api.binance.vision/fapi/v1/premiumIndex returned 404`

`data-api.binance.vision` serves **spot** market data; `/fapi/` is the futures
API and lives on `fapi.binance.com`. The call can never succeed, so funding /
premium data is silently absent.

### 7. Retired endpoint still polled

`.github/workflows/alpha-engine-live.yml`:
`Failed to fetch https://blockchain.info/q/hashrate: 404`

`blockchain.info/q/*` has been retired. Dead source, green run.

### 8. Trackers run against input files that do not exist in CI

```
[WARN] Could not load strategy_performance.json: [Errno 2] No such file or directory
[WARN] Could not load active_picks.json: [Errno 2] No such file or directory
```

`.github/workflows/audit-impact-tracker.yml`,
`prediction-quality-tracker.yml`, `dashboard-pick-trader.yml`. The tracker step
"passes" while measuring nothing, because the JSON it needs is not produced by
an earlier step or checked out. This is a no-op that looks like a healthy job.

### 9. `hc-parity` is genuinely red (weekly, so red for a week)

Run `47860290193` (2026-12-07 15:56Z):

```
[hc-parity] picks=3500 divergent=1 js=0.15s py=0.01s
##[error]Process completed with exit code 1.
```

One of 3,500 picks evaluates differently in JS than in Python. The previous
weekly run (2026-11-30) passed, so this is a **new** divergence. Because the
cron is weekly it will stay red until Friday unless fixed.

### 10. Rate limits with no retry

- `.github/workflows/coinglass-scanner.yml` — CoinGecko `HTTP 429 (no retry)` ×2
- `.github/workflows/alpha-engine-fast.yml` — Google Trends `HTTP Error 429`
- `.github/workflows/baby-strat-forward-paper.yml` — HuggingFace unauthenticated
  warning (add `HF_TOKEN`)

## Not a defect: the `startup_failure` cluster

Eight workflows showed `startup_failure` between 19:11Z and 19:24Z
(`skyrocket-detector`, `protected-path-guard`, `ops-log-audit`,
`cross-aggregator`, `signal-quality-monitor`, `alpha-gainer-capture`,
`momentum-catcher`, `master-automation-scheduler`). Zero jobs, no lint errors,
and every `uses:` pin is one that hundreds of successful workflows use.

All recovered on the next run — `momentum-catcher` and `cross-aggregator` both
succeeded at 19:46Z, `protected-path-guard` at 19:35Z, `ops-log-audit` at
19:45Z. **Transient GitHub scheduling, not a repo defect.** Recorded here so the
next reviewer does not re-litigate it.

## What this pass did not fix

Everything in the list above is **reported, not repaired** — each needs a
domain decision (which provider should own ACM/RIOT, whether POL replaces MATIC,
whether DTWEXBGS is load-bearing) that a log sweep should not make unilaterally.
The `hc-parity` divergence needs the specific differing pick identified first.

## Limitations

- **42 jobs have no retained log** (GitHub expires them; a `410`). Metadata is
  recorded, the log text is not, so they are unverified.
- The miner drops lines starting with `#` or `>`, and pytest `SKIPPED` lines.
  That removes the dominant false-positive sources (echoed source, skip
  reasons) but would also suppress a real failure quoted inside a comment block.
- Patterns are English/format specific. A provider that fails with a novel
  message shape will be missed.
- Two runs per workflow is a snapshot, not history. A defect present only in
  every fifth run will not be seen.

## Reproduce

```
GH_TOKEN=$(gh auth token) python3 tools/gha_job_tracker.py --runs-per-workflow 2
python3 tools/gha_job_tracker.py --remine      # re-scan stored logs, no API calls
python3 tools/gha_job_tracker.py --report      # rewrite SUMMARY.md

sqlite3 reports/gha_tracker/gha_job_tracker.sqlite3 \
  "select workflow, category, sample from findings where severity='high' order by workflow;"
```
