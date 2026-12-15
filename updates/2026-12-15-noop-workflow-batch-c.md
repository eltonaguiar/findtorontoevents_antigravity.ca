# Batch C: replace hardcoded fixtures with real inputs (#2326, #2323)

Date: 2026-12-15

## What was broken

### #2326 `statistical_validation`
- `.github/workflows/statistical_validation.yml` ran `python statistical_validator.py`.
- `statistical_validator.py`'s `__main__` block validated two `np.random.normal`
  arrays (seed 42) - one "with edge", one "without". It never loaded a signal.
- The validation report was a quoted heredoc (`<< 'REPORT'`), so `$(date ...)`
  was written literally; the committed `STATISTICAL_VALIDATION_REPORT.md:1`
  still contains the unexpanded `$(date -u ...)`.
- No step checked `is_validated`; both arms printed `Validated: False` and the
  job stayed green.
- The `min_signals` workflow input was declared and never passed.

### #2323 `social_investigation`
- `.github/workflows/social_investigation.yml` ran `social_trader_database.py`.
- `main()` re-added the same two hardcoded example traders on every run
  (`add_trader` -> `save_database`), so `social_traders.json` could never change.
- The investigation report was a quoted heredoc with a literal `$(date ...)`
  (`SOCIAL_MEDIA_INVESTIGATION_REPORT.md:3`).
- The commit step used `git add ... || true` for every path.

## What changed

### `statistical_validator.py`
- New `load_returns(path)`: reads `pnl_pct` from a closed_picks JSON list (or a
  `picks`/`closed_picks` dict), converts percent to decimal, drops non-numeric.
- New `write_report(results, path)`: builds the Markdown from the actual
  results (date expanded by Python, not the shell).
- `__main__` is now an argparse CLI:
  - `--input` (default `alpha_engine/data/closed_picks.json`)
  - `--min-signals` (default 1000)
  - `--report`, `--out`
  - `--allow-invalid` (debug escape hatch)
- Exits 1 when the input is missing, when there are fewer signals than
  `--min-signals`, when validation errors, or when `is_validated` is False.
- `np.random.seed(42)` remains, but only seeds the Monte Carlo/bootstrap
  resampling - the input data is real.

### `.github/workflows/statistical_validation.yml`
- The run step passes `--input`, `--min-signals "${{ inputs.min_signals || '1000' }}"`,
  `--report`, `--out`, and tees to `statistical_validation.log`
  (`exit ${PIPESTATUS[0]}` keeps the script's exit code).
- The static heredoc report step is deleted.
- The commit step adds the exact three paths (log, report, result JSON) with no
  `|| true`.

### `social_trader_database.py`
- `main()` is an argparse CLI: `--db`, `--report`, `--candidates`,
  `--require-verified`.
- The hardcoded `example_traders` list is gone. Candidates are only added when
  a real candidates JSON file is supplied.
- Exits 1 when the candidates file is missing or fewer than
  `--require-verified` traders are verified.

### `.github/workflows/social_investigation.yml`
- Runs the script with `--db social_traders.json --report SOCIAL_TRADER_REPORT.md`,
  adding `--candidates social_trader_candidates.json` only when that file exists.
- The static heredoc report step is deleted (the script writes the report).
- The commit step adds only the two files the script writes and pushes only
  when something changed.

## How it was verified

- `yaml.safe_load` on both workflow files; `py_compile` on both scripts.
- `python statistical_validator.py --input alpha_engine/data/closed_picks.json
  --min-signals 100 --report /tmp/... --out /tmp/...`:
  loaded 500 real trades, printed Sharpe -3.186, PSR 0.000, `Validated: False`,
  wrote the report with a real timestamp, and exited 1.
- Social database in a scratch copy:
  - plain run on the committed DB -> exit 0, report written;
  - `--candidates cand.json` -> 3 traders (2 verified) persisted to
    `social_traders.json`;
  - `--require-verified 99` -> exit 1.

## Notes / owner decisions

- With real data the statistical validation now **fails**: 500 signals (below
  the 1000 default), negative Sharpe, PSR 0.000. That is the honest result and
  the point of the issue, but the workflow will be red every day until the
  signal set grows or the strategy improves. `--allow-invalid` exists for
  debugging only.
- `social_trader_candidates.json` does not exist yet: the investigation has no
  real intake source. Until one is added the workflow reports on the existing
  database only. Who/what populates candidates is an owner decision.
- `SOCIAL_MEDIA_INVESTIGATION_REPORT.md` is no longer written; nothing else in
  the repo reads it.
