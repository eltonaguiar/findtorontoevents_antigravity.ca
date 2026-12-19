# 2026-12-19 - Resolver: bound the intrabar replay at the max-hold horizon

## What was broken
`audit_trail/universal_pick_resolver._check_tp_sl_intrabar` filtered bars to those at/after
entry but never to those before expiry. The caller checks TP/SL first and the TIME_EXIT
horizon only afterwards, so a TP (or SL) touched AFTER the pick's max-hold could resolve
the pick as a win (or a loss) even though the position would already have closed at time exit.

## What changed
- Bars are now bounded at `entry_ms + _max_hold_hours_for(pick) * 3_600_000` inside the
  entry-anchored path. The bar straddling the horizon is dropped: an intra-bar hit inside it
  can not be proven to pre-date expiry, and SL-first ordering would otherwise credit a
  post-horizon stop just as happily as a post-horizon target.
- Docstring updated. No flag, no default change: picks that are not yet past their horizon
  see identical bars.

## Verification
`python -m pytest tests/test_resolver_intrabar_accuracy.py tests/test_universal_pick_resolver.py tests/test_resolver_frozen_exit_fix.py -q`
-> 32 passed. Four new tests pin: post-horizon TP does not win, post-horizon SL does not
lose either, an all-post-horizon window still degrades to None (partial-window guard), and
a pre-horizon touch still resolves exactly as before.

## Second fix (same PR): TIME_EXIT priced at the horizon
`_per_pick_price` returns the FIRST bar close at/after entry - right as a close_approx
snapshot, wrong as a time-exit fill (a bar after expiry is a price the position never
could have exited at). It now takes `not_after_ms`: the window is bounded and the LAST
in-window close wins; the TIME_EXIT path passes `pick_dt + max_hold`. Empty window ->
the snapshot, unchanged.

Verification: same command -> 34 passed (2 more tests pin the horizon price, the
post-horizon bar exclusion, and the empty-window fallback).
