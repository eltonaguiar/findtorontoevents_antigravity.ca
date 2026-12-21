# 2026-12-21 — Data Pipeline Reliability Test: crypto fetch silently green

## What was broken

`Data Pipeline Reliability Test` (`.github/workflows/data-pipeline-test.yml`, cron `6 */6 * * *`) was **green while its own healthcheck reported the crypto sources as FAIL**. In run `50798924783` (created 2026-12-21 07:18:14 EST, concluded `success` at 11:24:25 EST) the log says:

```
INFO:data_fetcher_enhanced:binance: Success on attempt 1
WARNING:data_fetcher_enhanced:Data stale: 21.4 minutes old
...
WARNING:data_fetcher_enhanced:okx: Attempt 1 failed: unsupported operand type(s) for +: 'NoneType' and 'str'
...
ERROR:data_fetcher_enhanced:All crypto sources failed for BTC/USDT
...
=== DATA SOURCE HEALTH ===
FAIL BTC/USDT: 0 rows
FAIL ETH/USDT: 0 rows
OK EUR/USD: 42 rows
===========================
```

and `data_source_health.json` committed by that run has `BTC/USDT: {"success": false, "rows": 0, "error": "no data"}` and the same for `ETH/USDT`, yet the job concluded `success`.

The same happened on the previous runs: `923b7d032` (tested_at 2026-12-21T08:26:41, BTC/ETH `no data`), `e16532674` (2026-12-20T20:40:55, BTC/ETH `no data`), `ec4bf12c8` (2026-12-20T03:39:44, BTC/ETH `no data`). Only `4fcc6c010` (2026-12-20T08:13:25) had `BTC/USDT` and `ETH/USDT` at 500 rows.

## Root cause (two defects)

1. `data_fetcher_enhanced.py::EnhancedDataFetcher.validate_data_freshness(df, max_age_minutes=15)` compared `datetime.now()` with `df.index[-1]` and rejected anything older than **15 minutes**. ccxt stamps each OHLCV row at the **open** of its candle, so for 1h data the live candle can be up to 59 minutes old: from minute 16 of every hour every exchange (binance, okx, bybit, kucoin) was logged as `Data stale` and discarded. The scheduled run is queued (created at :06, job started 12-22 minutes later), so it nearly always evaluated after minute 15.
   - It also compared a UTC-naive ccxt timestamp against the machine's **local** `datetime.now()`, which is wrong by the UTC offset on any non-UTC machine.
2. `tools/data_pipeline_healthcheck.py` exited `0` when **any** source succeeded (`ok_any = any(...)`). `EUR/USD` succeeds via the Frankfurter daily fallback, so the run was green even when both crypto sources returned 0 rows and the alert step never ran.

The `okx` error `unsupported operand type(s) for +: 'NoneType' and 'str'` comes from ccxt itself and is not fixed here (binance is the primary and succeeds).

## What changed

- `data_fetcher_enhanced.py`
  - New `EnhancedDataFetcher._interval_minutes(timeframe)` (`'1h' -> 60`, `'4h' -> 240`, `'15m' -> 15`, `'1d' -> 1440`, fallback 60).
  - `validate_data_freshness(df, max_age_minutes=None, interval_minutes=60)`: with `max_age_minutes=None` the accepted age is **interval + 15 minutes grace** (a 1h frame is fresh up to 75 minutes after the last candle opened). An explicit `max_age_minutes` is still the total limit, so existing callers keep their meaning.
  - Naive timestamps are compared against `datetime.now(timezone.utc)`, tz-aware timestamps against `datetime.now(tz)`.
  - `fetch_crypto`, `fetch_forex` and `fetch_equity` pass the timeframe's interval so 15m / 1h / 1d data each get the right limit.
- `tools/data_pipeline_healthcheck.py`: fail closed — the script exits `1` when **any** source fails and prints `FAILED: <symbols>`; the workflow's `Alert on failures` step (`if: failure()`) then opens/comments the `Data Pipeline Failure Detected` issue.
- `tests/test_data_fetcher_enhanced_freshness.py`: 15 tests covering the UTC runner clock, an EST machine, tz-aware indexes, explicit `max_age_minutes`, `_interval_minutes`, and the healthcheck exit code for all-pass / crypto-fail / forex-fail.

## How this was verified

- `pytest tests/test_data_fetcher_enhanced_freshness.py` with the fix: **15 passed** (Python 3.14, pandas 3.1.2, yfinance 1.8.0, ccxt 4.5.38).
- Same tests against the unmodified `origin/main` files: **12 failed, 3 passed** — e.g. `test_live_one_hour_candle_is_fresh_past_minute_15` fails with the old 15-minute limit and `test_healthcheck_fails_when_crypto_fails_even_if_forex_succeeds` fails because the old script exits 0.
- Live run of the patched healthcheck from a scratch dir at 2026-12-21 13:09:17 EST (18:09 UTC): `OK BTC/USDT: 500 rows`, `OK ETH/USDT: 500 rows`, `OK EUR/USD: 42 rows`, exit 0; `data_source_health.json` written with all three `success: true`.

Live proof: the next scheduled run of `Data Pipeline Reliability Test` on `main` should log `OK BTC/USDT` / `OK ETH/USDT` and commit a green `data_source_health.json`; if any source fails, the workflow now fails and the alert step creates/comments the issue.
