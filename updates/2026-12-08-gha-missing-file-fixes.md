# GHA missing-file fixes (2026-12-08)

Fixes for `missing_file` findings in the GHA tracker snapshot.

## What was broken

1. `cross_aggregation/aggregator.py` printed `[WARN] Could not load ... [Errno 2]`
   for every system data file absent from a fresh checkout. Most of those files
   are gitignored live state (`.gitignore: **/data/active_picks.json`), so the
   warning was expected noise, indistinguishable from a corrupt file. There was
   also no guard against a checkout where *none* of the 42 configured sources
   exist: the aggregator would write an empty `data/aggregated_picks.json` and
   exit 0.
2. `alpha_engine/inverse_loser_mutations.py` raised `FileNotFoundError` for
   `audit_trail/data/dashboard_payload.json` (gitignored live state) on every
   alpha-engine-live/fast run. It was caught as "non-fatal" but logged as an
   exception on every cycle.
3. `genome/picks_generator.py` called `os.makedirs(os.path.dirname(path))`
   with a bare filename output (`--output active_picks.json`, run with
   `working-directory: genome`). `os.makedirs('')` raises
   `FileNotFoundError: ''`, which `_save_picks` swallowed: daily picks were
   never written and the job stayed green.
4. `.github/workflows/genome-daily-pipeline.yml` invoked two scripts that do
   not exist in the repo (`genome/dna_macd_mutations.py`,
   `genome/dna_pumpwatch_mutations.py` - the v2 script already runs).

## What changed

- `aggregator._load_json`: `FileNotFoundError` is now `[SKIP] ... not in
  checkout (gitignored live state)`; other errors stay `[WARN]`.
- `aggregator.aggregate`: logs `[SOURCES] n/42 system data files present` and
  raises `SystemExit` (non-zero) if zero sources exist.
- `inverse_loser_mutations.load_closed_picks`: explicit existence check with a
  clear message, returns `[]`.
- `picks_generator._save_picks`: only `makedirs` when the output has a
  directory component.
- `genome-daily-pipeline.yml`: removed the two dead mutation steps (signal
  engine and pumpwatch v2 still run).

## Verification

- `python -m py_compile` on all three edited modules: OK.
- `yaml.safe_load` of the edited workflow: OK.
