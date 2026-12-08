# Can a 126-bar rule clear the PIT gate?


Generated 2026-12-08T12:09:55+00:00 UTC · lookback **126 bars** · cost 10 bps · gate clustered t ≥ 2.69 · **64 candidates**, 64 with ≥24 trades and ≥24 clusters

Same universe and scoring as `pit_universe_check.md` (point-in-time S&P 500 membership, 808 priced constituents). Only the signal, breadth, hold and market gate vary; the lookback is fixed at 126 bars.

| signal | top_k | hold | market gate | n | mean % | raw t | clustered t | clusters | clears 2.69 |
|---|---|---|---|---|---|---|---|---|---|
| `resid` | 5 | 63 | yes | 1395 | 7.15 | 8.06 | **6.57** | 279 | YES |
| `ret` | 5 | 63 | yes | 1395 | 6.59 | 8.82 | **6.52** | 279 | YES |
| `resid` | 5 | 63 | no | 1855 | 6.54 | 8.23 | **6.33** | 371 | YES |
| `resid` | 10 | 63 | yes | 2790 | 5.17 | 9.76 | **6.29** | 279 | YES |
| `ret` | 5 | 63 | no | 1855 | 5.82 | 8.85 | **6.25** | 371 | YES |
| `vol_adj` | 5 | 63 | no | 1855 | 4.54 | 8.58 | **6.24** | 371 | YES |
| `ret` | 10 | 63 | yes | 2790 | 5.11 | 10.75 | **6.22** | 279 | YES |
| `ret` | 10 | 63 | no | 3710 | 4.48 | 10.74 | **5.93** | 371 | YES |
| `vol_adj` | 10 | 63 | no | 3710 | 3.53 | 10.43 | **5.89** | 371 | YES |
| `resid` | 10 | 63 | no | 3710 | 4.62 | 9.73 | **5.87** | 371 | YES |
| `vol_adj` | 10 | 63 | yes | 2790 | 3.79 | 9.85 | **5.64** | 279 | YES |
| `vol_adj` | 5 | 63 | yes | 1395 | 4.47 | 7.45 | **5.34** | 279 | YES |
| `ret` | 2 | 63 | no | 742 | 6.82 | 5.8 | **5.29** | 371 | YES |
| `ret` | 2 | 63 | yes | 558 | 7.33 | 5.55 | **5.11** | 279 | YES |
| `vol_adj` | 2 | 63 | no | 742 | 5.44 | 5.58 | **5.02** | 371 | YES |
| `resid` | 2 | 63 | no | 742 | 8.46 | 5.19 | **4.89** | 371 | YES |
| `vol_adj` | 1 | 63 | no | 371 | 6.61 | 4.59 | **4.59** | 371 | YES |
| `resid` | 2 | 63 | yes | 558 | 8.61 | 4.76 | **4.57** | 279 | YES |
| `vol_adj` | 2 | 63 | yes | 558 | 5.24 | 4.89 | **4.33** | 279 | YES |
| `rev` | 10 | 63 | no | 3710 | 4.77 | 6.65 | **4.21** | 371 | YES |
| `vol_adj` | 1 | 63 | yes | 279 | 6.98 | 4.09 | **4.09** | 279 | YES |
| `vol_adj` | 5 | 21 | no | 1855 | 1.5 | 5.38 | **3.79** | 371 | YES |
| `vol_adj` | 10 | 21 | yes | 2790 | 1.39 | 6.55 | **3.73** | 279 | YES |
| `vol_adj` | 1 | 21 | no | 371 | 3.16 | 3.72 | **3.72** | 371 | YES |
| `ret` | 1 | 63 | no | 371 | 6.66 | 3.7 | **3.7** | 371 | YES |
| `resid` | 10 | 21 | yes | 2790 | 1.68 | 6.18 | **3.68** | 279 | YES |
| `resid` | 1 | 63 | no | 371 | 10.59 | 3.64 | **3.64** | 371 | YES |
| `resid` | 5 | 21 | yes | 1395 | 2.18 | 4.82 | **3.61** | 279 | YES |

## Multiplicity — read this before believing any row

* 64 cells were scored. Under an independence null about **0.23** clear 2.69 by chance; 50 did.
* They are not independent: the same trades are re-cut by breadth and hold, so treat the pass count as ONE structural signal, not as that many discoveries.
* The registered specs were never selected this way. Any row pursued from this sweep must be pre-registered and scored on trades that start after it.

## Verdict

**50 of 64 candidates clear the gate, and they are not scattered.** All 50 pass with hold=21, 63; 22 clear at hold=21, spanning top_k [1, 2, 5, 10] (best 3.79). That ordering is what a structural effect looks like.

**Breadth, not horizon, is what was broken.** On the plain return signal at hold=63 the clustered t goes **3.7 -> 5.29 -> 6.25 -> 5.93** across top_k [1, 2, 5, 10] while the mean per trade FALLS (6.66% -> 4.48%). A t-stat that rises while the per-name edge shrinks is diversification, not a better prediction - but the progression is NOT monotone, so treat it as noise.

**What this does not license.** The 64 cells are not 64 independent tests: they are one effect counted once per breadth and hold, which is why 50 passes is not 50 discoveries (an independence null would have predicted 0.23). k=10 was still chosen after seeing the grid, so the pre-registerable hypothesis is the MECHANISM - equal-weight breadth on the same signal - and it needs its own forward clock (24 trades starting after today) before it can be promoted.

PAPER ONLY.
