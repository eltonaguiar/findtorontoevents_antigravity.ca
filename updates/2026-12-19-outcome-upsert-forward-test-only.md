# at_pick_outcomes upsert: persist forward_test_only

**What was broken.** `_write_outcomes_to_mysql` (alpha_engine/outcome_resolver.py)
upserted pick_id, symbol, strategy, asset_class, status, resolution_method, pnl_pct,
resolved_at and resolver_version - but not `forward_test_only`. Producers set the flag
on picks (academic emitter, scrapers, flagship strategies, ...), yet it never reached
the table.

**Evidence (measured 2026-12-19, read-only).** In at_pick_outcomes, of 28,724 resolved
WON/LOST rows with a non-backfill resolver and a real resolved_at, `forward_test_only`
was 0 for every row. The gate that decides money-ready status only counts
forward_test_only resolutions, so no row could ever qualify - the verdict's sleeve
list was empty for structural reasons, not only because of edge.

**What changed.** The upsert now writes `forward_test_only` (1 when the pick has it,
else 0) and refreshes it on duplicate key.

**Verification.** New tests tests/test_outcome_upsert_forward_flag.py (3): written as
1, as 0 for a non-forward pick, as 0 when absent. Before the fix: 3 failed. After:
3 passed.
