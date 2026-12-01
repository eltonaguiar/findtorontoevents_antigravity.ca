# Implied vol vs HAR for the variance swap sizing signal

**Date:** 2026-12-01
**Question:** NB14 found implied vol beat HAR on crypto. Does it beat HAR for the variance the SPX swap
settles against?

**Answer:** IMPLIED WINS - the market's own forecast beats the HAR regression on both metrics.

## Out-of-sample, 177 months, walk-forward (2012-01-31 to 2026-10-30)

Target is realised variance in vol-points squared; HAR coefficients are refitted each month on data
available before that month.

| model | R^2 | QLIKE | mean forecast vol |
|---|---|---|---|
| har | -0.0984 | 0.6293 | 13.14 |
| implied | -0.0726 | 0.5255 | 17.09 |
| rv_naive | -0.5633 | 0.6486 | 14.0 |
| har_plus_implied | -0.0101 | 0.4964 | 15.39 |

Mean realised vol over the same window: 14.14.

## Reading

- Best by R^2: **har_plus_implied**. Best by QLIKE: **har_plus_implied**.
- `implied` is the VIX at entry squared - the market's forecast of the month being sold.
- `har_plus_implied` is an equal-weight variance average, the standard forecast combination.

The economically interesting comparison is `implied` vs `har`. If implied wins, the sizing signal should
be the market's forecast, and the premium is more honestly described as the market pricing variance above
its own expectation rather than a regression finding mispricing.

## Caveat

A forecast race is not a trading test. A better forecast improves sizing and improves any gate that
depends on "expected realised variance vs strike" (the `har_vrp` gate). It does not create a selection
edge, and the power study (`VAR_SWAP_GATE_POWER_2026-12-01.md`) bounds what any gate could show on 238
months regardless of forecast quality.
