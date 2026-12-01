# H-201: the long-short spread and the beta regression — verdict NO-GO

**Date:** 2026-12-01
**Tool:** `tools/research/h201_spread_beta.py`
**Report:** `research/H201_SPREAD_BETA_2026-12-01.md` (+ `.json`)
**Tests:** `tests/test_h201_spread_beta.py` (8 passing)

## What was claimed

H-201 (`xsmom_top3_6m`: 126-day cross-sectional momentum, top-3 of 10
mega-caps, 21-day rebalance, 10 bp per unit turnover, SPY benchmark) is described
in `reports/hypothesis_registry.json` as *"the one cell of 29 declared that
clears every gate"*, with a headline of **+6.353 bp/day excess vs SPY** and
**CI-LB +7.246 bp/day**, DSR 0.9469 at 29 trials.

## What was tested

Two things the estate had never actually tested:

1. **Beta regression** — `r_strategy = alpha + beta * r_SPY + e` with
   Newey-West HAC standard errors at lag 21 (the rebalance period, which is what
   makes the residual autocorrelated). A raw difference of means cannot separate
   alpha from beta; this can.
2. **The long-short spread** — top-3 minus bottom-3, dollar-neutral by
   construction, re-measured with block-bootstrap CI at block 21 as well as the
   original block 5.

Both books are built by the harness's own `xsmom` / `xsmom_ls`, on the same
cached data, with the registered parameters unchanged.

## Result

| book | alpha (bp/day) | alpha 95% CI | beta | beta 95% CI | R² |
|---|---|---|---|---|---|
| H-201 long-only top-3 | +5.256 | [+1.921, +8.592] | 1.092 | [1.005, 1.180] | 0.529 |
| H-226 long-short top-3/bottom-3 | +1.746 | [−0.879, +4.371] | 0.008 | [−0.059, 0.074] | 0.000 |

Long-short spread, block-21 CI-LB: **−0.795** at 10 bp, **−1.059** at 20 bp,
**−1.303** at 30 bp. Turnover 0.599 `sum|Δw|` per rebalance × 12/yr = 72 bp/yr
drag.

**Verdict: NO-GO.** Three gates fail: `G_spread_alpha`,
`G_spread_survives_2x_cost`, `G_multiplicity`.

## The two things this settles

**The "merely leveraged" charge fails.** The long-only book's alpha is +5.256
bp/day with a CI excluding zero, and beta is 1.09 with a CI of [1.005, 1.180] —
not materially above 1. So the peer objection ("alpha CI contains zero while
beta > 1 ⇒ leverage") does not hold. The long-only H-201 does carry alpha
against SPY.

**But it is not certifiable and its neutral version is flat.** The beta-free
form has alpha +1.746 bp/day whose CI includes zero. And at the **120 trials the
2026-11-23 run actually declared**, the observed daily Sharpe of 0.0736 sits
below the expected maximum of the search that produced it (0.0901), giving
**DSR 0.1585**. Even at the peer note's assumed 29 trials the DSR is 0.5499, not
0.9469.

## Two registry arithmetic errors

1. **"CI-LB +7.246 bp/day" is the CI of the RAW mean, not of the excess.** The
   raw mean is +11.521 bp/day and 7.246 is its lower bound. The excess is
   +5.784 bp/day with a block-21 CI of [2.504, 8.989]. Quoting the raw cell's CI
   as evidence for the excess overstates it.
2. **The DSR of 0.9469 assumes 29 trials; the run declared 120.** At 120 trials
   the expected-max Sharpe bar is 0.0901 and the DSR is 0.1585. The 0.9469 figure
   cannot be reproduced from the declared inputs at either trial count.

## What would change the verdict

Only the long-short gate matters for alpha: a top-3/bottom-3 spread with a
positive cost-adjusted CI-LB. On this 10-name universe it is −0.80 bp/day. H-236
already refuted the 44-name PIT version, so the universe is not the fix.

## Verification

```
python3 tools/research/h201_spread_beta.py       # regenerates both artifacts
python3 -m pytest tests/test_h201_spread_beta.py -q
```

- 8 tests pass, covering: beta recovery, alpha CI covering zero for pure-beta
  data, HAC widening the SE under AR(1) errors, HAC ≈ iid under white noise, R²
  bounds, expected-max-Sharpe monotonicity in trial count, DSR monotonicity in
  the bar, and the turnover accounting (including the opening-position
  regression).
- Cross-check: the DSR computed here (0.1585) matches the value the original
  harness reported for the same cell (0.1561) to within the difference in the
  Sharpe-dispersion estimate (39 persisted cells here vs 120 declared).
