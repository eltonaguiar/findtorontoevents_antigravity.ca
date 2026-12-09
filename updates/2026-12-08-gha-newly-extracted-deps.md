# GHA Missing Pip Dependencies Uncovered by Full-Log Extraction (2026-12-08)

## What was broken
Extracting the full step logs for 168 previously preamble-only workflows (2026-12-08) surfaced four scheduled workflows silently degrading on missing third-party packages:
1. `.github/workflows/alpha-weekly-validation.yml` (run `47766413831`): `[rolling_wf] DB source unavailable (No module named 'pymysql'); using JSON fallback`.
2. `.github/workflows/weekly_score_quartile_spread.yml` (run `47846940429`): `cot_lag_corrector: DB fetch returned no rows. err=DB connection failed: pymysql not installed`.
3. `.github/workflows/hyro-bridge-regen.yml` (run `47994965620`): `Hoffman variations unavailable: No module named 'yfinance'`.
4. `.github/workflows/battleground-mass-backtest.yml` (run `45782875832`): `baby_strategies/backtest_vpcr`, `hoffman_new_strategy`, `hoffman_variations` failed with `Import error: No module named 'yfinance'`.

## What changed
- Added `pymysql` to `alpha-weekly-validation.yml` and `weekly_score_quartile_spread.yml`.
- Added `yfinance` to `hyro-bridge-regen.yml` and `battleground-mass-backtest.yml`.

## Verification
- All four workflow YAML files validated with `yaml.safe_load`.
