# 2026-12-11 — venue-fallback test still asserted the retired Bybit-first order

## What was broken

PR #2165 changed `shared/venue_fallback.py` to prefer **Coinbase → OKX → Bybit → Kraken**
because Bybit returns 403 and Binance returns 451 from US GitHub runners. It merged at
15:09Z, but `tests/test_venue_fallback.py::test_ticker_prefers_bybit` still asserted the old
preference, so the `test (3.12)` matrix job failed with:

```
AssertionError: assert 'okx' == 'bybit'
```

The behavior change is intended; the test was pinning the retired contract.

## What changed

- `test_ticker_prefers_bybit` → `test_ticker_prefers_coinbase`: with Coinbase, Bybit and OKX
  all answering, Coinbase wins and its `lastPrice` is returned Binance-shaped.
- New `test_ticker_falls_through_to_okx_when_coinbase_dead`: with Bybit and OKX answering and
  Coinbase dead, OKX wins.
- Module docstring records the new chain and why Coinbase leads.

No production code changed — the fallback order is unchanged by this commit.

## Verified

- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_venue_fallback.py tests/test_venue_fallback_coinbase.py -q`
  → **18 passed**.
