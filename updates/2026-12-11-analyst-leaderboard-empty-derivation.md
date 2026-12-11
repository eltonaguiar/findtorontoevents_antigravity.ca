# 2026-12-11 — analyst_leaderboard.json was structurally empty, not stale (#2118)

## Measured

Run `48788079546` (success) scraped fine — `Reddit total: 10 predictions`,
`Scrape complete: 10 total predictions extracted` — and committed 7 artefacts, yet
`predictions/data/analyst_leaderboard.json` came out as the same 124-byte stub with a
**fresh** `updated_at`. So the file was not stale; its derivation produced zero rows.

Two independent causes, both measured:

1. **Seeding never ran on scheduled runs.** `seed_analysts()` is the only code that sets
   `predictors.is_known_analyst = 1`, and the workflow only calls it when
   `github.event.inputs.mode == 'seed'` (`python run_analyst_scraper.py --seed-only`).
   Cron runs go down the `--validate` path, which never seeded. The run log shows the
   `Seed analysts` step as `skipped`.
2. **`min_picks=1` excluded every seeded analyst.** `export_analyst_json()` called
   `get_analyst_leaderboard(conn)` whose SQL is
   `WHERE is_known_analyst = 1 AND total_predictions >= 1`. Seeded analysts start at
   `total_predictions = 0`, and a Reddit-sourced pick is only counted against an
   `analyst:{handle}` id when the author matches the roster — so with 10 unmatched
   predictions the export was empty by construction.

Proof, locally, before the fix: `python run_analyst_scraper.py --seed-only` printed
`Seeded 51 analysts into database` and the export still reported
`total_analysts 0, rows 0`.

## Changed

- `predictions/run_analyst_scraper.py`: call `seed_analysts()` on every run, not only
  `--seed-only`. It is an idempotent `ON CONFLICT(predictor_id) DO UPDATE` upsert.
- `predictions/db.py`: `export_analyst_json()` passes `min_picks=0`, so the roster is
  exported with its real counts (0/0 where nothing has been attributed) instead of being
  dropped. Rows are not invented: `total_predictions` still comes from the DB.

## Verification

Same local command after the fix:

```
AFTER: total_analysts 51 total_predictions 0 rows 51
sample row: {'predictor_id': 'analyst:woonomic', 'platform': 'twitter',
             'display_name': 'Willy Woo', 'total_predictions': 0, 'wins': 0}
```

124-byte stub -> 51 populated rows. `python -m py_compile` clean on both files.

## Interaction with PR #2144

#2144 (other agent) persists `predictions.db` across runs and adds
`predictions/check_export_stubs.py`, which fails a run when
`analyst_leaderboard.json` has `total_analysts == 0`. That guard cannot pass without
this change: persisting an unseeded DB still exports zero `is_known_analyst` rows.
The two changes are complementary and touch disjoint files.

## Not claimed

`total_predictions` is still 0 until scraped picks are attributed to roster ids. This
fix makes the file honest and non-empty; it does not invent analyst attribution.
