# GHA: "trained 0 models", a census that published nothing, and a tracker that needed a gitignored cache

Three independent defects, all found by reading raw job logs rather than the
run conclusion. Each is a case where the workflow told the truth and the truth
was useless, or where the workflow reported success and did nothing.

Scope note: `#1464` (12:53Z) and `#1468` (13:25Z) already fixed the actionlint
`env:` parse error, the `reports/*.json` pin (462→464), the
`safe_commit_push.sh $1` unbound-variable crash, the Q8 missing `timeout-minutes`
and the missing `yfinance` for the ML job. Those are **not** touched here and are
verified green post-merge.

---

## 1. Enhanced ML Crypto — "trained 0 models"

**Symptom.** `Enhanced ML Crypto Train & Predict` failed on every scheduled run
(47500291995, 47510539579, 47520860716, 47527125095). The log shows, for every
pair and timeframe:

```
[WARN] Binance geo-blocked, using OKX fallback for BTCUSDT
  [WARN]BTCUSDT/1h: Only 0 samples, skipping
```

then `##[error]trained 0 models — failing critical train path`. The zero-model
guard is correct — it is the input that was broken.

**Root cause A — the OKX fallback can never return more than 300 rows.**
`_fetch_okx_klines` issued a single request with `limit=min(limit, 300)`, and
`_batch_fetch_klines` then asked for `min(total_candles, 300)`. The feature
warm-up consumes ~281 of those rows, so a 300-row frame yields only 19 usable
samples, below the trainer's 200-sample floor. Measured directly:

```
rows=300 -> fully-non-NaN=19      rows=500 -> 219
rows=350 -> fully-non-NaN=69      rows=1000 -> 719
```

So a geo-blocked runner could never train, regardless of data quality.

**Root cause B — one NaN macro scalar erases the whole training set.**
`build_features` broadcasts `fear_greed` and `funding_rate` across every row:

```python
features["funding_rate"] = funding_rate if funding_rate is not None else 0.0
```

`is not None` admits `float("nan")`. A NaN scalar makes the column all-NaN, and
the trainer's `features_df.notna().all(axis=1)` mask then drops **every** row:

```
funding NaN    valid_rows=0   all_NaN_cols=['funding_rate']
fear&greed NaN valid_rows=0   all_NaN_cols=['fear_greed_index']
```

Binance futures is 451-geoblocked on the runner (`fapi.binance.com` fails on
every run), so this path is reachable whenever the OKX funding fallback does not
return a number.

**Change.**
- `data_fetcher.py`: `_fetch_okx_klines` now paginates backwards with the
  exclusive `after` cursor (`history-candles`), deduplicating timestamps and
  stopping on empty, short, or non-advancing pages. Page count is bounded by
  `_OKX_MAX_PAGES` so CI cost cannot run away. `_batch_fetch_klines` passes the
  real requested length instead of clamping to 300. Partially-paged results are
  returned rather than discarded.
- `feature_engine.py`: scalar macro inputs are coerced through `_finite_or`, so
  `None`/NaN/inf degrades one feature instead of erasing the row set.
- `model_trainer.py`: the `Only N samples, skipping` warning now names the
  all-NaN feature columns, so the next occurrence explains itself in the log
  instead of needing a reproduction.

**Verification** (local, Binance forced to return 451 to match the US runner):

```
### 1. OKX pagination under simulated geo-block
  1h: rows= 6000 X= 5719 -> TRAINABLE
  4h: rows= 6000 X= 5719 -> TRAINABLE
  1d: rows= 2000 X= 1719 -> TRAINABLE
### 2. NaN/None macro scalars must not erase the set
  funding NaN  valid_rows= 5719  all_NaN_cols=[]
  fear NaN     valid_rows= 5719  all_NaN_cols=[]
  both None    valid_rows= 5719  all_NaN_cols=[]
  funding inf  valid_rows= 5719  all_NaN_cols=[]
RESULT: PASS
```

