# Can a 21-bar rule clear the PIT gate?


Generated 2026-12-08T12:09:01+00:00 UTC · lookback **21 bars** · cost 10 bps · gate clustered t ≥ 2.69 · **64 candidates**, 64 with ≥24 trades and ≥24 clusters

Same universe and scoring as `pit_universe_check.md` (point-in-time S&P 500 membership, 808 priced constituents). Only the signal, breadth, hold and market gate vary; the lookback is fixed at 21 bars.

| signal | top_k | hold | market gate | n | mean % | raw t | clustered t | clusters | clears 2.69 |
|---|---|---|---|---|---|---|---|---|---|
| `resid` | 10 | 63 | yes | 2790 | 4.04 | 8.15 | **5.68** | 279 | YES |
| `ret` | 10 | 63 | yes | 2790 | 3.92 | 8.95 | **5.45** | 279 | YES |
| `resid` | 10 | 63 | no | 3710 | 4.38 | 7.59 | **5.35** | 371 | YES |
| `vol_adj` | 10 | 63 | yes | 2790 | 2.6 | 8.44 | **5.01** | 279 | YES |
| `resid` | 5 | 63 | yes | 1395 | 4.82 | 5.82 | **4.94** | 279 | YES |
| `vol_adj` | 10 | 63 | no | 3710 | 2.44 | 8.62 | **4.91** | 371 | YES |
| `ret` | 10 | 63 | no | 3710 | 4.04 | 7.4 | **4.83** | 371 | YES |
| `ret` | 5 | 63 | yes | 1395 | 4.21 | 6.18 | **4.6** | 279 | YES |
| `vol_adj` | 2 | 63 | yes | 558 | 3.45 | 4.92 | **4.3** | 279 | YES |
| `resid` | 5 | 63 | no | 1855 | 5.13 | 4.99 | **4.26** | 371 | YES |
| `vol_adj` | 5 | 63 | yes | 1395 | 2.52 | 5.69 | **4.22** | 279 | YES |
| `vol_adj` | 2 | 63 | no | 742 | 3.02 | 4.69 | **4.15** | 371 | YES |
| `ret` | 5 | 63 | no | 1855 | 4.72 | 4.86 | **4.0** | 371 | YES |
| `vol_adj` | 5 | 63 | no | 1855 | 2.15 | 5.47 | **3.97** | 371 | YES |
| `rev` | 10 | 63 | no | 3710 | 3.58 | 6.35 | **3.85** | 371 | YES |
| `rev` | 5 | 63 | no | 1855 | 4.45 | 4.64 | **3.69** | 371 | YES |
| `rev` | 10 | 63 | yes | 2790 | 2.61 | 4.55 | **3.44** | 279 | YES |
| `ret` | 10 | 21 | yes | 2790 | 1.28 | 5.14 | **3.1** | 279 | YES |
| `vol_adj` | 1 | 63 | no | 371 | 2.98 | 3.1 | **3.1** | 371 | YES |
| `rev` | 5 | 63 | yes | 1395 | 3.6 | 3.46 | **3.08** | 279 | YES |
| `vol_adj` | 1 | 63 | yes | 279 | 3.37 | 3.07 | **3.07** | 279 | YES |
| `rev` | 2 | 63 | no | 742 | 6.26 | 3.12 | **3.04** | 371 | YES |
| `ret` | 2 | 63 | yes | 558 | 4.12 | 3.27 | **2.97** | 279 | YES |
| `resid` | 2 | 63 | yes | 558 | 4.88 | 2.9 | **2.89** | 279 | YES |
| `resid` | 10 | 21 | yes | 2790 | 1.06 | 4.78 | **2.87** | 279 | YES |
| `resid` | 10 | 21 | no | 3710 | 1.13 | 4.25 | **2.75** | 371 | YES |
| `ret` | 10 | 21 | no | 3710 | 1.2 | 4.34 | **2.73** | 371 | YES |
| `ret` | 1 | 63 | yes | 279 | 5.16 | 2.66 | **2.66** | 279 | no |

## Multiplicity — read this before believing any row

* 64 cells were scored. Under an independence null about **0.23** clear 2.69 by chance; 27 did.
* They are not independent: the same trades are re-cut by breadth and hold, so treat the pass count as ONE structural signal, not as that many discoveries.
* The registered specs were never selected this way. Any row pursued from this sweep must be pre-registered and scored on trades that start after it.

## Verdict

**27 of 64 candidates clear the gate, and they are not scattered.** All 27 pass with hold=21, 63; 4 clear at hold=21, spanning top_k [10] (best 3.1). That ordering is what a structural effect looks like.

**Breadth, not horizon, is what was broken.** On the plain return signal at hold=63 the clustered t goes **1.78 -> 2.23 -> 4.0 -> 4.83** across top_k [1, 2, 5, 10] while the mean per trade FALLS (7.23% -> 4.04%). A t-stat that rises while the per-name edge shrinks is diversification, not a better prediction - monotone in breadth, so it is not one lucky cell.

**What this does not license.** The 64 cells are not 64 independent tests: they are one effect counted once per breadth and hold, which is why 27 passes is not 27 discoveries (an independence null would have predicted 0.23). k=10 was still chosen after seeing the grid, so the pre-registerable hypothesis is the MECHANISM - equal-weight breadth on the same signal - and it needs its own forward clock (24 trades starting after today) before it can be promoted.

PAPER ONLY.
