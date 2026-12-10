# Duplicate pick `id`s made the audit UI analyse the wrong row

**Date:** 2026-12-10 · Issue #1896 (id half; the `active_raw` half shipped in #1928)

## The defect

The live payload carried 4,434 distinct ids across 4,897 `active_raw` rows — 446 ids duplicated,
463 extra rows. Only 45 were byte-identical, so the rest were *different* rows sharing a key:

```
copy_pm_comtruise::ETHUSDT::2026-12-10_0428
  system copy_trader_polymarket   status OPEN
  system polymarket_whale_tracker status OPEN
```

This is not cosmetic. `audit_dashboard/template.html` renders the Analyze control as
`data-pick-id="${p.id || …}"` and resolves the click with:

```js
window._renderedPicks.find(p => (p.id || p.symbol + '_' + p.source_system) === pickId)
```

`find()` returns the **first** match, so analyzing a duplicated row analysed a different pick —
same id, different system, possibly different symbol.

## Change

`_disambiguate_pick_ids()` in `audit_trail/dashboard_generator.py`, applied to the `active_raw`
pool (and, through the shared dicts, the `active` list) right after `_bound_active_raw()`:

- colliding ids are rewritten to `<id>::<source_system>`
- if two rows from the **same** system still collide, an ordinal is appended (`…#2`)
- the original value is preserved on `id_original`, so nothing is lost
- rows with an already-unique id are untouched — no churn for the 4,434 that were fine

## Verification

Against the **real live payload**, through the shipped functions:

```
rows: 1558   distinct ids: 1558   dupes left: 0
ids rewritten: 787
dupes BEFORE (bounded pool): 463

copy_pm_comtruise::ETHUSDT::2026-12-10_0428::polymarket_signals | polymarket_signals
copy_pm_comtruise::ETHUSDT::2026-12-10_0428::pm_whale_signals    | pm_whale_signals
```

`tests/test_pick_id_disambiguation.py` — **7 tests**: unique ids untouched, cross-system collision
split, same-system collision ordinalled, no row dropped and no field other than `id` changed,
missing-id / non-dict tolerated, empty and `None` inputs, re-run is a no-op for already-split ids.

Full related suite: `test_dashboard_generator.py` + `test_active_raw_bounded.py` +
`test_pick_id_disambiguation.py` → **42 passed**.

## Consumer check done before changing anything

`grep` of `audit_dashboard/template.html` and `dashboard_enhancements.js` for pick-`id` usage found
eight sites: the Analyze button (#18757), the consume/dedupe tracker (#8089, #8123), a heatmap cell
collector (#11852), and DOM element ids (unrelated). Only the `find()`-by-id path assumes
uniqueness; persistence keys (localStorage) tolerate a changed id because they key on the same
string they just wrote.
