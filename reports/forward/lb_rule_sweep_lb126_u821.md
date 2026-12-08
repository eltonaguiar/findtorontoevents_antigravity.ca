# Can a 126-bar rule clear the PIT gate?


Generated 2026-12-08T13:28:21+00:00 UTC · lookback **126 bars** · cost 10 bps · gate clustered t ≥ 2.69 · **64 candidates**, 64 with ≥24 trades and ≥24 clusters

Same universe and scoring as `pit_universe_check.md` (point-in-time S&P 500 membership, 821 priced constituents). Only the signal, breadth, hold and market gate vary; the lookback is fixed at 126 bars.

| signal | top_k | hold | market gate | n | mean % | raw t | clustered t | clusters | clears 2.69 |
|---|---|---|---|---|---|---|---|---|---|
| `resid` | 5 | 63 | yes | 1395 | 7.01 | 7.9 | **6.41** | 279 | YES |
| `resid` | 10 | 63 | yes | 2790 | 5.17 | 9.72 | **6.27** | 279 | YES |
| `ret` | 5 | 63 | yes | 1395 | 6.39 | 8.53 | **6.26** | 279 | YES |
| `resid` | 5 | 63 | no | 1855 | 6.49 | 8.13 | **6.19** | 371 | YES |
| `ret` | 10 | 63 | yes | 2790 | 5.01 | 10.53 | **6.12** | 279 | YES |
| `ret` | 5 | 63 | no | 1855 | 5.74 | 8.66 | **6.05** | 371 | YES |
| `vol_adj` | 5 | 63 | no | 1855 | 4.37 | 8.15 | **5.9** | 371 | YES |
| `resid` | 10 | 63 | no | 3710 | 4.65 | 9.73 | **5.84** | 371 | YES |
| `ret` | 10 | 63 | no | 3710 | 4.42 | 10.53 | **5.82** | 371 | YES |
| `vol_adj` | 10 | 63 | no | 3710 | 3.44 | 10.16 | **5.75** | 371 | YES |
| `vol_adj` | 10 | 63 | yes | 2790 | 3.69 | 9.6 | **5.52** | 279 | YES |
| `ret` | 2 | 63 | no | 742 | 6.66 | 5.84 | **5.29** | 371 | YES |
| `ret` | 2 | 63 | yes | 558 | 7.06 | 5.63 | **5.15** | 279 | YES |
| `vol_adj` | 5 | 63 | yes | 1395 | 4.29 | 7.11 | **5.11** | 279 | YES |
| `vol_adj` | 2 | 63 | no | 742 | 5.47 | 5.57 | **4.98** | 371 | YES |
| `resid` | 2 | 63 | no | 742 | 8.06 | 5.02 | **4.71** | 371 | YES |
| `vol_adj` | 1 | 63 | no | 371 | 6.65 | 4.61 | **4.61** | 371 | YES |
| `resid` | 2 | 63 | yes | 558 | 8.09 | 4.59 | **4.4** | 279 | YES |
| `rev` | 10 | 63 | no | 3710 | 4.83 | 6.74 | **4.23** | 371 | YES |
| `vol_adj` | 2 | 63 | yes | 558 | 5.12 | 4.76 | **4.22** | 279 | YES |
| `vol_adj` | 1 | 63 | yes | 279 | 6.96 | 4.07 | **4.07** | 279 | YES |
| `vol_adj` | 5 | 21 | no | 1855 | 1.45 | 5.2 | **3.74** | 371 | YES |
| `resid` | 10 | 21 | yes | 2790 | 1.69 | 6.17 | **3.7** | 279 | YES |
| `rev` | 5 | 63 | no | 1855 | 5.64 | 4.36 | **3.67** | 371 | YES |
| `ret` | 1 | 63 | no | 371 | 6.6 | 3.63 | **3.63** | 371 | YES |
| `vol_adj` | 1 | 21 | no | 371 | 3.04 | 3.59 | **3.59** | 371 | YES |
| `resid` | 1 | 63 | no | 371 | 10.46 | 3.59 | **3.59** | 371 | YES |
| `vol_adj` | 5 | 21 | yes | 1395 | 1.66 | 5.07 | **3.58** | 279 | YES |

## Multiplicity — read this before believing any row

* 64 cells were scored. Under an independence null about **0.23** clear 2.69 by chance; 51 did.
* They are not independent: the same trades are re-cut by breadth and hold, so treat the pass count as ONE structural signal, not as that many discoveries.
* The registered specs were never selected this way. Any row pursued from this sweep must be pre-registered and scored on trades that start after it.

## Verdict

**51 of 64 candidates clear the gate, and they are not scattered.** All 51 pass with hold=21, 63; 22 clear at hold=21, spanning top_k [1, 2, 5, 10] (best 3.74). That ordering is what a structural effect looks like.

**Breadth, not horizon, is what was broken.** On the plain return signal at hold=63 the clustered t goes **3.63 -> 5.29 -> 6.05 -> 5.82** across top_k [1, 2, 5, 10] while the mean per trade FALLS (6.6% -> 4.42%). A t-stat that rises while the per-name edge shrinks is diversification, not a better prediction - but the progression is NOT monotone, so treat it as noise.

**What this does not license.** The 64 cells are not 64 independent tests: they are one effect counted once per breadth and hold, which is why 51 passes is not 51 discoveries (an independence null would have predicted 0.23). k=10 was still chosen after seeing the grid, so the pre-registerable hypothesis is the MECHANISM - equal-weight breadth on the same signal - and it needs its own forward clock (24 trades starting after today) before it can be promoted.

PAPER ONLY.
