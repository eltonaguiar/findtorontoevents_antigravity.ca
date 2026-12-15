# 2026-12-15 — top_edges tag board: dedupe rows by pick identity

## What was broken
`tools/audit_pick_funnel/top_edges.py` counted each closed `trading_picks` row toward every tag cell it matched. Clone rows for the same underlying pick (same symbol, entry time, direction; differing strategy/source) inflated cell `n` and therefore the gate counts (`n_proven`, `n_bonferroni_pass`).

## What changed
- Added `pick_identity(p)` (`symbol` + `created_at` + `direction`) and `_dedupe_by_identity` (lowest `id` kept).
- Extracted cell scoring into `_score_population`; `find_top_edges` now scores both the raw population and the deduped population (separate Bonferroni alpha for each).
- Old fields keep raw semantics; added `n_proven_raw`/`n_proven_dedup`, `n_bonferroni_*_raw/_dedup`, `n_holdout_pass_*`, `n_closed_raw/_dedup`, `n_duplicate_rows_removed`, `n_cells_evaluated_dedup`, `top_edges_proven_dedup`, plus top-level `dedupe_identity_key`.
- Regenerated `audit_dashboard/data/top_edges_per_class.json` and the report markdown with the pipeline invocation.

## Result
- 3,016 closed rows → 2,944 identities; 72 duplicate rows removed (EQUITY 13, CRYPTO 55, FOREX 1, BOND 5).
- `n_proven` unchanged: EQUITY 88 → 88, CRYPTO 8 → 8, FOREX 0 → 0, COMMODITY 0 → 0.
- CRYPTO `n_bonferroni_pass` 9 → 8 (`n_bonferroni_only` 1 → 0); all other gate counts unchanged.

## Verification
- Synthetic smoke test: 75 rows / 25 identities collapsed to 25 with 50 removed.
- Live run exited 0; raw fields diff-checked against HEAD JSON (only EQUITY `n_closed` moved 247→248 from live DB accrual).

See `diag/task_A_result.md`.
