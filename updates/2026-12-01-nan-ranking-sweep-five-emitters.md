# The NaN that ranked sectors was in four more emitters

**Date:** 2026-12-01
**Commit:** local, branch `fix/litellm-free-first-20261127`
**Files:** `tools/feature_signals/{bond_duration_momentum,equity_momentum_quality,commodity_term_cot,forex_carry_momentum,funding_rate}.py`,
`tests/test_feature_signals_nan_ranking.py`

## What was broken

`bf5775cbf37d` fixed the writer (bare `NaN` token broke the audit CI) and
`5ff5b82652c0` fixed the *source* in `etf_sector_rotation.py`. It fixed only that
one emitter.

The same code shape exists in five more:

| File | Guard that let NaN through | Ranking that then misbehaved |
|---|---|---|
| `bond_duration_momentum.py` | `if p12 <= 0: return None` | `composites.sort(key=lambda x: -x[1])` |
| `equity_momentum_quality.py` | `if p_t_minus_12 <= 0` | `composites.sort(key=lambda x: -x[1])` |
| `commodity_term_cot.py` | `float(hist["Close"].iloc[-1])` | `composites.sort(key=lambda x: -x[1])` |
| `forex_carry_momentum.py` | `if p_t_minus_12 <= 0` | `composites.sort(key=lambda x: -x[1])` |
| `funding_rate.py` | `abs(rate) >= THRESHOLD` | `out.sort(key=abs(last_funding_rate))` |

`NaN <= 0` is `False`, so every one of those guards passes a NaN close straight
through. Two consequences, and the second is the dangerous one:

1. `round(nan, 3)` writes a bare `NaN` token — invalid JSON to every parser except
   Python's.
2. **Silent ranking corruption.** In these modules a single NaN poisons
   `_z_score` entirely: `mu = sum(values)/n` becomes NaN, so `sd` is NaN, so
   `sd < 1e-12` is `False` (a NaN comparison), so *every* z-score comes back NaN.
   Then `sort(key=lambda x: -x[1])` cannot order NaN — all comparisons are
   `False` — and the ranking is whatever the sort algorithm happens to do. In
   `etf_sector_rotation` this put a broken ticker 2nd of 3 on origin/main. Here it
   would have chosen the top decile of a 40-name equity universe.

`funding_rate` is the same class of bug with a different surface: a non-finite
`lastFundingRate` survives `abs(rate) >= 0.001` and then sorts arbitrarily, and a
NaN `markPrice` propagates into `entry_price`, `take_profit` and `stop_loss`.

## What changed

A `_finite(v) -> float | None` helper in each module, applied at **both** ends:

- **Extractors** return `None` for non-finite input: `_momentum_12_1`,
  `_carry_proxy`, `_quality_score`, `_download_latest`,
  `fetch_term_spread` (front leg and the spread itself), `_yield_level`,
  `_realized_vol_annualized`, and the funding-rate row.
- **The sort site** drops any composite that is still non-finite, so even a
  future emitter that forgets the extractor guard cannot rank a NaN.

`funding_rate` additionally rejects a non-finite `markPrice` before building
targets and stops, since a NaN there silently disables TP/SL.

## How it was verified

- `python3 -m py_compile` clean on all five modules.
- New `tests/test_feature_signals_nan_ranking.py` (11 tests): each momentum
  extractor returns `None` for a NaN at either leg and still returns the right
  value for a clean series; `_quality_score` rejects a NaN field;
  `_realized_vol_annualized` rejects a NaN numerator; `fetch_term_spread`
  returns `None` on a NaN leg; and an end-to-end `bond_duration_momentum.scan()`
  with a stubbed `yfinance` asserts the NaN ticker is **absent from the picks**
  and that the best clean name wins — the exact regression.
- `pytest tests/test_feature_signals_nan_ranking.py tests/test_etf_sector_emitter.py
  tests/test_etf_sector_rotation_backtest.py tests/test_feature_signals_json_strict.py
  tests/test_forex_carry.py tests/test_bond_duration_timing_backtest.py
  tests/test_equity_momentum_backtest.py tests/test_forex_carry_g10_pilot.py`
  → **78 passed**.

## Not done

- No production run of the five emitters against live `yfinance`; the fix is
  proven against stubbed data, not against the current live tape.
- `tools/sanitize_json_nan.py` still has not been run against `origin/main`'s
  `feature_signals_latest.json`.
- The `.kilo/` and `.worktrees/` copies of these modules carry the same bug and
  are not mine to edit.
