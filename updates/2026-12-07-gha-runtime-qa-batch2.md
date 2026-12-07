# GHA runtime QA — batch 2: hourly aggregator dead, queue-audit 403, forward scanner blacked out, derivatives client geo-blocked

Date: 2026-12-07
Scope: full-log review of scheduled GitHub Actions workflows. This batch covers the
"green run, broken work" defects the previous sweep listed as *reported-not-fixed*.

Every defect below was found by pulling the **complete** log of the latest run
(`gh run view <id> --log`), not by looking at the conclusion badge. All six runs had
`conclusion: success`.

---

## 1. `master-automation-scheduler` — hourly aggregation never ran

**Run:** `47764890031` (2026-12-07 06:34Z), job `hourly-tasks`, **success**.

**Evidence (real traceback, not a script echo):**

```
File "signal_aggregator/picks_router.py", line 17, in <module>
    import requests
ModuleNotFoundError: No module named 'requests'
Error in aggregation: No module named 'requests'
```

**Cause:** the hourly install step was
`pip install aiohttp aiofiles numpy pandas schedule scikit-learn joblib` — `requests`
was absent, though `picks_router.py` imports it. The aggregation block wraps everything
in `try/except Exception`, printed the error, tried to send a Discord alert through the
*same broken import*, swallowed the secondary exception, and exited 0. So the hourly
job has been a no-op while reporting green.

**Fix (`.github/workflows/master-automation-scheduler.yml`):**
* `requests` added to the hourly install step (and to the daily/weekly installs, which
  import the same modules).
* The aggregation `except` block now calls `sys.exit(1)` after alerting, so a failure
  here turns the job red instead of silently passing.

---

## 2. `gha-queue-audit` — report never pushed (8 × 403 every run)

**Run:** `47748921478` (2026-12-07 04:23Z), **success**.

**Evidence:**

```
fatal: unable to access 'https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/':
  The requested URL returned error: 403
```
repeated on attempts 1-8, then `ERROR: All 8 push attempts failed` — yet the job exited
successfully, because the retry loop is inside a step whose failure is not propagated.

**Cause:** the workflow declares `permissions: contents: read` but has a
"Commit audit report" step that pushes `reports/gha_queue_audit.json` to `main`.
Read-only token ⇒ guaranteed 403. `reports/gha_queue_audit.json` has therefore never
landed from a scheduled run.

**Fix:**
* `.github/workflows/gha-queue-audit.yml`: `contents: write`.
* `.github/scripts/safe_push.sh`: the fail-fast auth detector matched `HTTP 403` but
  git's real wording is `The requested URL returned error: 403`, so an unauthorised push
  burned all 8 backoff retries (~9 min) instead of aborting immediately. Added
  `requested URL returned error: 40[13]` and `unable to access .*error: 40[13]` to the
  auth pattern, and an explicit hint that a 403 on a valid token means
  `permissions: contents: write`.

**Regex checked both ways** (aborts on real 403/401; still retries on a commit message
mentioning "403" and on transient DNS failures — the original reason bare `403` was
excluded).

---

## 3. `forward-signal-scanner` — geo-blocked Binance ⇒ zero signals, every run

**Run:** `47768223144` (2026-12-07 06:59Z), **success**.

**Evidence:** 30 × `[ERROR] Binance fetch <SYMBOL> 1h: 451 Client Error` for all ten
symbols on all three fetch passes, ending in:

```
SCAN COMPLETE — 0 new signals recorded
```

Also: `[ERROR] Loading UltimateOmniscientStrategy: No module named 'scipy'`.

**Cause:** `incubator/backtest_team/forward_signal_scanner.py` hardcoded
`https://api.binance.com/api/v3/klines`. `api.binance.com` returns HTTP 451
(geo-blocked) from GitHub's US runners, so the scanner had **no market data at all**
and still reported a clean scan.

**Fix:**
* `BINANCE_SPOT_HOSTS = ["https://data-api.binance.vision", "https://api.binance.us",
  "https://api.binance.com"]` plus a `_binance_spot_get()` helper that walks the list.
  `data-api.binance.vision` is Binance's own public market-data CDN and is not
  geo-blocked; the same host list already fixed `audit_trail/universal_pick_resolver.py`.
* `fetch_binance_candles()` and `fetch_current_price()` both use the helper, so the
  intraday price checks used for TP/SL also stop returning `None`.
* `.github/workflows/forward-signal-scanner.yml`: `scipy` added to the install step.

---

