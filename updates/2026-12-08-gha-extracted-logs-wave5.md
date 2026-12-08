# GHA Wave 5 Fixes from 178-Log Full Extraction (`monthly-calibrator-refit`, `ml-battleground-retrain`) (2026-12-08)

## What was broken
Full step logs extracted from previously preamble-only runs surfaced two silent `missing_file` defects:
1. `.github/workflows/monthly-calibrator-refit.yml` (run `46601399642`): `alpha_engine.confidence_calibrator fit` raised `FileNotFoundError: .../audit_dashboard/data/dashboard_data.json` (gitignored, never present on checkout), and the `| tee ... || echo WARNING` pipeline masked the failure so the run exited 0 and committed a broken report.
2. `.github/workflows/ml-battleground-retrain.yml` (run `47987054565`): unconditional `git add` on retired/absent model directories (`system_a_filter/models/`, `system_b_regime/models/`) logged `could not open directory ...: No such file or directory`.

## What changed
- `.github/workflows/monthly-calibrator-refit.yml`: added a step to fetch `audit_dashboard/data/dashboard_data.json` from production (matching `weekly_score_quartile_spread.yml`) and enabled `set -o pipefail` without masking refit errors.
- `.github/workflows/ml-battleground-retrain.yml`: guarded each `git add` target with `[ -d ... ]` / `[ -f ... ]`.

## Verification
- Both workflow YAML files validated with `yaml.safe_load`.
