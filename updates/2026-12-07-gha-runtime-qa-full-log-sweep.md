# GHA runtime QA — full-log sweep of 421 workflows, and the four defects it found

**Date:** 2026-12-07
**Scope:** every workflow's *latest run*, full log (not the check conclusion), scheduled workflows called out separately.

## Method

A run that exits 0 is not a clean run. This audit read the complete log of the
latest run of all 421 workflows that have one, and scanned each line for errors,
warnings, swallowed failures, silent no-ops and symbol-lookup defects.

```
# per-workflow latest run (424 workflows, all pages of /actions/workflows)
python3 /tmp/wf_census.py                     # -> /tmp/wf_latest.json  (424 records)

# full log of each latest run, 23 pattern classes, samples retained
python3 /tmp/log_audit.py                     # -> /tmp/log_audit.json   (421 audited)
```

The bundled `tools/gha_latest_run_log_audit.py` was **not** used: it overrides
`run_id` from a single `gh run list --limit 1200` call, so any workflow quieter
than that window silently keeps a run id from its stale
`reports/GHA_PER_WORKFLOW_RUN_MATRIX.json` snapshot (last written 2026-12-03).

## Result summary

| Latest conclusion | Workflows |
|---|---|
| `success` | 409 |
| `failure` | 7 |
| in progress | 5 |
| no run on record | 3 |

Of the 409 green latest runs, **47 contain error-class log lines**. The count
per class (workflows, not lines):

`SWALLOWED 59` · `EMPTY_RESULT 43` · `WARN_ANNOTATION 42` · `SKIPPED_WORK 34` ·
`ERROR_ANNOTATION 16` · `HTTP_4XX 16` · `MODULE_MISSING 13` · `GIT_FATAL 10` ·
`FILE_MISSING 6` · `PY_DEPRECATION 6` · `NAN_INF 5` · `NODE_DEPRECATION 4` ·
`TRACEBACK 4` · `SYMBOL_NO_DATA 2` · `SYMBOL_NOT_FOUND 1` · `HTTP_5XX 1` ·
`TIMEOUT 2`

Only **one** scheduled workflow had a red latest run.

---

## Defect 1 — the one scheduled failure (fixed)

`gha-quality-framework` run `47723805229` failed at step 6,
`Gate on NEW blocking violations (baseline)`:

```
--check (baseline): 1 NEW blocking violation(s) of 91 total
  NEW Q8 hypothesis-registry-guard: 1 job(s) without timeout-minutes
```

`.github/workflows/hypothesis-registry-guard.yml` had no `timeout-minutes` on its
`ids` job, so the repo's own static rule Q8 was violated and the gate refused.

**Resolved upstream:** main already carries `timeout-minutes: 10` on that job
(added 2026-12-05, with the same reasoning), so this audit's local branch was
simply behind main. Nothing to change; the finding is recorded because the
**cron was red**, not because the fix was missing.

While re-checking against current main, a *different* new blocking violation
surfaced, and that one was not yet fixed:

```
--check (baseline): 1 NEW blocking violation(s) of 84 total
  NEW Q7 Unified Audit Dashboard: gate-shaped step swallows failure:
      Run validation gate by asset class (forward-ledger promotion gates → validation_gate_by_class.json)
```

That step is deliberately non-fatal — its own comment says *"a failed gate is a
finding, not a pipeline error, and the board JSON is what the dashboard reads"*
— but its name did not use the framework's sanctioned `TOLERANT_DECL_RE`
declaration, so Q7 read it as a silent swallow. **Fix:** declare it in the name,
`(advisory — …)`. Behaviour is unchanged; the artifact is still consumed by
`/audit/validation_gate.html` (Q6 passes), and failures still emit
`::warning title=validation-gate::`.

**Verified:** `python3 tools/gha_quality_framework.py --check --baseline GHACTIONS_LIVE/gha_quality_baseline.json`
→ `0 NEW blocking violation(s) of 84 total`, exit 0.

---

## Defect 2 — crypto intrabar TP/SL resolution was dead on every runner (fixed)

This is the highest-impact finding, and the run was **green**.

`audit-dashboard.yml` run `47741780111` (success, 18,332 log lines):

```
542 × HTTP Error 451
488 × symbol resolution failed
186 distinct symbols affected
539 × provider=binance:api…
```

HTTP **451 = "Unavailable For Legal Reasons"**: GitHub's hosted runners are
US-region, and Binance geo-blocks all four global hosts there.

The cause is a two-path split in `audit_trail/universal_pick_resolver.py`:

- `_fetch_prices_failover()` (L474) correctly tries
  `api.binance.com → api1 → api2 → api.binance.us → data-api.binance.vision`,
  then **Bybit**, then a CoinGecko backfill. It works — the log says
  `Primary prices from api.binance.us: 629 tickers`.
