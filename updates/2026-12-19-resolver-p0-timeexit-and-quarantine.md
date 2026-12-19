# 2026-12-19: Resolver P0 fixes - TIME_EXIT priced at expiry + non-first-touch quarantine

## What was broken
Two measurement defects confirmed against fresh origin/main by an independent
double-check audit (`child2_resolver_recheck.md`, OpenHands conversation
848570cc6731). Both inflate or distort the WR/PF numbers every strategy verdict
is built on.

**P0-1 - TIME_EXIT priced from the entry-hour bar.**
`universal_pick_resolver._per_pick_price()` returns the FIRST bar at/after the
pick's entry timestamp (it was written for the TP/SL snapshot path, where that
anchor is correct). The TIME_EXIT block reused it, so a pick that expired after
its max hold was priced at the close of the bar around its ENTRY - roughly its
own entry price. Time exits therefore had pnl ~0 by construction and the real
move over the holding window was never recorded.

**P0-2 - close_approx / _mtm rows pooled into WR/PF.**
`dashboard_generator._is_valid_resolved_pick()` admitted rows with
`resolution_method == "close_approx"` (a single-snapshot price check, NOT
intrabar first-touch - it can mark a TP "win" on a pick that hit SL intrabar)
and rows carrying `_mtm` = fallback / breakeven_fallback / unresolved (fabricated
exit prices - e.g. the breakeven stamps written when a price fetch failed).

## What changed
`audit_trail/universal_pick_resolver.py`
* New `_price_at_expiry(pick, norm_sym, ohlc_bars_cache, current_price, max_hold_h)`:
  target = entry + max hold; prefer the LAST bar at/before the expiry (the bar
  containing it), else the FIRST bar after it, else the live snapshot.
* The TIME_EXIT block now calls `_price_at_expiry` instead of `_per_pick_price`.
  Every other caller of `_per_pick_price` is unchanged (legacy behaviour
  preserved byte-identically outside the time-exit path).

`audit_trail/dashboard_generator.py`
* `_is_valid_resolved_pick()` now returns False for
  `resolution_method == "close_approx"` and for
  `_mtm in {fallback, breakeven_fallback, unresolved}`.
  `_mtm == "measured"` and intrabar rows stay valid.

## How it was verified
- New `tests/test_resolver_p0_fixes.py` (7 tests):
  - P0-1: prices at expiry not the entry bar (100/106/120 bars -> 106);
    expiry between bars uses the containing bar (104, never the future 130);
    first bar after expiry when nothing earlier; snapshot fallback without
    bars; unparseable timestamp falls back.
  - P0-2: close_approx rejected, intrabar kept; _mtm fallback /
    breakeven_fallback / unresolved rejected, measured kept.
- `python -m pytest tests/test_resolver_p0_fixes.py tests/test_resolver_intrabar_accuracy.py tests/test_resolver_frozen_exit_fix.py -q` -> 29 passed.
- `python -m pytest tests/test_universal_pick_resolver.py tests/test_universal_pick_resolver_venue_routing.py tests/test_at_raw_picks_open_status_2026_10_18.py tests/test_dashboard_generator.py -q` -> 131 passed.

## Consequence
Historical TIME_EXIT rows resolved by older resolver versions keep their
entry-hour prices (they are already written); this fix applies to every future
resolution run. The quarantine changes aggregate WR/PF immediately, since it
re-filters the existing ledger rows at dashboard build time - expect WR/PF to
move, and that movement is the removal of known-unreal fills, not a strategy
change.