## 4. `alpha-engine-fast` — 472 doomed fapi requests per run

**Run:** `47764372926` (2026-12-07 06:31Z), **success**.

**Evidence:** 472 lines of `451 Client Error`, precisely distributed:

| endpoint | count |
|---|---|
| `/fapi/v1/openInterest` | 220 |
| `/futures/data/openInterestHist` | 220 |
| `/fapi/v1/fundingRate` | 16 |
| `/futures/data/globalLongShortAccountRatio` | 16 |

**Cause:** `alpha_engine/coinalyze_client._binance_get()` hardcoded
`https://fapi.binance.com`, had no failover, and had no memory of failure. Every symbol
re-attempted the same geo-blocked host, and every call returned the neutral default
(`oi=0`, `funding=0`, `long_short_ratio=1.0`). Every strategy consuming derivatives
data was silently running on placeholders.

Note this is *not* the same defect the repo already fixed elsewhere: `alpha_engine/api_failover.py`
has a full spot/futures failover chain, but `coinalyze_client.py` never used it.

**Fix (`alpha_engine/coinalyze_client.py`):**
* `_FAPI_GEOBLOCKED` breaker: the first 451 from any fapi mirror stops all further fapi
  calls for the rest of the process (all three mirrors are the same geo-blocked cluster,
  so retrying them per symbol is pure waste).
* Bybit v5 fallback wired into all three getters, returning the same shapes:
  * `get_open_interest` → `/v5/market/open-interest` + `/v5/market/tickers` mark price
    (contracts × mark = USD value), with 24h change from the 1h series.
  * `get_funding_rate` → `/v5/market/funding/history`.
  * `get_long_short_ratio` → `/v5/market/account-ratio` (`buyRatio / sellRatio`).
* Each getter falls back independently, so `get_funding_rate()` is useful even if only
  the OI endpoint failed.

**Measured effect (stubbed HTTP, `tests/test_coinalyze_geoblock_fallback.py`):**
1 fapi request for 4 symbols instead of ~8+, and real values
(`oi=6.0e9`, `oi_change_24h=9.09`, `funding=0.00012`, `long_short_ratio=1.6316`)
instead of defaults.

---

## 5. `ml-battleground-f` — already fixed, no change made

The log contains `No module named 'pymysql'`, but that line is the **workflow's own
comment** (prefixed `#`, echoed by the runner as part of the script). The step actually
runs `pip install -q pymysql` first and the run ends with:

```
[INFO] Battleground_F: 10/10 picks pushed
[INFO] Battleground total: 10/10 picks pushed to audit trail
```

No action taken. Recorded here so a future sweep does not "re-fix" it by grepping the
log for the string.

---

## Verification performed

| check | command | result |
|---|---|---|
| Python syntax | `py_compile` on `coinalyze_client.py`, `forward_signal_scanner.py` | OK |
| Workflow YAML | `yaml.safe_load` on all three edited workflows | OK, job lists intact |
| Shell syntax | `bash -n .github/scripts/safe_push.sh` | OK |
| Workflow lint | `actionlint` on the three workflows | only 2 pre-existing `SC2015` info notes (unrelated `git diff … && … \|\| …` lines) |
| New unit tests | `pytest tests/test_coinalyze_geoblock_fallback.py -q` | 4 passed |
| 403 detector | inline grep matrix over 4 sample messages | aborts on real 403/401, still retries transient errors |

## Reported, not fixed (needs a product decision)

* **`cross-aggregator`: 14/42 systems loaded.** 19 `[WARN] Could not load …` entries.
  Root cause is `.gitignore:326 **/data/active_picks.json`: those systems' pick files are
  never committed, so a CI checkout cannot see them. Un-ignoring them is a data-policy
  change (commits churn per run), so it is left to the owner.
* **`forward-signal-scanner`: 4 strategy files missing** —
  `baby_strategies/vt_adx_rsi2_etf.py`, `vt_adx_rsi2_equity.py`, `vt_stat_arb_gdx_slv.py`,
  `vt_restatement_short.py`. Referenced by the registry, absent from the tree; the
  registry entries should be removed or the files restored. Also 4 `Rehab` strategies
  fail to load with `'NoneType' object has no attribute '__dict__'`.
* **`alpha-engine-fast`: 18 yfinance symbols "delisted"**
  (`S-USD`, `POPCAT1-USD`, `ROBO1-USD`, `THE1-USD`, `MEW1-USD`, …). Several are
  generated `1`-suffixed duplicates that no venue lists; the symbol source needs pruning.
