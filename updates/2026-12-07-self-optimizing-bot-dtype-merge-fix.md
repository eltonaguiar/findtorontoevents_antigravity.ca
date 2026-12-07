# Self-Optimizing Trading Bot: every cycle failed on a pandas dtype merge

**Date:** 2026-12-07
**File:** `self_optimizing_bot.py` (`FreeDataFetcher._get_coingecko_history`)
**Workflow:** `.github/workflows/self_optimizing_trading.yml` (cron `13 */4 * * *`)

## What was broken

Every scheduled run of the Self-Optimizing Trading Bot ended in `failure`, and the
job had **2 failures in 2 runs** in the last 24 h window — it had never completed a
cycle. The failing step was the bot itself (step 6, `Run Self-Optimizing Trading Bot`),
and every downstream step was skipped, so no results, artifacts or commit were produced.

The run's own summary blamed credentials:

```
ERROR - No market data for any of 5 symbols (BTC-USD, ETH-USD, SOL-USD, ADA-USD, DOT-USD)
        — nothing was evaluated or traded this cycle. Check the data-source credentials.
```

That is not the cause. The real line, repeated once per symbol, was:

```
WARNING - CoinGecko history failed: You are trying to merge on datetime64[ns] and int64
          columns for key 'timestamp'. If you wish to proceed you should use pd.concat
```

`_get_coingecko_history` converted the price timestamps but not the volume timestamps
before merging them:

```python
prices_df['timestamp'] = pd.to_datetime(prices_df['timestamp'], unit='ms')   # datetime64
vol_df = pd.DataFrame(data['total_volumes'], columns=['timestamp', 'volume'])  # int64
prices_df = prices_df.merge(vol_df, on='timestamp', how='left')               # ValueError
```

The exception was caught, the fetcher fell through to CryptoCompare, and that
fallback cannot answer either: `CRYPTOCOMPARE_API_KEY` is not among the repository
secrets, and CryptoCompare now returns **HTTP 401 "API key required"** even for a
keyless request (verified 2026-12-07). So every symbol produced an empty frame and
the bot correctly exited 1.

Blast radius: **active** — 5 of 5 symbols failed, on 100 % of runs. Not latent.

## What changed

1. Convert `vol_df['timestamp']` to `datetime64` before the merge, so the merge is
   `datetime64 - datetime64`. This is the actual defect.
2. Default `volume` to `0.0` when `total_volumes` is absent from the response, so a
   missing optional key reads as "no volume" instead of masquerading as a transport
   failure.
3. `dropna(subset=['open', 'high', 'low', 'close'])` instead of a bare `dropna()`,
   which would also discard every row whenever volume is missing and silently empty
   the frame.

No threshold, symbol list or strategy parameter was changed.

## How it was verified

- `python3 -c "import py_compile; py_compile.compile('self_optimizing_bot.py', doraise=True)"` — OK.
- The dtype mismatch reproduced against the live CoinGecko response:
  `prices dtype: datetime64[us] | volumes dtype: int64` → `ValueError: You are trying
  to merge on datetime64[us] and int64 columns for key 'timestamp'`.
- After the fix, `FreeDataFetcher(Config()).get_klines(sym, days=30)` on all five
  configured symbols, live, 2026-12-07:

```
BTC-USD: rows=31 cols=['timestamp','open','high','low','close','volume'] last_close=47686.17
ETH-USD: rows=31 ... last_close=1486.45
SOL-USD: rows=31 ... last_close=62.15
ADA-USD: rows=31 ... last_close=0.13
DOT-USD: rows=31 ... last_close=0.52
```

301 rows before the fix was 0 rows for every symbol.

## Remaining limitation

The CryptoCompare fallback is still dead without a `CRYPTOCOMPARE_API_KEY` secret
(401 on both keyless and empty-key requests). The bot now works on CoinGecko alone;
restoring a second live source needs the secret, which only the operator can add.
