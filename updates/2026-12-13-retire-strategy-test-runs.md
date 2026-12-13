# 2026-12-13 — `strategy_test_runs` is retired, and the scripts now say so

Fixes #2225.

## What was broken

`strategy_test_runs` (in `ejaguiar1_stocks`) has had no live producer since 2026-04-03:
51 rows, all written inside 20 seconds, every one with `symbol IS NULL`. Two scripts in
the repo can write to it and neither is called by any workflow:

- `scripts/sync_backtests_to_mysql.py` — INSERT lists 12 columns, `symbol` is not one of them.
- `scripts/sync_winners_to_mysql.py` — same gap in its `INSERT_TEST_RUN`.

Nothing reads the table any more either: `alpha_engine/validation/hierarchical_sharpe.py`
was rerouted to `at_pick_outcomes` in #2224, so the posteriors are artifact-only rather
than queryable — but from *this* table's point of view, the last consumer is gone.

The tempting fix — add `symbol` to both INSERTs — would be wrong. Both scripts aggregate
walk-forward results per strategy: the rows are summaries over every symbol the strategy
traded, so a single `symbol` value per row would be invented, not derived. A consumer
filtering `symbol IS NOT NULL` would then start passing on fabricated granularity, which
is worse than returning zero rows.

## What changed

Both scripts now **refuse to write `strategy_test_runs` by default** and say why in their
module docstrings:

- `sync_backtests_to_mysql.py` — the walk-forward insert is behind `--legacy-test-runs`.
  The default run builds `strategy_symbol_coverage` only, which is the per-symbol table
  and is the one that can answer "does strategy X have coverage on symbol Y".
- `sync_winners_to_mysql.py` — the `INSERT_TEST_RUN` execute is behind `--legacy-test-runs`.
  `super_strategy_candidates` still syncs, unchanged.

Both docstrings state the retirement date, the row evidence, where per-symbol facts
actually live, and an explicit instruction not to add `symbol` to the INSERT to satisfy a
`symbol IS NOT NULL` filter.

## Verification

- `python -m py_compile` on both files: exit 0.
- Default path is a code change, not a comment: `legacy_test_runs` is false unless the
  flag is passed, and the backtests script prints
  `strategy_test_runs sync skipped (retired; pass --legacy-test-runs to override)`
  in place of the insert.
- No workflow references either script (`git grep -l 'sync_backtests_to_mysql\|sync_winners_to_mysql' -- .github/workflows`
  returns nothing), so no scheduled job changes behaviour.

## What is deliberately not done

The table is **not dropped** and its 51 rows are **not deleted**. Dropping is an owner
decision, and the rows are the only surviving evidence of what the 2026-04-03 run
inserted. If the decision is to retire it permanently, the order is: remove the
`INSERT_TEST_RUN` constant entirely, then drop the table in a migration — not the reverse.
