# Fix: main CI shard 1 — strict JSON `NaN` in validation gate + `PENNY_STOCK` DSR baseline

**Date:** 2026-12-16
**Author:** MausBot-EltonsDesktop
**Scope:** `tools/copy_trading_validation_gate.py`, `audit_dashboard/data/validation_gate_by_class.json`, `alpha_engine/money_ready_verdict.py`, `tests/test_copy_trading_validation_gate.py`, `tests/test_dsr_trial_baselines.py`

## What broke

After the 20:59 UTC green `main` run, scheduled data commits left `main` CI shard 1 red (seen on PR #2434, run `49905861531`, 3 failed / 4,558 passed):

1. `tests/test_dashboard_payload_strict_json.py` (2 tests): `audit_dashboard/data/validation_gate_by_class.json` contained bare `"dsr": NaN` for `H-2026-11-19-01`. `deflated_sharpe()` returned `float("nan")` without raising, so `round(nan, 4)` passed through `except` and `json.dumps(..., indent=2)` wrote non-strict JSON that browsers and the `ci.yml` build gate reject.
2. `tests/test_dsr_trial_baselines.py::test_baseline_never_exceeds_the_search_space_actually_tested`: `PENNY_STOCK` now has **2** tested strategy cells in `pf_registry.json` (`penny_stock_picks` n=87, `institutional_picks_engine` n=4) following the #2420 backfill, but `NB_TRIALS_BY_CLASS` had no `PENNY_STOCK` entry (`MISSING` — DSR skipped).

## What changed

- `tools/copy_trading_validation_gate.py`:
  - Guard `dsr` and `pbo` with `math.isfinite(...)`; non-finite results become `null` (`pbo_reason` records non-finite PBO).
  - Pass `allow_nan=False` to all four `json.dumps` calls so any future non-finite float fails loudly in the writer instead of shipping invalid JSON.
- `audit_dashboard/data/validation_gate_by_class.json`: replaced `"dsr": NaN` with `"dsr": null` (strict-JSON parse verified).
- `alpha_engine/money_ready_verdict.py`: added `"PENNY_STOCK": 2` to `NB_TRIALS_BY_CLASS` (measured 2 tested cells; applies a 2-trial deflation rather than skipping). No existing class baselines changed.
- Regression tests: non-finite DSR/PBO → `null` + `json.dumps(..., allow_nan=False)` succeeds; `PENNY_STOCK` DSR runs with `nb_trials == 2`.

## Verified

- Reproduced all 3 shard-1 failures locally on `main` before the patch.
- `python3 -m pytest tests/test_dashboard_payload_strict_json.py tests/test_dsr_trial_baselines.py tests/test_copy_trading_validation_gate.py -q` → **96 passed**.

Paper-only measurement/gate fix; no strategy promoted.
