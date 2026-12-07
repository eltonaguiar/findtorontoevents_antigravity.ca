# Can a 21-bar rule clear the PIT gate?

Generated 2026-12-07T22:29:01+00:00 UTC · lookback **21 bars** · cost 10 bps · gate clustered t ≥ 2.69 · **64 candidates**, 32 with ≥24 trades and ≥24 clusters

Same universe and scoring as `pit_universe_check.md` (point-in-time S&P 500 membership, 774 priced constituents). Only the signal, breadth, hold and market gate vary; the lookback is fixed at 21 bars.

| signal | top_k | hold | market gate | n | mean % | raw t | clustered t | clusters | clears 2.69 |
|---|---|---|---|---|---|---|---|---|---|
| `ret` | 10 | 63 | no | 3710 | 4.18 | 7.69 | **5.04** | 371 | YES |
| `resid` | 10 | 63 | no | 3710 | 4.18 | 7.69 | **5.04** | 371 | YES |
| `vol_adj` | 10 | 63 | no | 3710 | 2.47 | 8.8 | **4.82** | 371 | YES |
| `vol_adj` | 2 | 63 | no | 742 | 3.18 | 5.0 | **4.48** | 371 | YES |
| `vol_adj` | 5 | 63 | no | 1855 | 2.42 | 6.19 | **4.4** | 371 | YES |
| `ret` | 5 | 63 | no | 1855 | 4.84 | 4.99 | **4.1** | 371 | YES |
| `resid` | 5 | 63 | no | 1855 | 4.84 | 4.99 | **4.1** | 371 | YES |
| `rev` | 10 | 63 | no | 3710 | 3.76 | 6.68 | **4.09** | 371 | YES |
| `rev` | 5 | 63 | no | 1855 | 4.46 | 4.66 | **3.77** | 371 | YES |
| `rev` | 2 | 63 | no | 742 | 6.4 | 3.14 | **3.04** | 371 | YES |
| `vol_adj` | 1 | 63 | no | 371 | 2.89 | 3.01 | **3.01** | 371 | YES |
| `ret` | 10 | 21 | no | 3710 | 1.16 | 4.21 | **2.65** | 371 | no |
| `resid` | 10 | 21 | no | 3710 | 1.16 | 4.21 | **2.65** | 371 | no |
| `rev` | 1 | 63 | no | 371 | 9.75 | 2.65 | **2.65** | 371 | no |
| `vol_adj` | 2 | 21 | no | 742 | 0.96 | 2.67 | **2.39** | 371 | no |
| `ret` | 2 | 63 | no | 742 | 5.31 | 2.48 | **2.3** | 371 | no |
| `resid` | 2 | 63 | no | 742 | 5.31 | 2.48 | **2.3** | 371 | no |
| `ret` | 5 | 21 | no | 1855 | 1.16 | 2.55 | **2.09** | 371 | no |
| `resid` | 5 | 21 | no | 1855 | 1.16 | 2.55 | **2.09** | 371 | no |
| `rev` | 1 | 21 | no | 371 | 3.14 | 1.91 | **1.91** | 371 | no |
| `ret` | 2 | 21 | no | 742 | 1.83 | 1.89 | **1.8** | 371 | no |
| `resid` | 2 | 21 | no | 742 | 1.83 | 1.89 | **1.8** | 371 | no |
| `ret` | 1 | 63 | no | 371 | 7.22 | 1.79 | **1.79** | 371 | no |
| `resid` | 1 | 63 | no | 371 | 7.22 | 1.79 | **1.79** | 371 | no |
| `rev` | 2 | 21 | no | 742 | 1.73 | 1.76 | **1.63** | 371 | no |
| `ret` | 1 | 21 | no | 371 | 2.77 | 1.54 | **1.54** | 371 | no |
| `resid` | 1 | 21 | no | 371 | 2.77 | 1.54 | **1.54** | 371 | no |
| `rev` | 5 | 21 | no | 1855 | 1.0 | 2.07 | **1.54** | 371 | no |

## Multiplicity — read this before believing any row

* 64 cells were scored. Under an independence null about **0.23** clear 2.69 by chance; 11 did.
* They are not independent: the same trades are re-cut by breadth and hold, so treat the pass count as ONE structural signal, not as that many discoveries.
* The registered specs were never selected this way. Any row pursued from this sweep must be pre-registered and scored on trades that start after it.

## Verdict

**11 of 32 candidates clear the gate, and they are not scattered.** All 11 pass with hold=63; the only 21-bar cell that clears at hold=21 is the widest one. That ordering is what a structural effect looks like.

**Breadth, not horizon, is what was broken.** On the plain return signal at hold=63 the clustered t goes **1.79 -> 2.3 -> 4.1 -> 5.04** across top_k [1, 2, 5, 10] while the mean per trade FALLS (7.22% -> 4.18%). A t-stat that rises while the per-name edge shrinks is diversification, not a better prediction - monotone in breadth, so it is not one lucky cell.

**What this does not license.** The 64 cells are not 64 independent tests: they are one effect counted once per breadth and hold, which is why 11 passes is not 11 discoveries (an independence null would have predicted 0.23). k=10 was still chosen after seeing the grid, so the pre-registerable hypothesis is the MECHANISM - equal-weight breadth on the same signal - and it needs its own forward clock (24 trades starting after today) before it can be promoted.

PAPER ONLY.
