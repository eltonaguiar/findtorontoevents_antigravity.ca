# 2026-12-19: Class baseline FOREX addition and fallback evaluation

## Context
In `tools/strategy_hub.py`, `CLASS_BASELINE` previously omitted `"FOREX"`. The `class_benchmarks.json` schema already specifies `FOREX` -> `EURUSD=X` (`EUR/USD buy-and-hold`), but because `CLASS_BASELINE` was missing the mapping, FOREX strategies comparing against the class baseline could not retrieve excess returns from `class_leaderboard()`.

## Changes Made
1. Added `"FOREX": "BH-EURUSD"` to `CLASS_BASELINE` in `tools/strategy_hub.py`.
2. Verified with the fallback introduced in the earlier fix (which reads `evidence.excess_1x_pp` or `evidence.excess_ann_pct` when `class_leaderboard` yields `None`) that FOREX challenger rows (like `CH-B3` `tsmom_12_1_fx` with `excess_1x_pp = -1.23`) are evaluated correctly under the falsifier excess clause without failing or remaining uneliminated.

## Verification
- Ran regression test suite:
  `python -m pytest tests/test_benchmark_windows.py tests/test_class_benchmark_gate.py tests/test_active_picks_store.py`
- All 64 tests pass cleanly.
