# http_404 log-noise cluster: fix symbols and dead endpoints at the source

Date: 2026-12-08
Evidence: GHA tracker snapshot (286 `http_404` findings), live probes of
Yahoo Finance, blockchain.info and findtorontoevents.ca from this host.

## What was broken

Most findings were third-party clients logging 404 for a symbol/URL we asked
them to fetch. Live-probed root causes (Yahoo chart API, 2026-12-08):

| asked | result | correct ticker |
|---|---|---|
| `ZW=F-USD`, `USDCHF=X-USD`, `SNDL-USD` | 404 | `ZW=F`, `USDCHF=X`, `SNDL` |
| `XAUUSD`, `XAUUSD=X` | 404 | `GC=F` |
| `FDAX=F` | 404 | `^GDAXI` |
| `DX=F` | 404 | `DX-Y.NYB` |
| `NKLA`, `SQ` | 404 | (delisted) / `XYZ` |
| `POPCAT1-USD`, `HIFI1-USD`, `ZRO1-USD`, `MEW1-USD`, `ZKSYNC-USD` | 404 | none listed on Yahoo |
| `https://blockchain.info/q/hashrate` | 404 | `api.blockchain.info/charts/hash-rate` |
| `https://data-api.binance.vision/fapi/v1/premiumIndex` | 404 | futures API is `fapi.binance.com` only |
| `findstocks/portfolio2/api/consolidated_picks.php` | 404 | `findstocks/alpha/latest_picks.json` (200) |

## Changes

- `forward_trade_executor_v2.py` - `_symbol_to_yf` leaves Yahoo-native symbols
  (`=F`, `=X`, `^...`, `-USD`) alone instead of appending `-USD`.
- `KIMI_RISEOFTHECLAW/multi_source_fetcher.py` - alias `SQ`->`XYZ`, skip
  delisted tickers before yfinance.
- `KIMI_RISEOFTHECLAW/backtest_engine.py` - same filter in the backtest loop.
- `alpha_engine/outcome_resolver.py` - `XAUUSD/XAGUSD/XPTUSD/XPDUSD` normalize to
  `GC=F/SI=F/PL=F/PA=F` and route to the yfinance path.
- `shared/multi_source_fetcher.py` - stale CoinGecko-id remaps dropped; bases
  Yahoo does not list return `None` (no request).
- `cross_aggregation/enhanced_data_feeds.py` - hashrate from the charts API.
- `coinglass_strategies/data_fetcher.py` - removed the `premiumIndex` fallback
  on spot hosts (it can never succeed).
- `.github/workflows/kimi-goldmine-collector.yml` - stock picks from the live
  `latest_picks.json`; PHP accepts the bare list shape.
- `.github/workflows/forex-agent.yml` - `DX=F` -> `DX-Y.NYB`.
- `copy_trader_intel/multi_asset_copytrader_scraper.py` - `DAX` -> `^GDAXI`.

## Verification

- `python -m py_compile` on all touched Python files: OK.
- `yaml.safe_load` on both touched workflows: OK.
- Helper checks: `_symbol_to_yf("ZW=F") == "ZW=F"`,
  `_normalize_yf_symbol("XAUUSD") == "GC=F"`,
  `_binance_to_yfinance("POPCATUSDT") is None`.

Remaining 404s (TradingView pages, CME month-code contracts, Kalshi ids,
ETF fundamentals, delisted penny tickers) are listed with reasons in
`diag/gha_subtask_http404.md` in the operator workspace.
