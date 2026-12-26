# Overnight Mutations: Binance HTTP 451 on GitHub runners -> data-api.binance.vision + Coinbase fallback

## What was broken

Workflow `Overnight Mutations` (`.github/workflows/overnight-mutations.yml`), run
[51887016019](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/51887016019)
on main `93bd5eb7e1` (2026-12-26 02:56:29Z), failed at `python alpha_engine/run_massive_mutations.py`.

Log evidence:
- `Mirror https://api1..api4.binance.com / https://api.binance.com failed for AVAXUSDT: HTTP Error 451`
  for every symbol (GitHub-hosted runners are US-based; Binance's trading API geo-blocks them).
- `CoinGecko fallback failed for AVAXUSDT: HTTP Error 400: Bad Request` (and 429 on other symbols).
- `All sources failed for AVAXUSDT`, `Data fetched: 0 symbols ready`,
  `[ERROR] No symbol has the 2000-candle tier loaded. Refusing to evolve on empty data (fail closed).`

Root cause: `alpha_engine/run_massive_mutations.py` `fetch_candles()` only tried the five
`api*.binance.com` mirrors (shuffled) and then CoinGecko. It never used
`https://data-api.binance.vision` (already used across the repo, including
`alpha_engine/api_failover.py` and `alpha_engine/config.py`) nor a Coinbase Exchange candles
fallback (already used in `alpha_engine/backfill_ohlcv_features.py` `_fetch_klines_coinbase`).

Also found while fixing: Binance `/api/v3/klines` caps at **1000 rows per request**, so the
2000-candle tier was never actually obtainable with a single `limit=2000` call even when
unblocked; and Coinbase `/products/<id>/candles` caps at **300 rows per request**, so a
naive single Coinbase call would also fall short of the 500/2000 tiers.

## What changed

`alpha_engine/run_massive_mutations.py`:
- `fetch_candles()` source order is now:
  1. `https://data-api.binance.vision` then the existing `api1..api4.binance.com` /
     `api.binance.com` mirrors (`_fetch_binance_klines`, which pages backwards with
     `endTime` to fill up to `limit`, since each call returns at most 1000 rows);
  2. Coinbase Exchange candles (`_fetch_klines_coinbase`, `BTCUSDT -> BTC-USD`, 300-row
     pages walked backwards, rows re-shaped from Coinbase `[time, low, high, open, close, vol]`
     newest-first to oldest-first OHLCV);
  3. CoinGecko `/coins/{id}/ohlc` last (daily OHLC, volume 0).
- Fail-closed behavior kept: if every source fails, `fetch_candles` logs
  `All sources failed for <symbol>`, caches nothing, and returns `[]`; `run_evolution()`
  still refuses to evolve when no symbol has the 2000-candle tier.
- Log lines are concise and name the host/source that answered, e.g.
  `Fetched BTCUSDT: 2000 candles (1h) via https://data-api.binance.vision`.
- Added `--fetch-check` CLI mode (`run_fetch_check`): fetches every tier for `SYMBOLS`
  and prints per-symbol counts, exit 0 only if every symbol has the 2000-candle tier.
  Runs no evolution and writes no results.
- CoinGecko rows are now converted through `_klines_to_candles` (5-column rows default
  volume to 0.0) instead of duplicating the dict construction.

`.github/workflows/overnight-mutations.yml`:
- Added `workflow_dispatch` boolean input `fetch_check` (default `false`): when true the
  run step executes `python alpha_engine/run_massive_mutations.py --fetch-check` and the
  `Commit results` step is skipped. Scheduled runs are unchanged.

`tests/test_run_massive_mutations_fetch.py` (new, 7 tests):
- pins the first request URL (`data-api.binance.vision/api/v3/klines?...`) and candle shape;
- pins backward paging with `endTime` for the 2000 tier (2 x 1000 rows);
- pins full host order `data-api.binance.vision -> api1..api4 -> api.binance.com -> Coinbase`
  when all Binance hosts answer 451, plus Coinbase column mapping and oldest-first sorting;
- pins Coinbase 300-row paging for a 500-candle request;
- pins CoinGecko as last resort after Coinbase with volume 0;
- pins fail-closed `[]` and no cache entry when every source fails;
- pins `run_evolution()` returns None when `fetch_candles` returns nothing.

## Verification

- `python -m pytest -q tests/test_run_massive_mutations_fetch.py` -> **7 passed** (after the fix).
  With the pre-fix `run_massive_mutations.py` restored, 5 of 7 fail
  (`test_first_source_is_binance_vision_and_url_shape`,
  `test_2000_tier_pages_backwards_with_endtime`,
  `test_all_binance_451_then_coinbase_fallback`,
  `test_coinbase_fallback_pages_300_at_a_time`,
  `test_all_sources_fail_returns_empty_and_caches_nothing`), so the tests pin the real bug.
- `python -m pytest -q tests/test_workflow_lint_gate.py` -> **13 passed**.
- `actionlint .github/workflows/overnight-mutations.yml` -> exit 0.
- Local Windows fetch check (`SYMBOLS="BTCUSDT,ETHUSDT,AVAXUSDT" python alpha_engine/run_massive_mutations.py --fetch-check`):
  each of BTCUSDT, ETHUSDT, AVAXUSDT returned `100c=100, 500c=500, 2000c=2000`,
  `FETCH CHECK PASSED`, exit 0, all via `https://data-api.binance.vision`.
- GitHub-hosted runner proof: `workflow_dispatch` of Overnight Mutations on branch
  `eltonaguiar/chore-task-9e1a62d2e21c` with `fetch_check=true` -> run
  [51891714820](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/51891714820)
  on ubuntu-latest, conclusion `success` (1m13s). Log:
  - `Fetched BTCUSDT: 100 candles`, `500 candles`, `2000 candles (1h) via https://data-api.binance.vision`
  - `Fetched SOLUSDT: ... 2000 candles (1h) via https://data-api.binance.vision`
  - `Fetched ETHUSDT: ... 2000 candles (1h) via https://data-api.binance.vision`
  - `Fetched BNBUSDT: ... 2000 candles (1h) via https://data-api.binance.vision`
  - `Fetched DOGEUSDT: ... 2000 candles (1h) via https://data-api.binance.vision`
  - `Fetched AVAXUSDT: ... 2000 candles (1h) via https://data-api.binance.vision`
  - `BTCUSDT: 100c=100, 500c=500, 2000c=2000`
  - `SOLUSDT: 100c=100, 500c=500, 2000c=2000`
  - `ETHUSDT: 100c=100, 500c=500, 2000c=2000`
  - `BNBUSDT: 100c=100, 500c=500, 2000c=2000`
  - `DOGEUSDT: 100c=100, 500c=500, 2000c=2000`
  - `AVAXUSDT: 100c=100, 500c=500, 2000c=2000`
  - `FETCH CHECK PASSED`
  - `Commit results` step was skipped (`if: ${{ !inputs.fetch_check }}`).
