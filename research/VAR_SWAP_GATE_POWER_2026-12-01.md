# Can 238 months ever detect a variance-premium gate?

**Date:** 2026-12-01
**Question:** the gate search found nothing. Is that because no gate works, or because the sample cannot
resolve a gate that does?

**Answer:** the sample cannot resolve a realistic gate. This is a power problem, not a search problem.

## The numbers

- 238 months, 2007-01-31 to 2026-10-30
- unconditional premium **5.411%/month**, standard deviation **32.004%**
- annualised Sharpe 0.586

A 50/50 split of these months has a standard error of **4.15%** on the difference in means.
The smallest lift detectable at 80% power is therefore **11.62%/month** at alpha 0.05,
and **15.26%/month** once the search over eleven candidates is corrected.

That corrected figure is larger than the entire premium of 5.411%/month. The
search could only ever have found a gate that **more than doubles** the strategy's expected return.

## Per-gate minimum detectable effect (Bonferroni, 80% power)

| Gate | months selected | share | MDE at alpha 0.05 | MDE Bonferroni | as multiple of premium |
|---|---|---|---|---|---|
| v2_sealed | 116 | 48.7 | 11.63 | **15.27** | 2.82x |
| vrp_positive | 201 | 84.5 | 16.04 | **21.06** | 3.89x |
| vrp_pct_only | 129 | 54.2 | 11.67 | **15.32** | 2.83x |
| vix_cap | 156 | 65.5 | 12.23 | **16.06** | 2.97x |
| vix_floor | 82 | 34.5 | 12.23 | **16.06** | 2.97x |
| contango | 208 | 87.4 | 17.51 | **22.99** | 4.25x |
| contango_strong | 161 | 67.6 | 12.42 | **16.31** | 3.01x |
| har_vrp | 84 | 35.3 | 12.16 | **15.97** | 2.95x |
| rv_falling | 131 | 55.0 | 11.68 | **15.34** | 2.84x |
| vix_term_level | 151 | 63.4 | 12.07 | **15.85** | 2.93x |

## What sample would be needed

For a gate delivering **1.5%/month** over the unconditional premium:

| | months | years |
|---|---|---|
| alpha 0.05, one test | 7,146 | 595.5 |
| alpha 0.05/11, Bonferroni | 12,320 | 1026.7 |

Available: **238 months**. The Bonferroni requirement is **51.8x**
the data that exists, and it cannot be manufactured — monthly variance swaps only print twelve observations
a year, and SPX options do not go back further in usable form.

## Monte Carlo power, with the eleven-way search included

A known lift is planted on the months selected by `contango` (the best raw-p
gate from the search), then the full eleven-gate search is run on each simulated series. Detection means
any gate clearing Bonferroni at 0.05. 400 simulations per row.

| planted lift (%/month) | power |
|---|---|
| 0.0 | 5.5 |
| 1.5 | 3.8 |
| 3.0 | 5.5 |
| 5.0 | 5.2 |
| 10.0 | 15.5 |
| 15.0 | 37.5 |

The 0.00 row is the validity check: a correctly sized test rejects about 5% of the time under the null.

## Verdict

No tested lift reaches 80% power on 238 months.

**Consequence for the programme:** stop searching for a variance-premium gate on this data. Not because
the search was done badly, but because the object being searched for is smaller than the resolution of
the instrument. The correct implementation is to sell the premium unconditionally and size for the tail -
which is what the sizing study already recommended (8.86%/yr at a -50% additive drawdown, versus 2.06%
for the put spread at measured credit).

A gate can still be justified on **risk** grounds (avoid selling into a vol spike) without claiming
**selection** grounds. Those are different claims and only the first is supportable here.
