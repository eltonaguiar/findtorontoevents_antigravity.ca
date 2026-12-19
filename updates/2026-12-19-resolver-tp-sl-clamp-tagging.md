# Tag TP/SL rewrites made by the resolver clamp

Date: 2026-12-19
Branch: `fix/tag-clamped-tpsl` (from origin/main `f4c18ccc`)
Scope: resolver bookkeeping only. No TP/SL value, pick or metric changes.

## What was wrong

`universal_pick_resolver.py` rewrites every pick's own TP/SL into TP 2-4% /
SL 1-2.5% before resolution, without leaving any trace. Measured on the
current book (`alpha_engine/data/active_picks.json`, 40 usable rows):

- TP rewritten: **25/40 (62.5%)**, SL rewritten: **18/40 (45%)**, both: 18
- R:R barely moves (mean 1.72 -> 1.81), so the clamp is not "free"
- Affected: 15 EQUITY, 6 CRYPTO, 4 COMMODITY rows

So most recorded outcomes describe levels the strategy never specified, and
nothing in the closed row says so.

## What changed

- The inline clamp block is extracted to `_clamp_tp_sl(pick)` with identical
  band logic (LONG mirrors unchanged).
- When it rewrites a level it records `tp_sl_clamped = True` and keeps the
  strategy's levels under `tp_sl_clamp_original` (`setdefault`, so a second
  pass cannot overwrite the true originals).
- Both resolved-row builders spread `**pick`, so the tags reach
  `universal_resolved_picks.json` without further wiring.

Deliberately NOT changed: whether the clamp should exist at all. That is a
strategy-behaviour decision (owner). This PR only makes the split measurable.

## How it was verified

- `tests/test_resolver_tp_sl_clamp_tag.py` (7 tests): inside-band untouched,
  wide TP, tight SL, SHORT mirror, idempotent second pass, no-op inputs,
  non-numeric levels.
- Related resolver suites: 33 passed.
