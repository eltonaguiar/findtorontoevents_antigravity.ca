# OKX fallback paginated: the real reason enhanced-ml-crypto trained 0 models

**Date:** 2026-12-05
**File:** `ml_crypto_predictor/enhanced_models/data_fetcher.py`
**Tests:** `tests/test_okx_pagination.py` (8, offline)
**Workflow:** `.github/workflows/enhanced-ml-crypto.yml` (cron `38 */2 * * *`)

## Symptom

`Enhanced ML Crypto Train & Predict` failed every scheduled run with

```
##[error]trained 0 models — failing critical train path
```

preceded, for every pair, by

```
[WARN] Binance geo-blocked, using OKX fallback for BTCUSDT
  [WARN]BTCUSDT/1d: Only 0 samples, skipping
```

An earlier change added `yfinance` to the install line to clear
`[external] SPX/VIX fetch failed: No module named 'yfinance'`. A dispatched run
(47527125095) confirmed that error is **gone** — and that the workflow still fails,
one layer further down. yfinance was a real defect but not the fatal one.

## Cause

GitHub runners get **HTTP 451 from Binance** (geo-block), so OKX is the only price
source. `_fetch_okx_klines()` issued exactly one request:

```python
params = {"instId": okx_inst, "bar": okx_interval, "limit": str(min(limit, 300))}
```

`/market/candles` caps at 300 rows and does not paginate, and `_batch_fetch_klines`
additionally capped the call at `min(total_candles, 300)`. The trainer received at most
300 daily bars; after feature engineering (rolling windows up to 252) every pair had
`len(X) == 0`, so the run reported "Only 0 samples" and exited 1. The 300-row ceiling
looked like an OKX limitation but was our own single-request design.

## Fix

- `_fetch_okx_klines()` now pages: first page from `/market/candles` (up to 300 rows),
  then `/market/history-candles` (100 rows/page) walking backward with `after=<oldest
  ts>`, deduplicating by timestamp, hard-stopping after `OKX_MAX_PAGES` (60) or when a
  page brings nothing new (`after` is inclusive at the boundary, so a repeated window
  is a real possibility), then sorting ascending and keeping the most recent `limit`.
- `_batch_fetch_klines()` passes `total_candles` to the fallback instead of
  `min(total_candles, 300)` — the cap would otherwise silently restore the bug.
- A non-zero OKX `code` was previously indistinguishable from "no data" (both arrived
  as `data: []`). It now logs `[WARN] OKX history-candles returned code=… msg=… for
  <inst> <bar>` and returns what it has.

## Verification

```
$ /usr/bin/python3 -m pytest tests/test_okx_pagination.py -q
8 passed in 0.28s
```

The tests cover: paginating past the 300-row page (1000 rows from 1 + 7 pages),
`/market/candles` → `/market/history-candles` hand-off and the `1h`→`1H` bar mapping,
returning exactly the requested count (most recent, not first-seen), stopping when
history is exhausted without spinning to `OKX_MAX_PAGES`, deduplication when `after`
is inclusive, a non-zero `code` being reported rather than swallowed, an unsupported
quote asset making no request at all, and the 451 path asking OKX for the **full**
requested history.

Live read-only smoke (this host, not a runner):

```
rows=1000 unique=True monotonic=True secs=2.4
first: 2024-03-10  last: 2026-12-04
```

## Workflow-level proof (run 47531724282, dispatched on main)

```
completed success
Models trained: 87
A/B winner: A_xgboost
```

The success criterion stated up front was *models trained > 0*, not the absence of the
OKX warning — the run meets it, and no pair reports "Only 0 samples" any more. The 0.12 s
inter-page sleep keeps a 1h/6000-candle request at ~60 calls, well inside OKX's rate
limit.
