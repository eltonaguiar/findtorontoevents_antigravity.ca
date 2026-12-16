# 2026-12-16 — unblock_rules: Binance Vision fallback for HTTP 451 (#2394)

## What was broken

Strategy Exploration run 49795144601 (2026-12-16 13:26Z) failed the panel
freshness gate with `CR-08 row_emptied 2026-12-08 -> None (n 21 -> 0)`.

Root cause in the run log:

- `Binance funding refresh` got `HTTP Error 451` for BTCUSDT/ETHUSDT/SOLUSDT
  from `https://fapi.binance.com/fapi/v1/fundingRate` (Binance geo-blocks the
  GitHub runner IP range).
- `tools/unblock_rules.py` `fetch_funding()` and `crypto_klines()` only hit
  `fapi.binance.com` / `api.binance.com`. On failure they wrote `[]` to
  `data/cache/funding/<sym>_funding.json` / `<sym>_8h.json`.
- `r_cr01()` / `r_cr08()` then raised
  `ValueError: Binance funding prints / spot klines unavailable`, both rows
  became `BLOCKED_ON_DATA`, and the hub lost CR-08's 21 closed trades.
- `tools/cron_explore_strategies.py` also overwrote the cache with `[]` when
  the fapi call failed.

## What changed

`tools/unblock_rules.py`

- `fetch_funding()` / `crypto_klines()`: keep an existing non-empty cache
  (size > 2 bytes) and never write an empty list over it.
- When the HTML API returns nothing, fall back to the public
  `https://data.binance.vision/data` monthly archives:
  - funding: `/futures/um/monthly/fundingRate/<SYM>/<SYM>-fundingRate-YYYY-MM.zip`
    (CSV `calc_time,funding_interval_hours,last_funding_rate`, no header in
    older files) mapped to `{"fundingTime", "fundingRate"}`;
  - mark price: `/futures/um/monthly/markPriceKlines/<SYM>/8h/...zip` joined
    on the 8h stamp to fill `markPrice` (r_cr08 needs it);
  - spot klines: `/spot/monthly/klines/<SYM>/8h/...zip`; Vision timestamps
    are microseconds and are converted to milliseconds to match the api rows.
- `VISION_MONTHS = 60` (5 years of monthly files, newest first).

`tools/cron_explore_strategies.py`

- The Binance funding refresh skips a symbol whose cache is non-empty, and
  does not write an empty response over the cache.

`tests/test_unblock_rules_vision_fallback.py` (new)

- 451 on fapi/api -> Vision funding + markPrice rows, Vision klines with ms
  timestamps, and an existing cache is not overwritten by an empty fetch.

## How it was verified

- `python -m py_compile tools/unblock_rules.py tools/cron_explore_strategies.py` — OK.
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_unblock_rules_always_emits_every_rule.py tests/test_unblock_rules_vision_fallback.py -q` — 9 passed.
- Live check from this machine (not the runner): with fapi/api forced to raise
  HTTP 451, `fetch_funding("BTCUSDT")` returned 5,478 prints (3,100 with
  `markPrice`) and `crypto_klines()` returned 5,478 8h bars; `r_cr08()` then
  produced 217 trades instead of raising. `r_cr01()` produced 0 trades on this
  window (no funding > 0.10% for 3 prints in the last 5 years) — it no longer
  raises.
- Not verified on the GitHub runner itself: the next Strategy Exploration run
  (cron `12 */12 * * *`) is the end-to-end check. The Vision archive was
  reachable from this machine (HTTP 200); the runner's reachability of
  `data.binance.vision` is assumed from the same public CDN, not measured.
