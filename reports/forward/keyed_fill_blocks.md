# Which unpriced names cost the PIT test the most?

Generated 2026-12-08T05:49:24+00:00 UTC · 796 priced constituents · **414** unpriced ex-members · median coverage **76.9%** (published PIT figure)

Weight = month-ends on which the ticker was an index member AND had no price series. Fetching an alphabetical head spends quota on names that may never have been in a snapshot the panel scores.

Projection basis: this tool's calendar month-ends read **76.5%** now (PIT reads 76.9% on the trading calendar), so the gain column is the reliable part, not the absolute level.

| if the top N were priced | projected median | gain |
|---|---|---|
| N = 10 | 78.5% | +2.0 |
| N = 20 | 80.5% | +4.0 |
| N = 40 | 84.5% | +8.0 |

## Blocks (by last index year)

| era | tickers | unpriced member-months | examples |
|---|---|---|---|
| 2010s | 121 | 16606 | ALTR, APOL, ATGE, AVP, AYE, BDK |
| 2000s | 170 | 13636 | ABKFQ, ABS, ACKH, AFS.A, AGC, AL |
| 2020s | 54 | 8672 | ADS, ANTM, BK, CDAY, CERN, CMA |
| 1990s | 69 | 1802 | AHM, BBI, BEV, BFI, BKB, BLY |

## Worst-covered month-ends

| month | coverage | unpriced members |
|---|---|---|
| 1996-01-31 | 57.3% | 208 |
| 1996-02-29 | 57.3% | 208 |
| 1996-03-31 | 57.9% | 205 |
| 1996-05-31 | 57.9% | 205 |
| 1996-06-30 | 57.9% | 205 |

## Next fetch order (top 20 by weight)

BK×364, MMC×360, K×359, IPG×358, WBA×355, HES×354, MRO×346, CMA×341, GPS×313, SEE×308, JWN×293, RTN×291, CBS×287, TMK×283, CA×274, CTXS×274, TWX×269, TGNA×257, STJ×252, TIF×247

*A rank is not a fetch. The keyed source answers some of these with no bars (bankrupt tickers, takeovers paid in cash); those come back FAILED and the month stays dark.*

PAPER ONLY.
