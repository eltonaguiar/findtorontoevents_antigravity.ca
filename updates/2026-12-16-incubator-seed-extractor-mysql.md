# 2026-12-16 — Incubator seed extractor: MySQL fallback query fixed

## What was broken

PR #2445 added a MySQL fallback to `alpha_engine/incubator/seed_extractor.py` so the
incubator pipeline can find seed strategies when the local `alpha.db` is absent (it is
gitignored, so on GitHub Actions it always is). The fallback queried
`at_consensus_picks` for columns `strategy` and `hold_days`.

Neither column exists on the live MySQL DB (`ejaguiar1_stocks`). Checked with
`SHOW COLUMNS FROM at_consensus_picks`:

- `at_consensus_picks` has `consensus_tier`, not `strategy`.
- `at_consensus_picks` has no `hold_days` column.

So the query failed with `(1054, "Unknown column 'strategy' in 'field list'")`,
the `except` swallowed it, and the pipeline would still exit with
"No seed strategies found" — the exact failure #2445 set out to fix.

## What changed

`_extract_from_mysql()` now reads the `at_pick_outcomes` table, which does have
`strategy`, `status` and `pnl_pct`:

- `SELECT strategy, COUNT(*) closed_picks, wins, losses, AVG(pnl_pct), SUM(pnl_pct)
  FROM at_pick_outcomes WHERE status IN ('WON','LOST','EXPIRED') AND strategy <> ''`
- per-strategy PnL fetch also switched to `at_pick_outcomes`.
- `avg_hold_days` is set to `0.0` explicitly (the table has no hold-days column).
- `strategy` stays the column name (the docstring and callers expect it).

## Verification

- `at_pick_outcomes` on the live DB: 66,580 rows, 1,187 distinct strategies.
- The rewritten SQL returns 30 strategies (min 5 closed picks) on the live DB.
- `extract_seeds(top_n=10, min_closed_picks=5)` from the worktree returns a 10-row
  DataFrame with the expected 14 columns and real rows, via the MySQL path.
- `py_compile` passes.

## Related

- PR #2445 (`fix/2394-incubator-mysql`).
- Issue #2394 (incubator pipeline failed: "No seed strategies found").
- `at_pick_outcomes` is the resolved-results table; `at_strategy_stats` stores
  consensus-tier aggregates (strategy values like STRONG/MODERATE), not strategy names.
