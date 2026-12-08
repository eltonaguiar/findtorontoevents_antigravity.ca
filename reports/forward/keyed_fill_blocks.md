# Which unpriced names cost the PIT test the most?

Generated 2026-12-08T12:15:35+00:00 UTC · 808 priced constituents · **402** unpriced ex-members · median coverage **79.3%** (published PIT figure)

Weight = month-ends on which the ticker was an index member AND had no price series. Fetching an alphabetical head spends quota on names that may never have been in a snapshot the panel scores.

Projection basis: this tool's calendar month-ends read **78.9%** now (PIT reads 79.3% on the trading calendar), so the gain column is the reliable part, not the absolute level.

| if the top N were priced | projected median | gain |
|---|---|---|
| N = 10 | 80.9% | +2.0 |
| N = 20 | 82.9% | +4.0 |
| N = 40 | 86.9% | +8.0 |

## Blocks (by last index year)

| era | tickers | unpriced member-months | examples |
|---|---|---|---|
| 2010s | 121 | 16606 | ALTR, APOL, ATGE, AVP, AYE, BDK |
| 2000s | 170 | 13636 | ABKFQ, ABS, ACKH, AFS.A, AGC, AL |
| 2020s | 42 | 4630 | ADS, ANTM, CDAY, CERN, COG, CTLT |
| 1990s | 69 | 1802 | AHM, BBI, BEV, BFI, BKB, BLY |

## Worst-covered month-ends

| month | coverage | unpriced members |
|---|---|---|
| 1996-01-31 | 59.5% | 197 |
| 1996-02-29 | 59.5% | 197 |
| 1996-03-31 | 60.2% | 194 |
| 1996-05-31 | 60.2% | 194 |
| 1996-06-30 | 60.2% | 194 |

## Next fetch order (top 20 by weight)

CBS×287, TMK×283, CA×274, CTXS×274, TWX×269, TGNA×257, STJ×252, TIF×247, GAS×246, ANTM×239, SIAL×238, PLL×235, MWV×234, AVP×230, JNPR×229, BMS×227, RDC×223, X×222, LSI×220, JCP×215

*A rank is not a fetch. The keyed source answers some of these with no bars (bankrupt tickers, takeovers paid in cash); those come back FAILED and the month stays dark.*

PAPER ONLY.
