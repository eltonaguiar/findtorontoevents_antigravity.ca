# 2026-12-23 — `closed_picks.json` lost 1,761 rows in one cycle; `genome-daily-pipeline` cancelled every run at 45 min

Two independent defects found while chasing the remaining red/skipped workflows on
`eltonaguiar/findtorontoevents_antigravity.ca`.

## 1. `alpha_engine/data/closed_picks.json` collapsed 2,246 -> 502 rows (commit `4caf336b3c`, run 50954395287)

### What was broken

`alpha_engine/forward_validator.py::save_closed_picks()` deduplicated closed picks by
pick id like this:

```python
for p in picks:
    pid = p.get("id", "")
    if pid in seen_ids:
        continue
    seen_ids.add(pid)
```

Rows without an `id` all carry `""`, so the second id-less row was treated as a duplicate of
the first. `outcome_resolver.py` merges `rapid_fire_data/closed_picks.json` (step 2b, line 2507)
where every row has **no `id`** (it has `dedup_key`, `opened_at`, `closed_at`, `pnl_pct`, ...) —
1,755 of them. On 2026-12-22 03:35Z run 50954395287 (`ALPHA ENGINE [2026-12-22 03:35 UTC] - 19 active,
502 closed`) `save_closed_picks` printed:

```
[DEDUP] Removed 1772 duplicate closed picks
```

and wrote 474 rows; the retention cap `CLOSED_PICKS_RETENTION = 500` kept the remainder. The
committed file went from 2,246 rows at `fa75c0e600` (01:54Z) to 502 rows at `4caf336b3c` (03:35Z).
`alpha_engine/force_close_breached.py` already used the safe guard (`if pid and pid in seen_ids`).

Consequence: `statistical_validation.yml` (reads `pnl_pct` from this file) dropped from 2,244
signals to 513 and failed with `only 513 signals, need 1000 (pass --min-signals to lower, not
recommended)` on 2026-12-23 (run 51210797917).

### What changed

- `alpha_engine/forward_validator.py::save_closed_picks`: id-less rows are no longer deduped
  against each other (`if pid and pid in seen_ids: continue`, `if pid: seen_ids.add(pid)`).
  Id-less rows are still deduplicated by `emitter_dedup`'s deterministic `dedup_key` earlier in the
  same function.
- `tests/test_code_review_apr22_bugfixes.py`: new test `test_id_less_rows_not_collapsed`
  (3 id-less rapid_fire rows must all survive).

### How it was verified

- The new test **fails without the fix**: `assert 1 == 3` (only 1 of 3 id-less rows kept).
- With the fix: `python -m pytest tests/test_code_review_apr22_bugfixes.py -q` -> 32 passed.
- Replayed the exact 3-row case before/after (reproduced in scratch: 3 id-less rows -> 1 written,
  `[DEDUP] Removed 2 duplicate closed picks`).
- `rapid_fire_data/closed_picks.json` still holds the 1,756 id-less rows, so the next
  `outcome_resolver` run re-merges them and the fixed `save_closed_picks` keeps them.

## 2. `genome-daily-pipeline.yml` cancelled at ~45 min on every run since 2026-12-20

### What was broken

Every run since 2026-12-20 ended `cancelled` with `strategy-permutation` cancelled at the job
`timeout-minutes: 45` inside the step `Update Strategy Registry`
(`python strategy_registry.py --update-performance`). The step before it (`Run DNA Permutations`)
generates **300,146 permutations** from 61 seed strategies (`max-combo-size 4`).
`StrategyRegistry.auto_register_strategies()` opened a new SQLite connection for existence check,
another for the INSERT/UPDATE and another for the permutation per strategy: ~3 connections and
commits per permutation.

Measured on this desktop with the old code: 60 s -> 8,080 permutations (15.5 MB DB),
so ~37 min locally and >45 min on the gx10 runner's disk.

The workflow's three non-FTP jobs (`data-collection`, `strategy-permutation`, `quality-scoring`)
also read `runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}` while the repo variable
`ACTIONS_RUNNER_LABEL` is `gx10`, so they ran on the self-hosted gx10 runner. The last successful
run (`50050364778`, 2026-12-17 12:17Z) ran on a GitHub-hosted runner and completed the whole
registry step in ~16 min. Only `deploy-to-ftp` needs the self-hosted pool (FTP secrets).

### What changed

- `genome/strategy_registry.py::auto_register_strategies`: one connection, loads existing
  `dna_hash`es and permutation keys once, registers strategies and permutations in the same
  transaction, commits every 5,000 rows.
- `genome/strategy_registry.py`: `register_permutation` refactored onto a new
  `_register_permutation_with_cursor(cursor, strategy, performance=None, existing_perms=None)`
  that uses the in-memory key map when called from the batch path (the per-row `SELECT` was the
  main cost).
- `.github/workflows/genome-daily-pipeline.yml`: `data-collection`, `strategy-permutation`,
  `quality-scoring` now `runs-on: ubuntu-latest` and their `recover-workspace` steps are removed
  (hosted runners start clean). `deploy-to-ftp` stays `runs-on: [self-hosted, gx10]`.
- `tests/test_genome_registry_batch.py`: batch registration of 25 permutations registers 25/25,
  is idempotent on a second call, and the single-row `register_permutation` still works.

### How it was verified

- Full CLI in a scratch copy on this desktop:
  `python strategy_registry.py --update-performance` -> `{'registered': 300146, 'updated': 0,
  'skipped': 0}`, `Saved 150 backtest results to registry`, 29.9 s wall (was >45 min timeout).
- Second call with 20,000 strategies -> `{'registered': 0, 'updated': 0, 'skipped': 20000}` in 0.62 s.
- `python -m pytest tests/test_genome_registry_batch.py -q` -> 2 passed;
  `python -m pytest tests/test_evolve_v2.py tests/test_strategy_registry.py -q` -> passed.
- `actionlint -shellcheck= .github/workflows/genome-daily-pipeline.yml` -> exit 0;
  `python -m pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py -q` -> 22 passed;
  `python scripts/schedule_guard_lint.py --root .` -> 0 findings.
- After merge, the next 3-hourly scheduled run (cron `5 */3 * * *`) is the live confirmation.
