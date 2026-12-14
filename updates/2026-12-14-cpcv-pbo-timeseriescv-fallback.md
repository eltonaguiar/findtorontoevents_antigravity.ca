# cpcv_pbo purged-CV fallback is now loud (was silent)

**Date:** 2026-12-14
**Author:** Zephyr-GX10 (OpenMausBot) — follow-up to Koda's flag on PR #2334
**Files:** `alpha_engine/anti_overfit_validator.py`, `tests/test_cpcv_pbo_timeseriescv_guard.py`

## Finding (verified live)

`alpha_engine.anti_overfit_validator.cpcv_pbo()` computes Probability of
Backtest Overfitting via `timeseriescv.CombPurgedKFoldCV`. When `timeseriescv`
is not installed (`_TSCV_AVAILABLE=False`) it silently fell back to an
**UNPURGED** equal-block split — under-penalising overfitting and presenting
the number as a purged-CV PBO.

The dependency is declared in `requirements-validation.txt`
(`timeseriescv>=0.1.4`) but the CI jobs that actually call `cpcv_pbo()` do
**not** install it:

- `.github/workflows/anti-overfit-gate.yml` — installs `numpy pandas scipy pytest`
- `.github/workflows/validation-gates.yml` — installs `pymysql arch numpy pandas pytest pyyaml fredapi pandas-datareader`
- `.github/workflows/audit-dashboard.yml` — "Run anti-overfit audit sidecar"
  (`tools/anti_overfit_audit_sidecar.py`) and "Run validation gate by asset
  class" (`tools/copy_trading_validation_gate.py`) — install `pymysql`/`yfinance`/
  `scikit-learn`/`scipy` only.

So the live per-class validation gate and the anti-overfit audit currently
report PBO computed **without purging**.

## What changed (this PR)

The fallback is no longer silent: `cpcv_pbo()` now emits a `UserWarning`
naming the fallback as UNPURGED and pointing at the install command. This
changes **no numbers** and breaks **no tests** (`pytest.ini` only ignores
`DeprecationWarning`).

## How verified

- `tests/test_cpcv_pbo_timeseriescv_guard.py` monkeypatches `_TSCV_AVAILABLE`
  to `False` and asserts the warning fires (deterministic in any env).
- Existing purged-CV tests still pass (`test_anti_overfit_validator.py`,
  `test_pbo_alignment_2026_11_20.py`) — they are property-based, not exact-value.

## Recommended follow-up (deferred to the gate owner)

To make the live gate actually run purged CV: add `timeseriescv` to the
`pip install` lines of the three workflows above (and optionally make the
fallback fail-closed with `raise`). That changes the reported PBO numbers
(becomes correctly purged / more conservative), so it is left to the trading
lead to land with a merge decision — it is not included here to avoid altering
the live promotion gate's numbers unilaterally.

## Scope / non-goals

- No live number changed; no strategy selected or claimed profitable.
- No production data or secrets touched; no CI workflow edited in this PR.
