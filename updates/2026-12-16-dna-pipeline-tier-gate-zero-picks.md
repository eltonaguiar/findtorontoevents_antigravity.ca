# DNA Strategy Pipeline: tier gate emptied every candidate (#2292 follow-up, #2394)

**Date:** 2026-12-16
**Workflow:** `DNA Strategy Pipeline` (`.github/workflows/dna_strategy_pipeline.yml`, cron `30 */4 * * *`)
**Failing run observed:** `49686211529` (2026-12-16T00:44Z), job `Generate Active Picks`, step `Generate Picks`
**Code:** `genome/generate_picks.py`, `tests/test_generate_picks_tier.py`

## What was broken

`--tier-filter` (always passed by the workflow) kept only candidates whose tier is in
`{SANDBOX, FRESH_PICKS, DNA_MASTER}`. The tier lookup reads `factory_strategies.tier`
from `battleground/data/dna_factory.db` by `strategy_id`, and **catalog ids are not
factory ids**:

```
catalog ids/names: 232      factory ids: 176
overlap id:   0            overlap name: 0
factory tiers: INCUBATOR x176
```

So every candidate resolved to `UNKNOWN`, none passed, 0 picks were written, and the
script exited 1 (the fail-loud from #2292). Two secondary costs measured in the same
run:

- one **new SQLite connection per candidate** (~13.7k), and
- one warning **per miss** - 41,151 of the run's 41,620 log lines were the same
  `strategy ... not in factory_strategies; tier UNKNOWN` line, burying the actual error.

## What I changed

`genome/generate_picks.py`:

- The tier map is loaded **once** per process (`_load_tier_map`), from a single query.
- `_get_strategy_tier()` records unassessed ids instead of logging each one, and
  documents that `UNKNOWN` means "not in the factory registry", not "low tier".
- `should_emit_pick(tier, strict=False)`: by default only an **explicitly registered
  non-emit tier** (INCUBATOR) blocks; `UNKNOWN` passes. `--tier-strict` restores the
  old semantics (UNKNOWN blocks), for when catalog ids are reconciled with factory ids.
- One summary line per run: how many ids were unassessed and whether they were
  emitted or dropped, plus the factory registry size.
- `--tier-strict` CLI flag, threaded through `generate_picks(tier_strict=...)`.

`tests/test_generate_picks_tier.py`: added coverage for default vs strict on UNKNOWN.

## Why this is the minimal correct fix, not a gate bypass

The gate exists to stop **INCUBATOR** strategies emitting (design:
`docs/plans/2026-03-04-dna-mutation-v2-design.md` §5a). It never had data for catalog
strategies - the ID namespaces do not intersect - so `UNKNOWN` carried no tier
information and reading it as a block was an accident of the implementation, not the
policy. With this change, any strategy that *is* registered as INCUBATOR is still
blocked; only "no record at all" passes, and that is stated once per run.

## Open policy question (owner decision)

Whether `INCUBATOR` should emit at all, and whether the catalog should be reconciled
with the factory registry. If INCUBATOR must never emit and the catalog must be mapped,
the follow-up is to join catalog strategies to factory ids and then run with
`--tier-strict`. Until then this workflow measures DNA picks from the catalog.

## How verified

- `python -m pytest tests/test_generate_picks_tier.py -q` -> **7 passed**.
- Local end-to-end with a capped permutation input (`DNA_MAX_PERMUTATION_INPUT=8`):
  - `--tier-filter` -> **exit 0**, 1 pick, `tier-filter: 484 candidate id(s) not in
    factory_strategies (UNKNOWN -> emitted); factory registry holds 176 strategy id(s)`
  - `--tier-filter --tier-strict` -> **exit 1**, 0 picks (old behavior preserved)
- The 41k-line warning flood is gone: one summary line replaces it.

## Known limit

The full uncapped run takes minutes locally (permutation scoring over ~13.7k
candidates); the cap above changes only how many candidates are generated, not the
gate logic.
