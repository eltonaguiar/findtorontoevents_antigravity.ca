# Data-Feed File Naming Convention

## Standard

All data-feed files under `data/` and `data/cache/` must follow:

```
<source>_<asset>_<frequency>_<format>.<ext>
```

### Examples (current → standardized)

| Current | Standardized | Notes |
|---|---|---|
| `BTCUSDT_3mo_1h.csv` | `binance_btcusdt_1h.csv` | already close |
| `cboe_pc_daily.json` | `cboe_putcall_daily.json` | expand "pc" |
| `data/cache/fred/*` | `fred_<series>_daily.csv` | e.g. fred_dgs10_daily.csv |
| `data/cache/funding/*` | `binance_funding_<symbol>_8h.csv` | |
| `data/cache/futures_roll/*` | `yfinance_futures_roll_<symbol>_daily.csv` | |
| `data/cache/hub_scan/*` | `yfinance_<symbol>_daily.csv` | |
| `data/cache/penny/*` | `yfinance_penny_<symbol>_daily.csv` | |

### Rules

1. **source**: lowercase vendor name (binance, yfinance, fred, cboe, deribit, eia, sec, coingecko)
2. **asset**: ticker or symbol in uppercase (BTCUSDT, SPY, EURUSD, ES=F)
3. **frequency**: 1m, 5m, 15m, 1h, 4h, daily, weekly
4. **format**: csv, json, parquet

### Migration

No bulk rename needed — new files follow the standard. Existing files are grandfathered. The nightly regression suite (`tools/nightly_regression.py`) logs which files are accessed so we can track migration progress.

### Data-Feed Registry

See `DATA_SOURCES.md` for the full registry of which feeds exist, which are cached, and which need acquisition.
