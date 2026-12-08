# GHA `hyro-daily` & `master-picks-health` Direct-Script `sys.path` Fix (2026-12-08)

## What was broken
Batch 2 (`G–M`) bulk log extraction over retained `.log.gz` files uncovered two green scheduled workflows silently failing on direct-script imports:
1. `.github/workflows/hyro-daily.yml` (run `48066859280`): `tools/hyro_filter_from_dashboard.py` logged `prop_challenge_gate skipped: No module named 'alpha_engine'` and wrote `0 picks written` because `WORKSPACE` was never added to `sys.path` and `PYTHONPATH` was unset.
2. `.github/workflows/master-picks-health.yml` (run `48111964729`): `signal_aggregator/send_health_score.py` logged `WARNING:__main__:Health score send error (non-fatal): No module named 'signal_aggregator'` and never dispatched the health score to Discord because the repo root was not on `sys.path` and `PYTHONPATH` was unset.

## What changed
- `tools/hyro_filter_from_dashboard.py`: insert `str(WORKSPACE)` at the front of `sys.path` when absent.
- `signal_aggregator/send_health_score.py`: insert `str(REPO_ROOT)` (`Path(__file__).resolve().parent.parent`) at the front of `sys.path` when absent.
- `.github/workflows/hyro-daily.yml` & `.github/workflows/master-picks-health.yml`: set `PYTHONPATH: '.'`.

## Verification
- `python -m py_compile` on both Python files: passed.
- `yaml.safe_load` on both workflow YAML files: passed.
- Direct-script smoke test (`python tools/hyro_filter_from_dashboard.py --help` and `python signal_aggregator/send_health_score.py` with unset webhook): both exit 0 with zero `ModuleNotFoundError`.
