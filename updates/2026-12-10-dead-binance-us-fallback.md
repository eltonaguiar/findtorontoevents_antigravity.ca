# A funding-rate fallback that could never work

**Date:** 2026-12-10 - follow-up to the dead-host sweep in #1950

## Evidence

`copy_trader_intel/enrichment_pipeline.py` fetched funding rates from `fapi.binance.com` and, on
failure, from `fapi.binance.us` as a "Binance mirror fallback".

- `fapi.binance.us` returns **NXDOMAIN** from public resolvers
- `fapi.binance.com` answers normally: `HTTP 200`, real `fundingRate` payload
- Binance's numbered mirrors (`fapi1`..`fapi4.binance.com`) answer **HTTP 202 with an empty body**
  for this endpoint, so they are not drop-in replacements either

The fallback has therefore never served a single rate.

## Change

Removed the dead fallback branch with the reason inline. When the primary fails, `rates['binance']`
is simply absent and funding comes from the other venues in the same function (OKX, Bybit, etc.)
instead of a host that cannot answer.

`py_compile` clean.

## Not changed

- `api.coincap.io` (4 refs, v2 paths): the successor `rest.coincap.io/v3` returns **HTTP 401
  Unauthorized** without an API key, so this is a credential + request-shape migration, not a swap.
- `data.messari.io` (2 refs): NXDOMAIN; Messari restructured their API and v1 is not public anymore.

Both stay open on #1950 rather than being guessed at.
