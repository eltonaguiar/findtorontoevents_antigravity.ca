# live_spike_trading: cross-venue fallback + fail-loud on a dead data layer

Date: 2026-12-10
Issue: #1966 defect classes 2 (silent failure inside a green run) and 7 (Binance HTTP 451 geo-block)

## What was broken

`live_spike_trading` ran to its 14-minute cap and reported success while producing nothing:

```
57x  fapi.binance.com returned HTTP 451 (geo-blocked)
     Exported 0 spike trader picks
rc=124 (timeout cap), run conclusion: success
```

Three compounding causes:

1. `shared/binance_api.py` rotates Binance *mirrors* (api1/api2/api3, data-api.binance.vision,
   api.binance.us) but there is no fallback to a **different exchange**. GitHub-hosted runners
   are US-based, so every Binance mirror can be geo-blocked in the same run.
2. Futures paths (`/fapi/v1/premiumIndex`, `/fapi/v1/fundingRate`) have no non-Binance option at all.
3. `AutonomousSpikeTrader.analyze_asset()` returns silently when a fetch fails, so the loop
   spins for 14 minutes with zero prices and still exits 0.

## What changed

- **`shared/venue_fallback.py` (new)** answers the same questions from Bybit -> OKX -> Coinbase -> Kraken
  and returns **Binance-shaped** payloads, so no caller changes:
  - `spot_ticker()`  -> `{"symbol","lastPrice","openPrice","highPrice","lowPrice","volume","quoteVolume","priceChangePercent"}`
  - `spot_klines()`  -> `[[openTime,"open","high","low","close","volume",...], ...]` (12 fields, oldest first)
  - `futures_premium()` -> `{"markPrice","indexPrice","lastFundingRate"}`
  - `futures_funding()` -> `[{"fundingTime","fundingRate"}, ...]`
  - Returns `None` when every venue fails. Never raises. `VENUE_FALLBACK_TIMEOUT` tunes the per-call timeout.
- **`shared/binance_api.py`** calls the venue fallback only after every Binance endpoint has failed,
  for the paths above. `VENUE_FALLBACK=0` disables it. Unknown paths still return `None` — the fallback
  never invents data for a request it cannot answer (e.g. `/fapi/v1/openInterest`).
- **`live_spike_trader.py`** counts successful and failed fetches per scan. Two full scans with zero
  successful fetches now exit 1 with an explicit message instead of burning the remaining runner time.

## Verification

- `pytest tests/test_venue_fallback.py tests/test_live_spike_fail_loud.py` -> **17 passed** (no network; `_get` stubbed).
- Simulated total geo-block (`_make_request` -> None) end-to-end through `binance_api`:
  ticker 48,233.1 from bybit, 60 klines (last close 59.97), premiumIndex 48,212.72 from bybit,
  5 funding rows — all through the same public helpers the trader calls.
- Fall-through proven by stubbing venues: bybit dead -> okx answers; bybit+okx dead -> coinbase answers.
- Live scan with the real feed: `data_successes=5, data_failures=0` across BTC/ETH/SOL/XRP/DOGE.
- Fail-loud proven: with a dead feed the loop raises `SystemExit(1)` on the second scan
  (`tests/test_live_spike_fail_loud.py`), which turns the workflow job red instead of green.

## Branch-run finding: the log itself was lying

The dispatched branch run (#2405) still showed `rc=124` plus 451 lines and **no trader output at all**.
Cause: `timeout 840 python live_spike_trader.py` runs Python with a pipe, so stdout is block-buffered;
the SIGTERM at the 14-minute cap discards the buffer. That is why the original failure evidence read as
"zero price lines" — part of the defect was measurement, not market data.

- workflow: `python -u live_spike_trader.py` + `PYTHONUNBUFFERED: "1"`, so the per-scan
  `Data: N ok / M failed` line and every fallback warning reach the log as they happen.

## Not covered

- `/fapi/v1/openInterest` has no equivalent on the added venues; callers of that path still get `None`.
- Nothing here re-enables Binance from US runners: when Binance answers, its data is still preferred.
