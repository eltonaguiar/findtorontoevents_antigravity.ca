# Can a 63-bar rule clear the PIT gate?


Generated 2026-12-08T13:12:22+00:00 UTC · lookback **63 bars** · cost 10 bps · gate clustered t ≥ 2.69 · **64 candidates**, 64 with ≥24 trades and ≥24 clusters

Same universe and scoring as `pit_universe_check.md` (point-in-time S&P 500 membership, 821 priced constituents). Only the signal, breadth, hold and market gate vary; the lookback is fixed at 63 bars.

| signal | top_k | hold | market gate | n | mean % | raw t | clustered t | clusters | clears 2.69 |
|---|---|---|---|---|---|---|---|---|---|
| `resid` | 10 | 63 | yes | 2790 | 5.53 | 10.5 | **7.59** | 279 | YES |
| `resid` | 10 | 63 | no | 3710 | 5.15 | 11.15 | **7.12** | 371 | YES |
| `ret` | 10 | 63 | yes | 2790 | 5.15 | 10.78 | **6.88** | 279 | YES |
| `vol_adj` | 10 | 63 | yes | 2790 | 3.51 | 9.94 | **6.41** | 279 | YES |
| `ret` | 10 | 63 | no | 3710 | 4.56 | 10.73 | **6.35** | 371 | YES |
| `ret` | 5 | 63 | yes | 1395 | 5.57 | 7.4 | **5.81** | 279 | YES |
| `resid` | 5 | 63 | no | 1855 | 5.34 | 7.02 | **5.68** | 371 | YES |
| `resid` | 5 | 63 | yes | 1395 | 5.72 | 6.51 | **5.64** | 279 | YES |
| `vol_adj` | 5 | 63 | yes | 1395 | 3.81 | 7.5 | **5.63** | 279 | YES |
| `vol_adj` | 10 | 63 | no | 3709 | 3.04 | 9.32 | **5.53** | 371 | YES |
| `ret` | 5 | 63 | no | 1855 | 4.95 | 7.35 | **5.49** | 371 | YES |
| `vol_adj` | 5 | 63 | no | 1854 | 3.21 | 6.96 | **5.02** | 371 | YES |
| `ret` | 2 | 63 | yes | 558 | 6.78 | 4.93 | **4.85** | 279 | YES |
| `resid` | 10 | 21 | yes | 2790 | 2.07 | 7.08 | **4.63** | 279 | YES |
| `ret` | 2 | 63 | no | 742 | 5.7 | 4.76 | **4.58** | 371 | YES |
| `resid` | 10 | 21 | no | 3710 | 1.73 | 6.91 | **4.32** | 371 | YES |
| `ret` | 10 | 21 | yes | 2790 | 2.01 | 6.83 | **4.31** | 279 | YES |
| `rev` | 10 | 63 | no | 3710 | 4.61 | 6.61 | **4.3** | 371 | YES |
| `resid` | 2 | 63 | yes | 558 | 7.78 | 4.27 | **4.29** | 279 | YES |
| `resid` | 2 | 63 | no | 742 | 6.3 | 4.21 | **4.13** | 371 | YES |
| `ret` | 1 | 63 | yes | 279 | 8.92 | 3.89 | **3.89** | 279 | YES |
| `rev` | 10 | 63 | yes | 2790 | 3.17 | 5.16 | **3.83** | 279 | YES |
| `vol_adj` | 2 | 63 | yes | 558 | 4.09 | 4.24 | **3.81** | 279 | YES |
| `ret` | 5 | 21 | yes | 1395 | 2.4 | 4.75 | **3.71** | 279 | YES |
| `resid` | 5 | 21 | yes | 1395 | 2.28 | 4.59 | **3.7** | 279 | YES |
| `ret` | 10 | 21 | no | 3710 | 1.46 | 5.87 | **3.6** | 371 | YES |
| `resid` | 5 | 21 | no | 1855 | 1.92 | 4.6 | **3.6** | 371 | YES |
| `rev` | 5 | 63 | no | 1855 | 4.74 | 4.59 | **3.49** | 371 | YES |

## Multiplicity — read this before believing any row

* 64 cells were scored. Under an independence null about **0.23** clear 2.69 by chance; 44 did.
* They are not independent: the same trades are re-cut by breadth and hold, so treat the pass count as ONE structural signal, not as that many discoveries.
* The registered specs were never selected this way. Any row pursued from this sweep must be pre-registered and scored on trades that start after it.

## Verdict

**44 of 64 candidates clear the gate, and they are not scattered.** All 44 pass with hold=21, 63; 15 clear at hold=21, spanning top_k [1, 2, 5, 10] (best 4.63). That ordering is what a structural effect looks like.

**Breadth, not horizon, is what was broken.** On the plain return signal at hold=63 the clustered t goes **3.32 -> 4.58 -> 5.49 -> 6.35** across top_k [1, 2, 5, 10] while the mean per trade FALLS (6.42% -> 4.56%). A t-stat that rises while the per-name edge shrinks is diversification, not a better prediction - monotone in breadth, so it is not one lucky cell.

**What this does not license.** The 64 cells are not 64 independent tests: they are one effect counted once per breadth and hold, which is why 44 passes is not 44 discoveries (an independence null would have predicted 0.23). k=10 was still chosen after seeing the grid, so the pre-registerable hypothesis is the MECHANISM - equal-weight breadth on the same signal - and it needs its own forward clock (24 trades starting after today) before it can be promoted.

PAPER ONLY.
