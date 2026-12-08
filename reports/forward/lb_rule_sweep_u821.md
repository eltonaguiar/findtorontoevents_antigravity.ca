# Can a 21-bar rule clear the PIT gate?


Generated 2026-12-08T12:55:52+00:00 UTC · lookback **21 bars** · cost 10 bps · gate clustered t ≥ 2.69 · **64 candidates**, 64 with ≥24 trades and ≥24 clusters

Same universe and scoring as `pit_universe_check.md` (point-in-time S&P 500 membership, 821 priced constituents). Only the signal, breadth, hold and market gate vary; the lookback is fixed at 21 bars.

| signal | top_k | hold | market gate | n | mean % | raw t | clustered t | clusters | clears 2.69 |
|---|---|---|---|---|---|---|---|---|---|
| `resid` | 10 | 63 | yes | 2790 | 3.94 | 7.94 | **5.49** | 279 | YES |
| `ret` | 10 | 63 | yes | 2790 | 3.94 | 8.95 | **5.47** | 279 | YES |
| `resid` | 10 | 63 | no | 3710 | 4.2 | 7.31 | **5.16** | 371 | YES |
| `vol_adj` | 10 | 63 | yes | 2790 | 2.56 | 8.3 | **4.96** | 279 | YES |
| `resid` | 5 | 63 | yes | 1395 | 4.79 | 5.82 | **4.94** | 279 | YES |
| `ret` | 10 | 63 | no | 3710 | 4.08 | 7.46 | **4.88** | 371 | YES |
| `vol_adj` | 10 | 63 | no | 3709 | 2.41 | 8.47 | **4.83** | 371 | YES |
| `ret` | 5 | 63 | yes | 1395 | 4.1 | 6.04 | **4.47** | 279 | YES |
| `vol_adj` | 2 | 63 | yes | 558 | 3.41 | 4.85 | **4.26** | 279 | YES |
| `resid` | 5 | 63 | no | 1855 | 5.04 | 4.92 | **4.21** | 371 | YES |
| `vol_adj` | 2 | 63 | no | 741 | 3.09 | 4.75 | **4.2** | 371 | YES |
| `vol_adj` | 5 | 63 | yes | 1395 | 2.44 | 5.61 | **4.16** | 279 | YES |
| `vol_adj` | 5 | 63 | no | 1854 | 2.16 | 5.56 | **4.02** | 371 | YES |
| `ret` | 5 | 63 | no | 1855 | 4.52 | 4.71 | **3.87** | 371 | YES |
| `rev` | 5 | 63 | no | 1855 | 4.7 | 4.84 | **3.83** | 371 | YES |
| `rev` | 10 | 63 | no | 3710 | 3.63 | 6.37 | **3.81** | 371 | YES |
| `rev` | 10 | 63 | yes | 2790 | 2.72 | 4.67 | **3.44** | 279 | YES |
| `vol_adj` | 1 | 63 | yes | 279 | 3.64 | 3.31 | **3.31** | 279 | YES |
| `vol_adj` | 1 | 63 | no | 370 | 3.16 | 3.27 | **3.27** | 370 | YES |
| `rev` | 5 | 63 | yes | 1395 | 3.85 | 3.64 | **3.2** | 279 | YES |
| `rev` | 2 | 63 | no | 742 | 6.25 | 3.13 | **3.05** | 371 | YES |
| `ret` | 10 | 21 | yes | 2790 | 1.24 | 4.94 | **3.01** | 279 | YES |
| `resid` | 2 | 63 | yes | 558 | 4.87 | 2.89 | **2.88** | 279 | YES |
| `ret` | 2 | 63 | yes | 558 | 3.75 | 3.03 | **2.76** | 279 | YES |
| `rev` | 1 | 63 | no | 371 | 9.67 | 2.68 | **2.68** | 371 | no |
| `ret` | 10 | 21 | no | 3710 | 1.16 | 4.2 | **2.67** | 371 | no |
| `resid` | 10 | 21 | yes | 2790 | 0.98 | 4.42 | **2.65** | 279 | no |
| `resid` | 10 | 21 | no | 3710 | 1.05 | 3.98 | **2.58** | 371 | no |

## Multiplicity — read this before believing any row

* 64 cells were scored. Under an independence null about **0.23** clear 2.69 by chance; 24 did.
* They are not independent: the same trades are re-cut by breadth and hold, so treat the pass count as ONE structural signal, not as that many discoveries.
* The registered specs were never selected this way. Any row pursued from this sweep must be pre-registered and scored on trades that start after it.

## Verdict

**24 of 64 candidates clear the gate, and they are not scattered.** All 24 pass with hold=21, 63; 1 clear at hold=21, spanning top_k [10] (best 3.01). That ordering is what a structural effect looks like.

**Breadth, not horizon, is what was broken.** On the plain return signal at hold=63 the clustered t goes **1.69 -> 2.14 -> 3.87 -> 4.88** across top_k [1, 2, 5, 10] while the mean per trade FALLS (6.83% -> 4.08%). A t-stat that rises while the per-name edge shrinks is diversification, not a better prediction - monotone in breadth, so it is not one lucky cell.

**What this does not license.** The 64 cells are not 64 independent tests: they are one effect counted once per breadth and hold, which is why 24 passes is not 24 discoveries (an independence null would have predicted 0.23). k=10 was still chosen after seeing the grid, so the pre-registerable hypothesis is the MECHANISM - equal-weight breadth on the same signal - and it needs its own forward clock (24 trades starting after today) before it can be promoted.

PAPER ONLY.