`tests/test_crypto_ml_edge_data_fetcher_failover.py`: **7 passed**.

**Not claimed:** that the pipeline trains profitable models, or that the live
workflow is fixed. The next scheduled run is the real proof; this only removes
two deterministic reasons it could not train at all. OKX history is shallower
than Binance's, so a geo-blocked run still trains on less history than a
non-blocked one.

---

## 2. GHA Workflow Census — a green job that published nothing

**Symptom.** `reports/gha_workflow_census.json` **did not exist on `main` at
all** — `git log origin/main -- reports/gha_workflow_census.json` is empty —
while the 6-hourly workflow reported `success` and printed `census unchanged`.

**Root cause.** The commit guard used `git diff`:

```sh
if git diff --quiet -- reports/gha_workflow_census.json; then
  echo "census unchanged"; exit 0
fi
```

`git diff` does not report **untracked** files. While the artifact had never been
committed, the guard always concluded "unchanged", exited 0, and skipped the
commit — forever. Confirmed directly:

```
$ git ls-files --error-unmatch reports/gha_workflow_census.json
error: pathspec ... did not match any file(s) known to git
$ git diff --quiet -- reports/gha_workflow_census.json; echo $?
0
```

**Change.** Use `git status --porcelain`, which reports untracked and modified
alike, so the first publish actually lands.

**Verification.** Reproduced the `rc=0` on an untracked path above; the
replacement is a pure predicate swap with no other behaviour change.

---

## 3. Forward Benchmark Ledger Refresh — missing gitignored cache

**Symptom.** Run 47501316366 failed with

```
FileNotFoundError: .../data/cache/hub_scan/NVDA_1d.csv
```

raised inside `pandas.read_csv` from `tools/forward_tracker.py:37`.

**Root cause.** `data/cache/` is gitignored (`.gitignore:743`), but ten
`data/cache/hub_scan/*.csv` files were force-added at some point. A CI checkout
therefore has 10 of the ~60 CSVs the tracker's strategy universes need, and the
workflow dies on the first absent symbol. This is a workflow that could never
have passed on a clean runner.

**Change.** `load_daily` populates a missing CSV from Yahoo on demand
(`_yf_ticker` maps `GC_F`→`GC=F`, `VIX`→`^VIX`), writing the existing
`Date,Adj Close,close,high,low,close…` schema so downstream code is unchanged.
`forward-benchmark-ledger.yml` installs `yfinance`. A symbol that still cannot be
loaded fails the run with a message naming the path and the remedy — the universe
is never silently thinned, because replaying a strategy on a subset of its
symbols would quietly change the measurement.

**Verification** (cache directory emptied to mimic CI):

```
empty cache dir: []
NVDA: rows=7011 cols=['open','high','low','close','volume'] last=2026-12-04
GC_F: rows=6592 cols=['open','high','low','close','volume'] last=2026-12-04
VIX:  rows=9303 cols=['open','high','low','close','volume'] last=2026-12-04
```

Yahoo reachability from the runner is already established by the
`build_benchmark_prices.py --refresh` step, which succeeds in the same job before
the tracker runs.

---

## Not fixed here (needs an operator, not code)

- **Refresh Movies Databases (50webs + GoDaddy)** — `SQLSTATE[28000] [1045]
  Access denied for user 'ejaguiar1_tvmoviestrailers'@'localhost'`. The job's own
  error text warns that the row-count oracle ships in a separate deploy step and
  a stale build carries its own MySQL login, so the credential may be fine and
  the deployed build stale. Confirming that needs site/FTP access. Do **not**
  rotate the password on the strength of this log alone.
- **Strategy Exploration (Scheduled)** and **gha-quality-framework** — their last
  red runs predate `#1464`/`#1468`; both causes are fixed on `main` and neither
  has fired since. `gha-quality-framework` was re-dispatched to confirm. The
  phantom per-push `Strategy Exploration` runs cannot recur: they were produced
  by an invalid workflow file, and `actionlint` now parses it clean.
