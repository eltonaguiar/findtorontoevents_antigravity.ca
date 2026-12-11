# 2026-12-11 — spot klines Coinbase fallback

## What was broken
`alpha_engine.config.fetch_binance_json` only ran non-Binance fallbacks when `futures=True`.
Spot `/api/v3/klines` (used by novel/correlation strategies) returned None on GitHub-hosted 451,
so ~27 strategies ran with empty BTC/ETH frames.

`shared.venue_fallback.spot_klines` tried Bybit first; Bybit 403s from the same US runners.

## What changed
- Venue order: Coinbase -> OKX -> Bybit.
- Coinbase klines retry `BTC-USD` if `BTC-USDT` is empty.
- `fetch_binance_json` calls `_spot_klines_fallback` for spot klines/ticker.

## Verified
- This host: Coinbase `BTC-USDT` and `BTC-USD` daily candles HTTP 200.
- Offline tests: `tests/test_venue_fallback_coinbase.py`.
- gx10 not used: Canada may still 451 Binance; Coinbase works on GHA.