- `_fetch_binance_klines_ohlcv()` (L841) — the **intrabar** OHLCV path used for
  TP/SL resolution — tried only the four blocked hosts and had no fallback.

So spot prices resolved and intrabar bars did not. Every failure is logged at
`WARNING`, which is why the job stayed green.

**Measured host behaviour from this environment:**

| host | `/api/v3/klines` |
|---|---|
| `api.binance.com` | 200 |
| `api.binance.us` | 200 |
| `data-api.binance.vision` | 200 |
| `api.bybit.com` `/v5/market/kline` | 200 |

**Fix:** add `api.binance.us` and `data-api.binance.vision` to the intrabar host
tuple. Order only affects latency; both were already trusted by the price path.

---

## Defect 3 — `MATIC` resolved to a delisted market frozen at 2025-01-09 (fixed)

`signal-recorder.yml` (green) logged, for all four timeframes:

```
MATICUSDT/1h: Exchange or symbol not found.
MATICUSDT/4h: Exchange or symbol not found.
MATICUSDT/1d: Exchange or symbol not found.
MATICUSDT/1w: Exchange or symbol not found.
```

`coinglass-scanner.yml` (green) logged `No data for MATICUSDT, skipping`.

`tools/symbol_lookup.py` mapped `MATIC → MATICUSDT`. That symbol did not simply
disappear — it answers **HTTP 200 with a stale bar**, which is worse than a 404:

```
MATICUSDT  200  [[1736470800000, ...]]   ← 2025-01-09
POLUSDT    200  [[1796619600000, ...]]   ← 2026-12-07
```

MATIC was renamed to POL (1:1); the old market is a zombie serving a
23-month-old price. Any pick priced through it silently received a frozen
value.

**Fix:** `MATIC`, `MATIC-USD` → `POLUSDT`; added the missing `POL-USD`.
**Verified:** `MATIC -> POLUSDT`, `POL -> POLUSDT`, `MATIC-USD -> POLUSDT`.

---

## Defect 4 — the self-optimizing bot was a 11-second no-op (fixed)

`self_optimizing_trading.yml` run `47748719625`, conclusion **success**, total
runtime **11 seconds**:

```
WARNING - No data for BTC-USD, skipping...
WARNING - No data for ETH-USD, skipping...
WARNING - No data for SOL-USD, skipping...
WARNING - No data for ADA-USD, skipping...
WARNING - No data for DOT-USD, skipping...
```

All five configured symbols produced no data, yet the process exited 0 and
saved `trading_results.json` as if a cycle had run. The job's environment shows
why:

```
COINGECKO_API_KEY:
CRYPTOCOMPARE_API_KEY:
```

