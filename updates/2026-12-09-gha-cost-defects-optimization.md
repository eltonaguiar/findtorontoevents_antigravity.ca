# GHA `COST_DEFECT` Optimizations: `strategy-exploration.yml` & `dynamic-alpha-engine.yml` (2026-12-09)

## What was broken / wasteful
Usage export analysis flagged `strategy-exploration.yml` (753m, 37.6m/run) and `dynamic-alpha-engine.yml` (3,205m, 33.0m/run) as true `COST_DEFECT`s:
1. `strategy-exploration.yml` ran `fetch-depth: 0` (cloning all 371k+ commits!) every 6 hours even though its freshness gate only reads `git:HEAD`.
2. `dynamic-alpha-engine.yml` ran every 2 hours at `:23` — 2 minutes before `alpha-engine-live.yml` (`:25`) — burning 3,205 min/window, and was missing `fredapi` and `pandas-datareader` (surfaced in the 178-log full extraction).

## What changed
- `.github/workflows/strategy-exploration.yml`: changed `fetch-depth: 0` → `fetch-depth: 1` and widened cron `12 */6 * * *` → `12 */12 * * *`.
- `.github/workflows/dynamic-alpha-engine.yml`: widened cron `23 */2 * * *` → `23 */4 * * *` and added `fredapi pandas-datareader` to pip install.

## Verification
- `yaml.safe_load` on both edited workflows: passed.
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py`: passed.
