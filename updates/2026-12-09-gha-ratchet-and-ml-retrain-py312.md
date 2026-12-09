# GHA Fixes: `silent_continue_on_error` Baseline Re-Index & `ml-battleground-retrain.yml` Python 3.12 (2026-12-09)

## What was broken
1. `workflow-lint.yml` (run `48259364151`) failed the `silent_continue_on_error.py` ratchet with 5 index-shifted entries (`239 silent == 239 baseline`, 0 new silent steps): inserting the PEAD and pip cache steps into `alpha-engine-live.yml` and `baby-strat-forward-paper.yml` shifted 5 existing baselined step indices (`22→26`, `35→36`, `42→43`, `47→51`, `7→8`).
2. `ml-battleground-retrain.yml` (run `48259537377`) failed installing `scikit-learn>=1.9.1` on Python 3.10 (scikit-learn 1.9+ requires Python ≥3.11).

## What changed
- `docs/silent_continue_on_error_baseline.json`: updated the 5 shifted step indices (total baseline count unchanged at 239).
- `.github/workflows/ml-battleground-retrain.yml`: bumped `python-version` from `"3.10"` to `"3.12"` and added `cache: 'pip'` with `cache-dependency-path: ml_battleground/requirements.txt`.

## Verification
- `python tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json --verify`: exits 0 (239 silent, 0 new, 0 stale).
- `yaml.safe_load` on `.github/workflows/ml-battleground-retrain.yml`: passed.
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py`: passed.
