# The unresolved queue could never drain: blacklisted picks were re-queued forever

## What was broken

`Outcome Resolver` ran hourly and reported, every time:

```
Total closed picks:    2232
Unresolved found:      30
Successfully resolved: 0
No price available:    30
```

The same code run locally resolved **73 of 73** with zero price failures, so the
"no price available" label was false. Three separate faults produced it:

1. **The blacklist branch returned a copy.** `resolve_single_pick` tags blacklisted
   strategies `exit_reason=BLACKLISTED` and `pnl_pct=0.0`, but built that on
   `out = dict(pick)` and returned the copy. The caller mutates nothing, the stored
   pick keeps `exit_price == entry` and `pnl_pct == 0.0`, and `is_unresolved`
   re-flags it on the next run. A pick can never leave the queue by this path.
2. **Skips were billed as price failures.** `no_price_available` was computed as
   `unresolved_before - len(resolved)`, and a blacklist skip is in neither set, so
   every skip was reported as a missing price.
3. **The price path had no offline source.** Resolution depended entirely on
   outbound access to Yahoo; when the runner could not reach it, nothing resolved.

The picks in question are `futures_momentum` positions (PL=F, SI=F, HG=F, ZS=F).

## The fix

- The blacklist branch mutates the caller's dict and sets `_resolve_terminal`.
- `is_unresolved` treats `exit_reason=BLACKLISTED` as closed, not pending.
- The report counts `blacklisted_skipped` separately, and `no_price_available` no
  longer absorbs it.
- `_fetch_yfinance_ohlc_window` falls back to the committed bar caches
  (`data/cache/longpanel`, `data/cache/intraday`) when the network yields nothing,
  and `_fetch_yfinance_price` falls back to the last cached close.

## Verified

With every yfinance price forced to `None` (the CI state):

- pass 1: `73` picks tagged `BLACKLISTED`, `0` appended as resolved;
- pass 2: **`0` unresolved**, down from 73;
- cache fallback returns 835/836/834 bars for SI=F/HG=F/ZS=F (PL=F has no cache).

## What this does not do

A blacklisted pick is closed with `pnl_pct = 0.0` on purpose, so it contributes no
win/loss. This drains the queue and stops the metric lying; it does not invent an
outcome for a strategy that was deliberately excluded from the aggregates.
