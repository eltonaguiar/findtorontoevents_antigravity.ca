# Can a 21-bar rule clear the PIT gate?


Generated 2026-12-08T00:29:04+00:00 UTC · lookback **21 bars** · cost 10 bps · gate clustered t ≥ 2.69 · **64 candidates**, 64 with ≥24 trades and ≥24 clusters

Same universe and scoring as `pit_universe_check.md` (point-in-time S&P 500 membership, 775 priced constituents). Only the signal, breadth, hold and market gate vary; the lookback is fixed at 21 bars.

| signal | top_k | hold | market gate | n | mean % | raw t | clustered t | clusters | clears 2.69 |
|---|---|---|---|---|---|---|---|---|---|
| `resid` | 10 | 63 | yes | 2790 | 4.27 | 8.68 | **6.03** | 279 | YES |
| `ret` | 10 | 63 | yes | 2790 | 3.98 | 9.16 | **5.62** | 279 | YES |
| `resid` | 10 | 63 | no | 3710 | 4.55 | 7.9 | **5.55** | 371 | YES |
| `resid` | 5 | 63 | yes | 1395 | 4.94 | 5.98 | **5.06** | 279 | YES |
| `ret` | 10 | 63 | no | 3710 | 4.16 | 7.66 | **5.02** | 371 | YES |
| `vol_adj` | 10 | 63 | yes | 2790 | 2.57 | 8.4 | **4.87** | 279 | YES |
| `vol_adj` | 10 | 63 | no | 3710 | 2.47 | 8.78 | **4.81** | 371 | YES |
| `ret` | 5 | 63 | yes | 1395 | 4.38 | 6.4 | **4.74** | 279 | YES |
| `vol_adj` | 2 | 63 | yes | 558 | 3.45 | 4.98 | **4.48** | 279 | YES |
| `vol_adj` | 2 | 63 | no | 742 | 3.16 | 4.98 | **4.47** | 371 | YES |
| `vol_adj` | 5 | 63 | no | 1855 | 2.39 | 6.14 | **4.37** | 371 | YES |
| `resid` | 5 | 63 | no | 1855 | 5.23 | 5.09 | **4.34** | 371 | YES |
| `vol_adj` | 5 | 63 | yes | 1395 | 2.54 | 5.78 | **4.21** | 279 | YES |
| `ret` | 5 | 63 | no | 1855 | 4.83 | 4.98 | **4.09** | 371 | YES |
| `rev` | 10 | 63 | no | 3710 | 3.76 | 6.67 | **4.09** | 371 | YES |
| `rev` | 5 | 63 | no | 1855 | 4.43 | 4.64 | **3.76** | 371 | YES |
| `rev` | 10 | 63 | yes | 2790 | 2.8 | 4.88 | **3.69** | 279 | YES |
| `vol_adj` | 1 | 63 | yes | 279 | 3.56 | 3.26 | **3.26** | 279 | YES |
| `resid` | 2 | 63 | yes | 558 | 5.39 | 3.19 | **3.18** | 279 | YES |
| `vol_adj` | 1 | 63 | no | 371 | 3.0 | 3.13 | **3.13** | 371 | YES |
| `ret` | 2 | 63 | yes | 558 | 4.32 | 3.43 | **3.11** | 279 | YES |
| `rev` | 5 | 63 | yes | 1395 | 3.47 | 3.34 | **3.02** | 279 | YES |
| `rev` | 2 | 63 | no | 742 | 6.28 | 3.09 | **3.0** | 371 | YES |
| `resid` | 10 | 21 | yes | 2790 | 1.08 | 4.88 | **2.93** | 279 | YES |
| `ret` | 1 | 63 | yes | 279 | 5.51 | 2.87 | **2.87** | 279 | YES |
| `resid` | 10 | 21 | no | 3710 | 1.16 | 4.4 | **2.87** | 371 | YES |
| `ret` | 10 | 21 | yes | 2790 | 1.17 | 4.71 | **2.85** | 279 | YES |
| `resid` | 2 | 63 | no | 742 | 6.54 | 2.81 | **2.67** | 371 | no |

## Multiplicity — read this before believing any row

* 64 cells were scored. Under an independence null about **0.23** clear 2.69 by chance; 27 did.
* They are not independent: the same trades are re-cut by breadth and hold, so treat the pass count as ONE structural signal, not as that many discoveries.
* The registered specs were never selected this way. Any row pursued from this sweep must be pre-registered and scored on trades that start after it.

## Verdict

**27 of 64 candidates clear the gate, and they are not scattered.** All 27 pass with hold=21, 63; the only 21-bar cell that clears at hold=21 is the widest one. That ordering is what a structural effect looks like.

**Breadth, not horizon, is what was broken.** On the plain return signal at hold=63 the clustered t goes **1.79 -> 2.3 -> 4.09 -> 5.02** across top_k [1, 2, 5, 10] while the mean per trade FALLS (7.22% -> 4.16%). A t-stat that rises while the per-name edge shrinks is diversification, not a better prediction - monotone in breadth, so it is not one lucky cell.

**What this does not license.** The 64 cells are not 64 independent tests: they are one effect counted once per breadth and hold, which is why 27 passes is not 27 discoveries (an independence null would have predicted 0.23). k=10 was still chosen after seeing the grid, so the pre-registerable hypothesis is the MECHANISM - equal-weight breadth on the same signal - and it needs its own forward clock (24 trades starting after today) before it can be promoted.

PAPER ONLY.
