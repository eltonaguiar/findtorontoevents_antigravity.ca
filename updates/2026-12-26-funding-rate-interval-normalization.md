# 2026-12-26 - funding_rate_arb: normalize funding rates to 8h before thresholding

## What was broken

`alpha_engine/funding_rate_arb.py` compares Binance `lastFundingRate` against 8h
thresholds (`MIN_FUNDING_THRESHOLD = 0.0005`, `HIGH_FUNDING_THRESHOLD = 0.001`),
computes confidence and annualization (`rate * 3 * 365`) as if every symbol
settled three times a day, and counts `consecutive_extreme_periods` across
settlement periods of different lengths.

Binance USD-M funding intervals are not uniform. `GET fapi/v1/fundingInfo`
(854 listed symbols, measured 2026-12-26): 465 symbols settle every 4h, 385 every
8h, 4 every 1h. A raw 4h rate is half of an 8h rate and a raw 1h rate is an
eighth, so for those symbols the gate was 2x / 8x too strict and the recorded
`funding_rate_8h`, `confidence` and `funding_rate_annualized` were 2x / 8x off.

Direction is unaffected: positive funding -> SHORT, negative -> LONG is correct
(fade the over-leveraged side).

## What changed

`alpha_engine/funding_rate_arb.py`

- `_fetch_funding_intervals(session)` - per-symbol interval from
  `fapi/v1/fundingInfo`; lazy (only when a row has no interval of its own) and
  best-effort (failure -> 8h default, never drops a pick).
- `_interval_from_item(item)` - use an interval the row already carries:
  `fundingIntervalHour` (Bybit rows), `fundingTime`/`nextFundingTime` gap (OKX
  rows). Keeps the fallback paths at zero extra requests.
- `_normalize_to_8h(funding_rate, interval_hours)` - scale to the 8h equivalent
  before the threshold, confidence, history comparison and annualization.
- Picks record `funding_rate_raw` and `funding_interval_hours` alongside
  `funding_rate_8h`; the `reason` and console line show the raw rate with its
  period.

`tests/test_funding_rate_arb.py` - 4 new tests: 4h symbol normalized,
1h symbol whose raw rate is below the 8h threshold still picked, fundingInfo
outage defaults to 8h, Bybit interval used without an extra request.

## How it was verified

- `python -m pytest tests/test_funding_rate_arb.py -q` -> `13 passed` (9
  existing + 4 new). On origin/main the 4 new tests fail (`4 failed, 9 passed`).
- Deterministic before/after on one live premiumIndex + fundingInfo snapshot
  (922 USDT perps): old filter 40 extremes, new filter 69 - 29 symbols enter
  only after normalization, 0 leave. e.g. OUSDT (1h) raw -0.0493%/period ->
  -0.3946%/8h, MOVEUSDT (1h) -0.5074% -> -4.0589%/8h.

## Not changed here (owner decision)

Whether to keep emitting `funding_rate_arb` at all. Live book
(`ejaguiar1_stocks.trading_picks`, 312 rows, 28 open): 246 of 284 closes are
`TIME_EXIT_MAX_HOLD` with `exit_price = entry_price` and `pnl_pct = 0`
(unmeasured breakeven, not a measured flat result); of the 43 measured closes
16 won, net -88.66% (-38.53% without the single BTWUSDT `SL_HIT_RESOLVED`
-50.13% row).
