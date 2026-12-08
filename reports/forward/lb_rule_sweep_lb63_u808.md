# Can a 63-bar rule clear the PIT gate?


Generated 2026-12-08T12:09:21+00:00 UTC · lookback **63 bars** · cost 10 bps · gate clustered t ≥ 2.69 · **64 candidates**, 64 with ≥24 trades and ≥24 clusters

Same universe and scoring as `pit_universe_check.md` (point-in-time S&P 500 membership, 808 priced constituents). Only the signal, breadth, hold and market gate vary; the lookback is fixed at 63 bars.

| signal | top_k | hold | market gate | n | mean % | raw t | clustered t | clusters | clears 2.69 |
|---|---|---|---|---|---|---|---|---|---|
| `resid` | 10 | 63 | yes | 2790 | 5.6 | 10.6 | **7.59** | 279 | YES |
| `ret` | 10 | 63 | yes | 2790 | 5.29 | 11.05 | **7.08** | 279 | YES |
| `resid` | 10 | 63 | no | 3710 | 5.12 | 11.06 | **7.07** | 371 | YES |
| `ret` | 10 | 63 | no | 3710 | 4.65 | 10.93 | **6.52** | 371 | YES |
| `vol_adj` | 10 | 63 | yes | 2790 | 3.56 | 10.13 | **6.45** | 279 | YES |
| `ret` | 5 | 63 | yes | 1395 | 5.9 | 7.79 | **6.09** | 279 | YES |
| `resid` | 5 | 63 | no | 1855 | 5.61 | 7.38 | **5.96** | 371 | YES |
| `resid` | 5 | 63 | yes | 1395 | 6.04 | 6.85 | **5.9** | 279 | YES |
| `ret` | 5 | 63 | no | 1855 | 5.25 | 7.78 | **5.81** | 371 | YES |
| `vol_adj` | 5 | 63 | yes | 1395 | 3.86 | 7.6 | **5.74** | 279 | YES |
| `vol_adj` | 10 | 63 | no | 3710 | 3.07 | 9.45 | **5.58** | 371 | YES |
| `ret` | 2 | 63 | yes | 558 | 6.99 | 5.06 | **5.03** | 279 | YES |
| `vol_adj` | 5 | 63 | no | 1855 | 3.14 | 6.86 | **4.97** | 371 | YES |
| `ret` | 2 | 63 | no | 742 | 5.8 | 4.83 | **4.7** | 371 | YES |
| `resid` | 10 | 21 | yes | 2790 | 2.11 | 7.21 | **4.67** | 279 | YES |
| `ret` | 10 | 21 | yes | 2790 | 2.05 | 6.98 | **4.37** | 279 | YES |
| `resid` | 2 | 63 | yes | 558 | 7.9 | 4.32 | **4.36** | 279 | YES |
| `rev` | 10 | 63 | no | 3710 | 4.59 | 6.59 | **4.3** | 371 | YES |
| `resid` | 2 | 63 | no | 742 | 6.46 | 4.3 | **4.24** | 371 | YES |
| `resid` | 10 | 21 | no | 3710 | 1.7 | 6.79 | **4.23** | 371 | YES |
| `vol_adj` | 2 | 63 | yes | 558 | 4.22 | 4.37 | **3.94** | 279 | YES |
| `resid` | 5 | 21 | yes | 1395 | 2.41 | 4.89 | **3.87** | 279 | YES |
| `rev` | 10 | 63 | yes | 2790 | 3.14 | 5.13 | **3.85** | 279 | YES |
| `ret` | 5 | 21 | yes | 1395 | 2.5 | 4.98 | **3.81** | 279 | YES |
| `resid` | 5 | 21 | no | 1855 | 2.0 | 4.84 | **3.74** | 371 | YES |
| `ret` | 10 | 21 | no | 3710 | 1.5 | 6.04 | **3.69** | 371 | YES |
| `ret` | 1 | 63 | yes | 279 | 8.47 | 3.65 | **3.65** | 279 | YES |
| `resid` | 2 | 21 | yes | 558 | 3.84 | 3.7 | **3.51** | 279 | YES |

## Multiplicity — read this before believing any row

* 64 cells were scored. Under an independence null about **0.23** clear 2.69 by chance; 43 did.
* They are not independent: the same trades are re-cut by breadth and hold, so treat the pass count as ONE structural signal, not as that many discoveries.
* The registered specs were never selected this way. Any row pursued from this sweep must be pre-registered and scored on trades that start after it.

## Verdict

**43 of 64 candidates clear the gate, and they are not scattered.** All 43 pass with hold=21, 63; 15 clear at hold=21, spanning top_k [1, 2, 5, 10] (best 4.67). That ordering is what a structural effect looks like.

**Breadth, not horizon, is what was broken.** On the plain return signal at hold=63 the clustered t goes **3.12 -> 4.7 -> 5.81 -> 6.52** across top_k [1, 2, 5, 10] while the mean per trade FALLS (6.09% -> 4.65%). A t-stat that rises while the per-name edge shrinks is diversification, not a better prediction - monotone in breadth, so it is not one lucky cell.

**What this does not license.** The 64 cells are not 64 independent tests: they are one effect counted once per breadth and hold, which is why 43 passes is not 43 discoveries (an independence null would have predicted 0.23). k=10 was still chosen after seeing the grid, so the pre-registerable hypothesis is the MECHANISM - equal-weight breadth on the same signal - and it needs its own forward clock (24 trades starting after today) before it can be promoted.

PAPER ONLY.
