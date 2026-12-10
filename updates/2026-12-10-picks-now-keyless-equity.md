# picks-now: keyless equity data (CNBC quotes + Nasdaq consensus) replacing Yahoo

Date: 2026-12-10
Issue: #1966 defect class 5 (dead upstream URLs inside a green run)

## What was broken

`Picks NOW Refresh` logs `quoteSummary ... 404` hundreds of times per run. As of
2026-12-10 the endpoint answers **401 Unauthorized** to anonymous callers:

```
https://query2.finance.yahoo.com/v10/finance/quoteSummary/SPY?modules=price
-> {"finance":{"result":null,"error":{"code":"Unauthorized",...}}}
https://query1.finance.yahoo.com/v7/finance/quote?symbols=SPY
-> 401 Unauthorized
```

yfinance's `.info` is built on that endpoint, so `fetch_analyst_info_failover()`
returned `{}` for every equity: `recommendationMean`, `targetMeanPrice`,
`marketCap`, `forwardPE`, `numberOfAnalystOpinions` — the analyst block the
scorer weights — all silently empty. The FMP fallback needs `FMP_API_KEY`, and
without it the block was simply gone. No error, no red run.

## What changed

- **`shared/keyless_equity.py` (new)**, two keyless sources, both verified live:
  - `cnbc_quotes(symbols)` — one request per 40 symbols, ~85 ms for 10. Covers US
    equities, TSX (`.TO`), indices (`.SPX`), mutual funds, crypto (`BTC=`), and
    pre/post-market via `curmktstatus`. Handles `"UNCH"` change values as `None`
    instead of pretending 0.0%, and drops rows whose `code != 0`.
  - `nasdaq_analyst_info(symbol)` — consensus targets (`priceTarget`,
    `highPriceTarget`, `lowPriceTarget`), rating counts (buy/hold/sell), and the
    quote summary (market cap, forward P/E, sector, previous close). ~2–4 s per
    symbol, cached per process, behind a **time budget** (`KEYLESS_EQUITY_BUDGET_S`,
    default 240 s) so a large universe cannot extend the job indefinitely.
  - Fields Yahoo used to supply that Nasdaq does not (pegRatio, returnOnEquity,
    earningsQuarterlyGrowth, dividendYield) are left unset rather than guessed.
  - `recommendationMean` is *derived* from the buy/hold/sell counts as
    `(buy*1 + hold*3 + sell*5)/total` — documented in the module, not presented
    as a reported figure.
- **`tools/picks_now_professional.py`**
  - `fetch_analyst_info_failover()` gains Nasdaq as the last resort after
    yfinance and FMP, returning only when it has a usable field.
  - `fetch_ohlcv_failover()` attaches a CNBC last/prev-close with
    `quote_source="cnbc"` when yfinance returns no `.info`, so the provenance is
    visible instead of empty.
  - The import is guarded: if `shared.keyless_equity` is missing, both helpers
    degrade to `{}` and the screener behaves exactly as before.

## Verification

- `pytest tests/test_keyless_equity.py` -> 9 tests (CNBC batching at 40/request,
  error-row and `UNCH` handling, budget exhaustion, Nasdaq consensus→Yahoo key
  mapping, ratings fallback, cache, and the two wiring tests).
- Combined with the venue-fallback tests: **26 passed**.
- Live check, AAPL 2026-12-10: `recommendationKey=buy mean=2.38 n=29
  target=346.66 marketCap=5,076,062,108,236 sector=Technology previousClose=352.27`.
- Live check, CNBC batch (AAPL, MSFT, SPY, RY.TO, BTC=): all priced, TSX included.
- Wiring proven with yfinance forced to raise and `FMP_API_KEY=""`:
  `fetch_analyst_info_failover("AAPL")` returns `source=nasdaq` — the failure mode
  that produced the silent empty block.
- Crypto/forex symbols still return `{}` and never touch the keyless-equity path.

## Second finding from the branch run: 211 fund 404s and a buffering illusion

The dispatched branch run (#586) reproduced the noise precisely: **211 `quoteSummary` 404s**,
all of the form `No fundamentals data found for symbol: SPY|IVV|VOO|...` — funds have no
fundamentals on Yahoo by design, so every ETF/BOND ticker paid a request to collect an exception.

- `fetch_analyst_info_failover()` and `fetch_ohlcv_failover()` now skip yfinance `.info` for the
  `UNIVERSE["ETF"] + UNIVERSE["BOND"]` symbols, and a circuit breaker stops calling Yahoo after
  15 consecutive `.info` failures (a 401 storm would otherwise cost ~1 s per symbol for nothing).
- Tests: `test_fund_symbols_never_hit_yfinance_info` and
  `test_yfinance_info_breaker_stops_after_repeated_failures` pin both behaviours (11 tests total).

## Not covered

- No full screener run was executed locally: it needs the production DB. The
  workflow dispatch is the integration test.
- Nasdaq covers US listings only; TSX names get CNBC quotes but no analyst block.
