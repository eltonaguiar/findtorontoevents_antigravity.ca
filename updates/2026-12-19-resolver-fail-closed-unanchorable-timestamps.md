# 2026-12-19: Resolver fail-closed on unanchorable timestamps

## What was broken
In `audit_trail/universal_pick_resolver.py`, when a pick had an empty or unparseable
`timestamp`, `_check_tp_sl_intrabar()` returned `None` without telling the caller why.
The caller then fell through to the close-price approximation (`check_tp_sl`), which
resolved the pick against a live snapshot price even though the pick could not be
anchored in time. For a pick whose entry time is unknown, any "resolution" against
today's price is fabricated: it says nothing about what the price did between entry
and exit, and it happily marks TP wins / SL losses on rows with no time window at all.

The same fallthrough fired when no intrabar bars existed for the symbol: with an
empty `ohlc_bars_cache` entry, the close-approx branch still ran and could resolve
a pick on a single snapshot.

This is the same class of defect the 2026-06-10 Bug 1B review documented (close-only
approximation can mark a TP "win" on a pick that hit SL intrabar), but for the weaker
case where there is no anchor or no bars at all.

## What changed
`_check_tp_sl_intrabar()`:

* when `_parse_ts_ms(pick.get("timestamp"))` is `None`, it now sets
  `pick["_intrabar_no_timestamp"] = True` and
  `pick["_resolution_method"] = "UNRESOLVED_INSUFFICIENT_DATA"` before returning
  `None`, so the caller can distinguish "no hit in a real window" from "no window".

The caller (main loop):

* the `check_tp_sl` fallback now additionally requires `not pick.get("_intrabar_no_timestamp")`
  and a non-empty `intrabar_bars` list. A pick with an empty timestamp, or with no
  intrabar bars at all, is left OPEN (or falls to the time-exit path, which is
  anchored on the parsed timestamp and therefore also refuses an unparseable one)
  instead of being resolved on a blind snapshot.

Legacy behaviour is preserved for every pick that has a parseable timestamp and
bars: the same intrabar replay runs first, and the same close-approx fallback runs
when the intrabar replay found no hit.

## How it was verified
- `python -m pytest tests/test_resolver_intrabar_accuracy.py tests/test_resolver_frozen_exit_fix.py tests/test_universal_pick_resolver.py -v`
  - 30 passed (was 28 before this change; two new tests added):
    - `test_empty_timestamp_fail_closed_no_close_approx` — empty timestamp returns
      `None` and flags `_intrabar_no_timestamp` + `UNRESOLVED_INSUFFICIENT_DATA`.
    - `test_none_timestamp_fail_closed_no_close_approx` — missing timestamp key
      behaves the same.
- The existing 15 intrabar-accuracy tests (including the stale-window and
  partial-API-window cases) all still pass, proving the anchored path is unchanged.

## Context (ledger honesty findings that motivated this)
Inspection of the real ledgers on `E:\findtorontoevents_antigravity.ca` (main):

* `battleground/data/closed_picks.json` (mega_mutation_tournament, 1,419 rows):
  every row has empty `entry_time`/`exit_time`/`timestamp` and no pick id, so no
  row can be anchored to a bar window. Any intrabar claim about this ledger is
  arithmetic-only.
* `battleground/data/luxalgo_closed_picks.json`: fully timestamped with bracket
  geometry (`take_profit`, `stop_loss`), `closed_at`, and unique ids - the
  well-formed contrast.

A JSON-side quarantine sweep for rows like mega_mutation's (empty timestamps,
missing brackets, sign conflicts) is the follow-up; this change is the resolver
half: it stops the resolver from manufacturing outcomes for exactly those rows.
