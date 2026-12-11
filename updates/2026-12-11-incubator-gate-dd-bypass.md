# Incubator promotion gate: drawdown bypass and dead check

**Date:** 2026-12-11
**Files:** `incubator/validation/pipeline.py`, `incubator/validation/promote_to_paper.py`,
`incubator/shared_infra/fingerprinter.py`, `tests/test_incubator_gate_contract.py`

## What was broken

`BABY_STRAT_GUIDE.MD` documents a 20% drawdown cap for the incubator gates, but the cap was not enforced:

1. `promote_to_paper.py` had `MAX_DRAWDOWN = -0.20` and rejected on `max_dd < MAX_DRAWDOWN`.
   Every `backtest_metrics.max_drawdown` stored in agent meta files is a **positive** fraction
   (173/173 values on main, range 0–0.668), and a positive number is never `< -0.20`, so the
   check could never fire.
2. `pipeline.py` checked `drawdown > 0.20` without normalizing sign, so a producer reporting
   drawdown as a negative return (e.g. `-0.35`) passed the gate.
3. `fingerprinter._compute_signal_pattern()` assumed every trade was a dict and raised
   `AttributeError` on bare numbers (`'int' object has no attribute 'get'`).

**Evidence of the leak:** 6 strategies were in `paper_trading`/`backtest_passed` with DD > 20%
(max 66.8%): `cursor_ai/crypto_rsi_whaleconfirmed_v1` (0.668), `web_ai/drawdown_recovery_rsi` (0.519),
`web_ai/multi_period_rsi_confluence` (0.484), `web_ai/atr_regime_rsi` (0.365),
`cursor_ai/funding_momentum` (0.362), `web_ai/crypto_soc_orderflow_absorption_a02_v1` (0.239).

## What changed

- `promote_to_paper.py`: `MAX_DRAWDOWN = 0.20`, `max_dd = abs(...)`, reject on `max_dd > MAX_DRAWDOWN`,
  and the CLI criteria line now reads `Max DD <= 20%`.
- `pipeline.py`: drawdown is `abs(...)`-normalized before the existing `>` comparison.
- `fingerprinter.py`: signal pattern accepts dicts (`{'direction': n}`) and bare numbers.
- New `tests/test_incubator_gate_contract.py` (13 cases) covers the promotion gate, the pipeline gate,
  and the signal-pattern parser. Sandbox/registry/promotion paths are monkeypatched to `tmp_path`, so
  the tests write nothing into the repo.

## How verified

- Pre-fix: `5 failed, 8 passed` (the 0.35/0.668/0.21 promotion cases, the pipeline `-0.35` case, and the parser case).
- Post-fix: `13 passed in 1.09s` (`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_incubator_gate_contract.py -q`;
  plugin autoload is disabled locally only because this host has both seleniumbase and playwright registering `--browser`).
- The PoC harness (`poc_gate_check.py`) independently reproduces the bypass on the pre-fix tree.

## Not done here

- The 6 already-promoted strategies were not demoted or re-scored; that is a data decision for the owners.
- `data_bridge.py` was not exercised (needs `crypto_data.db`).

Paper only: zero capital, no trade recommendations.