Both secrets are empty, so the CoinGecko path (the bot's primary source) gets no
key, marks itself unhealthy, and the CryptoCompare fallback has the same
problem.

**Fix:** count symbols that produced data; when the count is 0, log an explicit
error naming all symbols and the credential cause, and return exit code **1**
from `main()`. A bot that traded nothing can no longer look like a bot that
traded and held.

> Note: this changes the job's conclusion to red on every run until the two
> secrets are set. That is the intended behaviour — the alternative is a green
> job that has done nothing for days.

---

## Other green-but-degraded findings (reported, not changed)

These are real but were left alone because each needs an owner decision, not a
one-line fix:

| Workflow | log evidence | why green |
|---|---|---|
| `master-automation-scheduler.yml` | `No module named 'requests'` → `Error in aggregation` | try/except |
| `forward-signal-scanner.yml` | `[ERROR] Loading UltimateOmniscientStrategy: No module named 'scipy'` | non-fatal load |
| `quan-engine-live.yml` | `No module named 'paper_trading'`, `audit_trail package not available` | caught |
| `audit-dashboard.yml` | `ml_gatekeeper` missing → A/B disabled; `yfinance` missing → DXY gate disabled | `[WARNING]` |
| `ml-battleground-f.yml` | `pymysql` missing → MySQL write path unavailable | caught |
| `cross-aggregator.yml` | 19 × `Could not load …/active_picks.json` (mercury2, battleground, breakout_arena) | `[WARN]` |
| `gha-queue-audit.yml` | 24 × `fatal: unable to access …: 403` on its own report commit | push retried, job still exits 0 |
| `alpha-engine-fast.yml` | `Quote not found for symbol: MEW1-USD`, `POPCAT1-USD` | per-symbol try/except |
| `self_optimizing_trading.yml` | see Defect 4 | fixed below |

`MEW1-USD` / `POPCAT1-USD` are CMC-id-style names hardcoded in
`quan_engine/failover_system.py:729-730` that Yahoo does not serve — the same
"correct-looking but wrong symbol" class as Defect 3. They need a verified
Yahoo-id map, not a guess, so they are reported rather than patched.

---

## Defect 5 — `CI Tests` was red on main for an unrelated artifact pin (fixed)

While validating this branch, `test (3.11)` and `test (3.12)` both failed the
same two tests, deterministically:

```
FAILED tests/test_reports_json_parseable.py::test_parseable_artifact_inventory_is_pinned
  AssertionError: 475 committed `reports/*.json` artifacts, pinned 474
FAILED tests/test_reports_json_parseable.py::test_a_directory_named_like_json_is_not_mistaken_for_an_artifact
  AssertionError: PARSED_ARTIFACT_COUNT (474) does not equal the committed inventory size (475)
```

This is not caused by this branch — the pin is 474 on `main` and the inventory
is 475. The artifact that landed without a bump is
`reports/sign_coherence_2026-12-07.json` (commit `2ba2ea2df8cf`). The pin's own
comment predicts this exactly ("a generated artifact landing alone is exactly how
this went red four times"). This is the **add** case, not the interesting
removal case.

**Fix:** `PARSED_ARTIFACT_COUNT = 475`, with the measurement recorded in the
comment. Both walks now agree and have identical member sets:

```
find reports -maxdepth 1 -type f -name '*.json'   -> 475
git ls-files -- ':(glob)reports/*.json'           -> 475   (sets identical)
```

> Trap recorded for the next reader: `ls reports/*.json | wc -l` returns **478**,
> because `reports/intrabar_replay_mega_mutation_20260605.json` is a **directory**
> and bash expands it. Use the two counts above.

**Verified:** `python3 -m pytest tests/test_reports_json_parseable.py -q` → 7 passed.

---

## New: skipped-run gate

`asterdex-paper-trading` sat **skipped and green** for ~10h on 2026-12-07.
`gha-failure-digest.yml` reports that class but is deliberately a reporter —
its own header says *"This is a REPORTER, not a gate. It exits 0 even when
workflows are failing."* Nothing failed when a workflow skipped.

Added `tools/gha_skipped_latest_gate.py` + `.github/workflows/gha-skipped-run-gate.yml`
(cron `21 */2 * * *`, the least-used minute in this repo — 1 other workflow):

- resolves every active workflow's newest run (paged `runs` newest-first, then
  per-workflow gap fill for quiet workflows, cap 250);
- treats only a **run-level** `skipped` conclusion as a finding (a skipped
  *step* inside a successful run is a different defect);
- ignores non-scheduled workflows, and treats an unresolved workflow as
  *unknown*, never as a pass or a fail;
- `--allow <workflow>.yml` for an intended skip;
- exit **1** on findings, **0** clean, **2** when it cannot evaluate.

**Verified:**
```
# assertion that it actually fails
python3 tools/gha_skipped_latest_gate.py --from-json /tmp/skipfix.json
  -> FAIL — 1 scheduled workflow(s) have a skipped latest run: asterdex-paper-trading.yml
  -> EXIT=1
python3 tools/gha_skipped_latest_gate.py --from-json /tmp/cleanfix.json
  -> PASS
  -> EXIT=0

# live against the API
python3 tools/gha_skipped_latest_gate.py
  scheduled workflows on disk: 335
  with a latest run resolved:  307
  PASS — no scheduled workflow's latest run is `skipped`

# tests
python3 -m pytest tests/test_gha_skipped_latest_gate.py -q   -> 11 passed
actionlint .github/workflows/gha-skipped-run-gate.yml        -> clean
```

### Known limitation

The gap fill is capped and queries `branch=main`, so a workflow whose newest run
is on another branch, or quieter than both the paged window and the lookup cap,
is reported as **not resolved** rather than evaluated. The gate prints that
count on every run instead of folding it into the verdict.

---

## Files changed

| File | Change |
|---|---|
| `.github/workflows/audit-dashboard.yml` | step 292 declared `(advisory — …)` so Q7 stops reading an intentional non-fatal gate as a swallow |
| `audit_trail/universal_pick_resolver.py` | intrabar host list + `binance.us`, `data-api.binance.vision` |
| `tools/symbol_lookup.py` | `MATIC`/`MATIC-USD` → `POLUSDT`, add `POL-USD` |
| `self_optimizing_bot.py` | zero-data cycle logs an error and exits 1 |
| `tests/test_reports_json_parseable.py` | pin 474 → 475 (`reports/sign_coherence_2026-12-07.json`), measurement recorded |
| `tools/gha_skipped_latest_gate.py` | **new** gate |
| `.github/workflows/gha-skipped-run-gate.yml` | **new** workflow |
| `tests/test_gha_skipped_latest_gate.py` | **new** 11 tests |
| `AGENTS.md` | registry rows for the new gate |

## Verification run

```
python3 -m py_compile self_optimizing_bot.py tools/symbol_lookup.py \
    audit_trail/universal_pick_resolver.py                       -> OK
python3 -m pytest tests/test_gha_skipped_latest_gate.py -q        -> 11 passed
python3 tools/gha_quality_framework.py --check --baseline ...     -> 0 NEW of 90
actionlint <both touched workflows>                               -> clean
```
