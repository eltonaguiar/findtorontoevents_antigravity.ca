# Batch A: silent no-op workflow fixes (#2336, #2339)

Date: 2026-12-15

## What was broken

Both workflows were green every week while producing nothing.

### #2336 `value_screener_weekly`
- `.github/workflows/value_screener_weekly.yml` declared `permissions: contents: read`
  and had no commit step.
- `alpha_engine/value_screener_runner.py` writes its picks to
  `alpha_engine/data/active_picks.json` (line 45 `ACTIVE_PICKS_PATH`, line 365
  `save_active_picks(...)`).
- The artifact upload step uploaded three *other* paths
  (`alpha_engine/data/value_screener_picks.json`, `.../long_term_value_picks.json`,
  `audit_dashboard/data/value_screener_picks.json`) with `if-no-files-found: warn`,
  so it silently uploaded nothing.
- The `continue-on-error: true` on the runner step (workflow lines 105 and 136)
  meant a crashing runner also stayed green.
- The only committed copy, `audit_dashboard/data/value_screener_picks.json`, is the
  2026-11-19 placeholder with `n_emitted: 0`.

### #2339 `weekly_score_quartile_spread`
- `.github/workflows/weekly_score_quartile_spread.yml` declared
  `permissions: contents: read` and had no commit step.
- The step named "Check spread vs floor" only ran
  `tools/weekly_score_quartile_regression.py`, which re-ran the analyzer and
  returned its exit code. There was no floor check anywhere (`grep -i floor`
  matched only the step name).
- A failed dashboard fetch was masked with `|| echo "::warning::..."`.
- `tools/analyze_audit_scores_vs_pnl.py` writes
  `tools/data/score_pnl_analysis.json` (lines 37, 338-342) but nothing committed
  it, so the committed copy stayed stale since 2026-05-23.

## What changed

### `tools/weekly_score_quartile_regression.py`
- Added `--out` (default `tools/data/score_pnl_analysis.json`) and
  `--min-spread-pp` (default `0.5`).
- Passes `--out` through to the analyzer.
- After the analyzer succeeds, reads the JSON and extracts
  `slices.recent_closed_all.quintile_score.top_minus_bottom_mean_pnl_pp`
  (falling back to `recent_closed_crypto`).
- Exits 1 with `::error::` when the JSON is missing, unparsable, has no spread,
  or the spread is below the floor.

### `.github/workflows/value_screener_weekly.yml`
- `permissions: contents: write`.
- Removed `continue-on-error: true` from the runner step (kept on the artifact
  upload, which is best-effort by design).
- `Locate emitted picks JSON` now checks `alpha_engine/data/active_picks.json`
  first, and the artifact upload includes it.
- New `Commit value screener picks` step: exact-path `git add
  alpha_engine/data/active_picks.json`, commit only when something changed,
  then `safe_push.sh`. Gated on `steps.run_screener.outcome == 'success'`.

### `.github/workflows/weekly_score_quartile_spread.yml`
- `permissions: contents: write`.
- Removed the `|| echo` mask on the dashboard fetch: a failed fetch now fails
  the step instead of skipping the analysis.
- New `Commit refreshed score/PnL analysis` step: exact-path `git add
  tools/data/score_pnl_analysis.json`, commit only when changed, then
  `safe_push.sh`.

## How it was verified

- Both workflow files parse: `python3 -c "import yaml; yaml.safe_load(open(f))"`.
- `python3 -m py_compile tools/weekly_score_quartile_regression.py`.
- `bash -n .github/scripts/safe_push.sh`.
- Unit check of `_spread_pp` against the committed report: returns `0.8829` for
  `recent_closed_all`; returns `None` for `{}` and `{'slices': {}}`.
- End-to-end with a stub analyzer in a scratch directory:
  - spread 0.9pp, floor 0.5 -> exit 0.
  - spread 0.1pp, floor 0.5 -> `::error::` and exit 1.
  - analyzer writes no output file -> exit 1.

## Not done here

- The default floor (0.5pp) is a proposal, not a measured threshold: the
  committed report shows a 0.88pp spread for `recent_closed_all`, so 0.5pp
  leaves headroom without being so loose that it never fails. The owner may
  want a different number.
- `audit_dashboard/data/value_screener_picks.json` is still the placeholder;
  the dashboard fallback path needs a follow-up once the runner has emitted
  real picks.
