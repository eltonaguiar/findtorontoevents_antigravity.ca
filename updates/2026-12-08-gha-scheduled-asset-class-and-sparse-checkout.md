# Scheduled GHA asset-class and sparse-checkout fixes

Date: 2026-12-08

## What was broken

- `mysql-trading-sync.yml` repeatedly logged `asset_class_mismatch` for RIOT and TSLA because a stale `asset_class: CRYPTO` fallback could restore the value after category correction. The 30 tracker findings were repeated warnings for three upstream rows.
- `alpha-engine-fast.yml` used sparse checkout without `audit_trail`, `copy_trader_intel`, or `tools`, although `production_scanner.py` and its imported modules load packages from those roots.
- Run 48129000161 of `gha-quality-framework.yml` failed on 10 baseline-drift findings produced by an older quality-tool implementation. Those causes (reusable workflow timeout handling, measurement-step classification, and runner-local issue-body paths) were already fixed on `origin/main`, so that workflow was not duplicated or edited in this slice.

## What changed

- `alpha_engine/mysql_trading_sync.py` applies the CRYPTO symbol veto consistently whether CRYPTO came from `category` or `asset_class`, uses the conservative canonical symbol classifier first, and no longer re-applies a stale `asset_class` value after correction.
- Added a regression test covering a blank `category` plus stale `asset_class: CRYPTO` for RIOT.
- Added `audit_trail`, `copy_trader_intel`, and `tools` to the Alpha Engine FAST sparse checkout.

## Verification

- Focused tests: 16 passed (`tests/test_stocks_7_classifier_override.py` and `tests/test_mysql_sync_category_inference.py`).
- Python compilation: `python -m py_compile` on each edited Python file.
- Workflow YAML parsed with `yaml.safe_load`.
- `git diff --check` passed.
