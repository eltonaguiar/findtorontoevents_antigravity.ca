# NOW scanner printed "ALL SOURCES FAILED" with zero active picks (2026-12-09)

**Run:** `now-scanner.yml` 48411606948 (`scan`), log:

```
  [price] Binance (api.binance.us) OK — 629 tickers
  [price] Sources responding: 1/3 — Binance=629, Bybit=0, CoinGecko=0
  [price] ALL SOURCES FAILED
WARNING: No prices available from any source. Saving duplicate resolutions only.
...
  Active: 0 | Newly closed: 0 | Total closed: 1747
```

## Verdict

Not a real contradiction: `ALL SOURCES FAILED` is a misleading message, not the
sources failing. `fetch_prices_with_confidence` prints it whenever `all_prices`
is empty, and `all_prices` is filled per requested symbol. With `Active: 0` the
symbol list was empty, so Binance's 629 tickers were never looked up. The
`Sources responding: 1/3` line counts each source's total tickers, independently
of the message.

## What changed

`rapid_fire_data/pick_tracker.py`:

- empty symbol list → `[price] no active symbols to price`
- symbols requested but none quoted by any source → `[price] no prices for any
  of N requested symbols`
- the caller's warning now only fires when there are symbols: `WARNING: No
  prices available for active symbols. ...`

No behaviour change: pricing, consensus and TP/SL resolution are untouched; the
same `{}` is returned in every case above.

## Verification

Stubbed sources (Binance returns 1 ticker, Bybit/CoinGecko/Yahoo none):

- `[]` → `no active symbols to price` (previously `ALL SOURCES FAILED`)
- `["NOPEUSDT"]` → `no prices for any of 1 requested symbols`
- `["BTCUSDT"]` → consensus returned normally
