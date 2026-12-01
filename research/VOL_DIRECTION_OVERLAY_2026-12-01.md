# Delta-hedged vol-direction overlay: does it clear Sharpe 1.0?

**Date:** 2026-12-01
**Answer:** **CLEARS - ['threshold_0bp_volpts', 'threshold_2bp_volpts', 'threshold_5bp_volpts', 'threshold_10bp_volpts', 'always_short_benchmark'] reach Sharpe 1.0**

## Panel A — what an ATM straddle actually costs (real chains)

168 chain days, 336 legs, strike nearest spot:

- median straddle round-trip spread: **1.01% of premium**
  (IQR 0.818%–1.218%)
- median single-leg spread: 1.01% of mid

This is the number the review was right to demand. It is small — roughly 1-2% of premium per round trip —
which means the overlay is not killed by option spread. It is killed (or not) by the signal.

## Panel B — the overlay itself

191 monthly cycles, 2004-04-30 to 2026-09-30.
Delta-hedged ATM straddle, daily rehedge, costs = measured entry spread + futures spread per rehedge.

- mean gap (HAR forecast − implied): **-3.422 vol points**
- HAR below implied in **83.8%** of months
- mean gross return: -9.41% per month
- mean cost: 1.023% per month

| variant | months traded | mean net %/mo | Sharpe | hit |
|---|---|---|---|---|
| threshold_0bp_volpts | 191 | 5.7726 | 1.346 | 0.754 |
| threshold_2bp_volpts | 190 | 6.0711 | 1.47 | 0.758 |
| threshold_5bp_volpts | 190 | 6.0711 | 1.47 | 0.758 |
| threshold_10bp_volpts | 188 | 6.1099 | 1.485 | 0.761 |
| always_short_benchmark | 191 | 8.3868 | 2.177 | 0.838 |

## Reading

The gap is the whole story. HAR sits below implied in 83.8% of
months, so a rule of "long if HAR > implied, short otherwise" is short variance almost always. That is not a
direction overlay; it is the unconditional short-variance trade, and its result should be read as such.

The threshold variants are the real test of timing: requiring a minimum gap before trading is the only way
to ask whether the forecast knows anything the implied does not. Compare each to
`always_short_benchmark`, which is the same trade with no signal at all.

## Caveat

The P&L is the gamma identity, not a fill-by-fill option simulation. It is exact for continuous rehedging
and overstates the value of hedging when gaps are large; real discrete hedging would add noise in both
directions. The entry cost is measured; the rehedge cost is modelled at a half-tick per unit of delta
change, which is the standard approximation and is small relative to the entry spread.
