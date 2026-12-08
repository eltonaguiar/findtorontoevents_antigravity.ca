# GHA Missing Third-Party Dependencies (2026-12-08)

## What was broken
Tracker log mining (`gha_tracker_snapshot.sqlite3`, 2026-12-08) showed recurring `ModuleNotFoundError` findings in green runs for missing third-party packages:
- `fredapi` and `pandas_datareader` missing in `alpha-engine-live.yml`, `alpha-engine-fast.yml`, and `alpha_engine/requirements.txt`.
- `requests` missing in `now-scanner.yml`.

*(Note: `transaction_costs` in `KIMI_RISEOFTHECLAW/live_scanner.py` and `scikit-learn` in `torontoevent-backtest-and-deploy.yml` were already merged via PR #1645 and are excluded here.)*

## What changed
- `.github/workflows/alpha-engine-fast.yml`: added `fredapi` and `pandas-datareader` to pip install.
- `.github/workflows/alpha-engine-live.yml`: added `fredapi` and `pandas-datareader` to pip install.
- `alpha_engine/requirements.txt`: added `fredapi`.
- `.github/workflows/now-scanner.yml`: added `requests` to pip install.

## Verification
- All edited YAML files validated with `yaml.safe_load`.
