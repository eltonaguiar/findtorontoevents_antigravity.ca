# The put spread's "measured" credit was still one favourable day

**Date:** 2026-12-01
**Files:** `tools/research/varswap_credit_rebuild.py` (new),
`tools/research/varswap_multi_index.py`, `research/VAR_SWAP_CREDIT_REBUILD_2026-12-01.{json,md}`

## What was wrong

`research/VAR_SWAP_STRUCTURE_COMPARE_2026-12-01.md` compared the short variance swap against the
1-month put spread and reported a third "measured credit" column. That column applied
`credit_scale = 1/1.422 = 0.7032`, derived from **one live chain on one day**.

The repo already holds **168 real SPX chains** (2024-06-03 -> 2025-03-13) from the earlier repricing
work. Their per-day ratio of executable credit (short leg at bid, wing at ask) to modelled credit has:

| statistic | value |
|---|---|
| median executable / modelled | 0.5653 |
| p10 / p90 | 0.4844 / 0.6576 |
| median model overstatement | **76.9%** |
| overstatement on the single day used | 42.2% |
| measured days with a *milder* overstatement than that | **8 of 168 (4.8%)** |
| mildest / worst measured day | 1.2656 / 3.1466 |

So the snapshot sat in the favourable tail of the distribution: only 8 of 168 days were milder. The
"measured" column in the previous report still overstated the put spread's credit, i.e. the error ran in
the direction that flattered the structure the report was defending.

## What changed

1. **`varswap_credit_rebuild.py` (new).** Computes the credit-scale distribution over all 168 chains,
   fits `real/prereg = f(VIX, SKEW)` (R² 0.2625, residual sd 0.0642, n 168, clipped to the measured
   p1/p99 ratio) so the haircut can vary month to month, and re-runs the swap-vs-spread comparison on
   identical months under five credit assumptions: modelled (no haircut), single day 0.703,
   168-day median 0.565, the VIX/SKEW fit, and the pessimistic decile 0.484.

2. **`varswap_multi_index.load_vol` now applies the freshness contract** introduced in `vrp_forward`
   (`_check_freshness`, `MAX_STALE_BDAYS`). Those CBOE/STOXX history files are downloaded by hand, so
   a silently stale file would price a backtest off old data. It warns rather than raises: a closed
   market or a static download must not abort a historical run, but it must not pass unnoticed either.

## Result

| structure | mean month % | Sharpe | additive MDD % | worst month % |
|---|---|---|---|---|
| variance swap | 5.411 | 0.586 | -366.21 | -227.17 |
| spread, modelled credit | 5.539 | 1.179 | -176.65 | -85.52 |
| spread, single-day 0.703 | 2.411 | 0.513 | -224.71 | -88.64 |
| spread, 168-day median 0.565 | **0.958** | **0.204** | -279.31 | -90.09 |
| spread, VIX/SKEW fit | 1.841 | 0.392 | -233.60 | -89.93 |
| spread, p10 bound 0.484 | 0.105 | 0.022 | -325.73 | -90.94 |

Paired, swap minus spread, at the 168-day median: **+4.453%/month, NW t 2.565, swap wins 75.6% of
months** (versus +2.999, t 1.728, 73.5% on the single-day ratio). Out of sample (82 months) the median
column earns 0.732%/month at Sharpe 0.180, and the p10 bound is negative (-0.121%/month).

The previous conclusion survives and gets stronger: the spread's Sharpe advantage was pricing, not
premium. What survives is the bounded payoff (worst month -90% versus -227%, zero months over 100%
loss), and it costs roughly the entire premium to own. Neither structure is money-ready.

## Verification

- `py_compile` clean on both scripts; both run to exit 0.
- Two bugs were caught in my own first pass and fixed. (a) The median column was passed the
  model-overstatement scale (1.769) instead of the credit multiplier (0.565), which inverted the result
  (the spread appeared to beat the swap by 8.2%/month). (b) The "how extreme was the snapshot" figure
  compared the snapshot's multiplier (0.703) against modelled/executable scales (~1.77) and reported
  0.0%, i.e. "the mildest ever"; the correct comparison is 1.422 against those scales and gives 8 of
  168 days (4.8%). Both were caught by checking the claim against a direct recomputation, not by the
  script agreeing with itself.
- Monotonicity check: mean month must fall as the credit multiplier falls. It does -
  5.539 / 2.411 / 0.958 / 0.105 at multipliers 1.000 / 0.703 / 0.565 / 0.484. The first run **failed** this: the median column was passed the
  model-overstatement scale (1.769) instead of the credit multiplier (0.565) and inverted the result
  (spread "beat" the swap by 8.2%/month, NW t -4.75). Fixed to use `ratio_median` / `ratio_p10`, and
  the inversion disappeared.
- Cache guard positive test: monkeypatching `business_days_stale` to 99 made `load_vol("VIX")` warn
  with the expected message; with the real clock and files ending 2026-11-30 the loader is silent;
  `_check_freshness(..., strict=True, asof=2027-06-01)` raises `StaleCacheError`.
- `varswap_multi_index.py` re-runs to exit 0 with no warnings and unchanged per-market results
  (SPX/NDX/RUT/SX5E positive Sharpe; SPX/RUT/SX5E beat their own buy-and-hold).

## Not done

- `lightgbm` / `catboost` are still not installed, so the saved `.joblib` gatekeeper artifacts cannot
  be reloaded to re-verify their CV AUC. The wheel downloads fine; installing it is a dependency
  change nobody asked for, so the 0.672 figure remains a repo-doc claim rather than a re-measured one.
- The 2007-2026 chains that would make this a real backtest rather than a calibrated one still do not
  exist for free.
