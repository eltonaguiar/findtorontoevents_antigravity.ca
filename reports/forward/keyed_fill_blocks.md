# Which unpriced names cost the PIT test the most?

Generated 2026-12-08T12:36:16+00:00 UTC · 821 priced constituents · **389** unpriced ex-members · median coverage **81.9%** (published PIT figure)

Weight = month-ends on which the ticker was an index member AND had no price series. Fetching an alphabetical head spends quota on names that may never have been in a snapshot the panel scores.

Projection basis: this tool's calendar month-ends read **81.5%** now (PIT reads 81.9% on the trading calendar), so the gain column is the reliable part, not the absolute level.

| if the top N were priced | projected median | gain |
|---|---|---|
| N = 10 | 83.5% | +2.0 |
| N = 20 | 85.5% | +4.0 |
| N = 40 | 88.3% | +6.8 |

## Blocks (by last index year)

| era | tickers | unpriced member-months | examples |
|---|---|---|---|
| 2010s | 111 | 14162 | ALTR, APOL, ATGE, AVP, AYE, BDK |
| 2000s | 170 | 13636 | ABKFQ, ABS, ACKH, AFS.A, AGC, AL |
| 2020s | 39 | 3880 | ADS, ANTM, CDAY, CERN, COG, CTLT |
| 1990s | 69 | 1802 | AHM, BBI, BEV, BFI, BKB, BLY |

## Worst-covered month-ends

| month | coverage | unpriced members |
|---|---|---|
| 1996-01-31 | 61.6% | 187 |
| 1996-02-29 | 61.6% | 187 |
| 1996-03-31 | 62.2% | 184 |
| 1996-05-31 | 62.2% | 184 |
| 1996-06-30 | 62.2% | 184 |

## Next fetch order (top 20 by weight)

CBS×287, CA×274, ANTM×239, PLL×235, AVP×230, BMS×227, JCP×215, DFS×214, CCE×211, HNZ×209, XL×204, LLTC×203, RRD×203, MYL×199, ETFC×198, GR×198, PGN×198, HSH×197, SVU×196, SWY×194

*A rank is not a fetch. The keyed source answers some of these with no bars (bankrupt tickers, takeovers paid in cash); those come back FAILED and the month stays dark.*

PAPER ONLY.
