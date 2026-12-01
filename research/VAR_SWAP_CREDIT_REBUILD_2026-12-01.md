# Put spread credit rebuilt from 168 measured chains

Window **2007-01-31 -> 2026-10-30**, 238 months where both
structures could be struck. Returns per dollar of posted capital, identical entry dates, no month
filled or dropped.

## The measurement the previous report leaned on

The last comparison re-priced the spread at `credit_scale = 0.7032`, from one live chain on one day.
All 168 measured chains (2024-06-03 -> 2025-03-13) give:

| statistic | value |
|---|---|
| median executable / modelled credit | 0.5653 |
| p10 / p90 of that ratio | 0.4844 / 0.6576 |
| median model overstatement | **76.9%** |
| overstatement on the single day used before | 42.2% |
| measured days with a milder overstatement than that | **8 of 168** (4.8%) |
| mildest / worst measured day | 1.2656 / 3.1466 |

Only 8 of the 168 measured days (4.8%) had a milder overstatement than the snapshot's 42.2%. The observed range runs from 1.2656 (26.6% too generous, the mildest chain in the sample) to 3.1466 (214.7% too generous, the worst), so the snapshot sat in the favourable tail of a distribution whose centre is 1.7691.

Every "measured" number in the previous report therefore still overstates the spread's credit, and
this report replaces the constant with the distribution.

## Can the haircut move with the surface?

`real/prereg = 0.9507 + 0.00356*VIX + -0.00287*SKEW`,
R^2 **0.2625**, residual sd 0.06419, n 168. Correlation with SKEW -0.479,
with VIX 0.267. The sign is the intuitive one - a richer skew index means a more
expensive wing, so a smaller fraction of the modelled credit is actually collectable - but the fit
explains a quarter of the variation. It is offered as a sensitivity, not an improvement: the
calibration window is nine months (11.9-38.6 VIX,
128.7-183.1 SKEW) and 61.8% of the
backtest's months fall outside it. Predictions are clipped to the measured p1/p99 ratio.

## All months

| metric | var swap | spread modelled | spread 1-day 0.703 | spread 168d median 0.565 | spread VIX/SKEW fit | spread p10 bound 0.484 |
|---|---|---|---|---|---|---|
| mean month % | 5.411 | 5.539 | 2.411 | 0.958 | 1.841 | 0.105 |
| annual % | 64.93 | 66.47 | 28.94 | 11.49 | 22.1 | 1.26 |
| Sharpe | 0.586 | 1.179 | 0.513 | 0.204 | 0.392 | 0.022 |
| additive MDD % | -366.21 | -176.65 | -224.71 | -279.31 | -233.6 | -325.73 |
| hit rate % | 80.3 | 89.5 | 89.1 | 89.1 | 89.1 | 89.1 |
| best month % | 30.55 | 10.53 | 7.39 | 5.93 | 7.79 | 5.07 |
| worst month % | -227.17 | -85.52 | -88.64 | -90.09 | -89.93 | -90.94 |
| mean worst 5% % | -110.71 | -59.03 | -62.15 | -63.61 | -62.63 | -64.46 |
| months losing >100% | 7 | 0 | 0 | 0 | 0 | 0 |
| recovery months | 67.7 | 31.9 | 93.2 | 291.7 | 126.9 | 3100.4 |

## Out-of-sample only (2020-01-01 onwards, 82 months)

| metric | var swap | spread modelled | spread 1-day 0.703 | spread 168d median 0.565 | spread VIX/SKEW fit | spread p10 bound 0.484 |
|---|---|---|---|---|---|---|
| mean month % | 5.667 | 5.317 | 2.187 | 0.732 | 1.305 | -0.121 |
| annual % | 68.0 | 63.8 | 26.24 | 8.78 | 15.67 | -1.46 |
| Sharpe | 0.685 | 1.309 | 0.539 | 0.18 | 0.322 | -0.03 |
| additive MDD % | -154.41 | -84.29 | -109.07 | -127.85 | -112.6 | -144.44 |
| hit rate % | 80.5 | 85.4 | 85.4 | 85.4 | 85.4 | 85.4 |
| best month % | 28.2 | 10.53 | 7.39 | 5.93 | 7.79 | 5.07 |
| worst month % | -154.41 | -54.85 | -57.98 | -59.44 | -58.85 | -60.29 |
| mean worst 5% % | -98.51 | -45.99 | -49.12 | -50.58 | -49.86 | -51.43 |
| months losing >100% | 2 | 0 | 0 | 0 | 0 | 0 |
| recovery months | 27.2 | 15.9 | 49.9 | 174.7 | 86.3 | None |

## Paired difference (var swap minus spread)

| credit assumption | mean diff/month % | median diff % | NW t | var swap wins % |
|---|---|---|---|---|
| modelled | -0.128 | 5.104 | -0.074 | 68.1 |
| single day 0.703 | 2.999 | 8.202 | 1.728 | 73.5 |
| 168d median 0.565 | 4.453 | 9.643 | 2.565 | 75.6 |
| VIX/SKEW fit | 3.569 | 8.885 | 2.044 | 74.8 |
| p10 bound 0.484 | 5.306 | 10.496 | 3.056 | 76.5 |

## What this says

**The spread's premium was the pricing model.** At the modelled credit the spread earns
5.539% a month with a Sharpe of
1.179. Charge it the credit that 168 real chains say it could
actually collect and the mean month falls to 0.958% and the
Sharpe to 0.204 - a fifth of the modelled edge, and below the
variance swap's 0.586. At the pessimistic decile
(0.105% a month, Sharpe
0.022) the premium is gone. It was not a risk premium the seller
harvested; it was a price the model invented and the market did not pay.

**What survives is the payoff shape, and only that.** Against every credit assumption the spread keeps
a bounded worst month (-90.09% at the median versus
-227.17% for the swap) and never loses more than the stake
(0 months over 100% versus
7). That is a property of the structure, not of the
market, and it costs roughly the whole premium to own.

**Neither is money-ready, and the choice between them is now clear.** The variance swap carries the
premium but an unbounded left tail; the put spread caps the tail and gives up the premium. Sizing the
swap down to the spread's worst month is the only structure that keeps both, and that is a sizing
question this file does not answer.

**The previous report's conclusion is directionally unchanged and quantitatively too kind.** It said
the spread's Sharpe advantage was inflated credit and that the swap wins most months at measured
credit; at the distribution median the swap wins 75.6% of
months, up from 73.5% on the single-day ratio.

## Provenance

Generated by `tools/research/varswap_credit_rebuild.py`. The credit distribution is computed from
`per_day` in `research/SPX_CHAIN_REPRICING_2026-11-30.json` (168 real CBOE chains, executable prices:
short leg at bid, wing at ask). The variance swap uses the sealed engine with dealer spread
0.75 vol pts and capital 1.5x K_eff; the put spread uses
`vrp_forward.put_spread_trades` with the prereg's +2/+5 skew and the credit scale named in each column.
In-sample means entries on or before 2019-12-31. Every number above is read from
`research/VAR_SWAP_CREDIT_REBUILD_2026-12-01.json`.
