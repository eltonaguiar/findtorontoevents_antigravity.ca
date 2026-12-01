# Outcome resolver: every unresolved crypto pick was recorded as "no price available"

## What was broken

The hourly Outcome Resolver reported

```
Total closed picks:    2230
Unresolved found:      30
Successfully resolved: 0
No price available:    30
```

and the MySQL mirror showed closed picks with zero outcomes (battleground 1450→0,
ml_battleground 627→0), which is why thousands of picks sat unresolved.

Two compounding causes:

1. **The price path had no second source for crypto.** `_fetch_crypto_price` went
   through `api_failover` and returned `None` when the whole chain failed. On a
   GitHub Actions runner every Binance mirror answers HTTP 451 (geo-blocked), so
   the chain fails for *every* pick.
2. **A fetch failure was silently re-labelled as an unpriced asset.** With no
   price, `resolve_single_pick` writes `exit_price = entry`, `pnl_pct = 0.0` and
   `resolved_by = "outcome_resolver_fallback"`. The caller only counts a pick as
   resolved when `pnl_pct != 0` or `resolved_by == "outcome_resolver"`, so the
   fallback is neither an outcome nor a failure — it is dropped, and the report
   shows it as "no price available". The ledger can therefore show
   `Unresolved found: 30 / Successfully resolved: 0` indefinitely.

The unresolved picks were ordinary pairs — `NEARUSDT`, `RENDERUSDT`, `DOTUSDT` —
not delisted or exotic symbols.

## The fix

`_fetch_crypto_price` now falls back to Yahoo (`_yahoo_crypto_symbol` maps
`NEARUSDT → NEAR-USD`, `eth/usdt → ETH-USD`) before returning `None`. Yahoo is a
different provider on a different host and is reachable from the runners. Exchange
quotes still win when they are available; Yahoo is only consulted after the chain
has already failed.

## Verified

- `pytest tests/test_outcome_resolver_crypto_fallback.py` — 4 passed:
  symbol mapping, fallback-on-total-failure, exchange-price precedence, and
  `None` only when both sources fail.
- Local live check: `fetch_price_for_pick({"symbol": "NEARUSDT"})` → 3.307
  (Binance), and `_fetch_yfinance_price("NEAR-USD")` → 3.304 on the same box, so
  the two sources agree to ~10 bps.

## Not claimed

This makes the fetch succeed; it does not make the resolution *correct* for
expired picks, which are still closed at live spot rather than at the close of
their expiry bar. That is a separate, larger change.
