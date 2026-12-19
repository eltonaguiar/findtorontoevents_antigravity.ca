# Resolver P0-2: stop pooling approximate resolutions into headline metrics

Date: 2026-12-19
Branch: `fix/resolver-p0-timeexit-and-tags` (from origin/main `cab99cff`)
Scope: audit dashboard metric validity + exclusion attribution. No pick is
created, sized or traded by this change.

## What was broken

`audit_trail/universal_pick_resolver.py` already tags rows it could not
resolve honestly:

- `resolution_method="close_approx"` - a single-snapshot close check, not
  intrabar first-touch. It can book a TP "win" on a pick that actually hit SL
  inside the bar (resolver L107, L1997-2002).
- `_mtm` in {`fallback`, `breakeven_fallback`, `unresolved`} - the exit price
  is a run-wide snapshot or the entry, not the pick's own bar
  (resolver L1393, L1844, L2064).

Nothing consumed the tags. `audit_trail/dashboard_generator.py::
_is_valid_resolved_pick` (the single validity gate behind every WR/PF/PnL
aggregation) pooled them with intrabar rows, so headline performance mixed
measured first-touch outcomes with approximations that skew optimistic on
TP and flat on failed fetches. Independently re-confirmed against fresh
origin/main in the 2026-12-19 audit (P0-2 CONFIRMED: zero `close_approx` /
`_mtm` hits in dashboard_generator.py; no test referenced either tag).

## What changed

1. `audit_trail/dashboard_generator.py`
   - New `_is_approx_resolution(pick)` - True when
     `resolution_method == "close_approx"` (case/space tolerant) or `_mtm`
     is fallback / breakeven_fallback / unresolved.
   - `_is_valid_resolved_pick` now rejects those rows.
   - Escape hatch: `FTE_INCLUDE_APPROX_RESOLVED=1` restores the old pooled
     behaviour for inspection only. Default is exclude.
2. `alpha_engine/resolved_closed_view.py`
   - `default_exclusion_reason` names the cause `approx_resolution` so the
     dropped rows are attributed in the published view instead of landing
     in the `invalid_row` bucket.
3. `audit_trail/excluded_cohorts.py`
   - `_SUMMARY_REASONS` gains `approx_resolution` so the bucket appears in
     `by_reason` even when empty.

Deliberately NOT changed: the TP/SL clamp (audit P0-3) rewrites a pick's own
TP/SL to 2-4% / 1-2.5% before scoring. That is a strategy-behaviour decision,
not a correctness bug, and changing it silently would move every outcome -
it needs an explicit owner decision. P0-1 (TIME_EXIT priced at the first
post-entry bar) was already fixed on main by `98290ec86` between the audit
sha and this branch's base.

## How it was verified

- New `tests/test_dashboard_generator_resolution_tags.py` (13 tests): untagged
  and `intrabar`/`measured` rows stay valid; `close_approx` (incl. case/space
  variant) and each fallback `_mtm` value are rejected; the env flag pools them
  again but does not rescue other defects; the reason classifier and the
  summary bucket are asserted.
- `tests/test_excluded_cohorts_summary.py` reason tuple updated for the new
  bucket.
- Full related suite: 81 passed
  (`test_dashboard_generator_*`, `test_excluded_*`, `test_resolved_closed_view`).

## Expected effect

Headline n drops (only rows that were tagged approximate), WR/PF should move
toward intrabar-only truth. Class cells near the MIN_N=100 floor may lose
money-ready eligibility - that is the honest outcome, not a regression.

## Measured reality on 2026-12-19 (why the effect is 0 today, not negative)

Applying the real predicate to the current snapshots:

- `audit_trail/data/universal_resolved_picks.json` (661 rows, stale since
  March): pooled n=528, WR 0.5568, PF 1.94 - and **0 rows carry any tag**
  (`resolution_method` / `_mtm` absent from every row).
- `audit_trail/data/dashboard_payload.json`: no tagged rows either.
- The dashboard metric path reads no MySQL outcomes table, so
  `at_pick_outcomes.resolution_method` (written by the resolver) is never
  visible to `_is_valid_resolved_pick`.

So today the fix excludes nothing from the JSON-fed metrics. Its value is
closing the write-only gap: the resolver already writes the tags into
`universal_resolved_picks.json` and MySQL, and the moment any consumer ingests
those rows, approximate resolutions can no longer silently pool into WR/PF.
Quantifying the actual inflation requires rows resolved by the current
resolver (post-tag) - re-measure once the ledger is regenerated.
