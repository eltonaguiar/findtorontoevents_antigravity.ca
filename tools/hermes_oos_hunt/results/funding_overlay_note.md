# Funding Overlay Note — R6_crypto_rp_mom

Source tool: `tools/binance_funding.py` (public, keyless Binance USDⓈ-M
`premiumIndex` probe). Live snapshot: `evidence/funding_probe.json`.

## R6 rule recap
`r6_crypto_rp_mom(univ=[BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT], look=90)` in
`candidates.py:175-203`.
- Every Friday (`dayofweek==4`) over the BTC daily index, score each symbol:
  `mom = Close[-1]/Close[-1-look] - 1`, `vol = std(Close[-31:-1])`,
  `score = mom/vol` (risk-parity momentum); require mom>0 and vol>0.
- Rank by score, take the weekly top-3, enter Monday open, exit next Monday
  open (5 trading days).

## Where funding fits (overlay points)
1. Data join point: `lastFundingRate` per symbol comes from the same universe
   and is fetched by `tools/binance_funding.py`. Join it at the Friday
   evaluation slice (cutoff `f`) or at the Monday-open entry for the live
   decision.
2. Crowding/positioning filter on the score sort (`candidates.py` ~186-193):
   - Large positive funding ⇒ crowded long perpetuals (long premium). Use as
     tie-breaker or downweight among the top-3 to avoid adding to an
     overcrowded momentum trade.
   - Negative funding ⇒ shorts pay longs / bearish positioning; near-zero or
     negative funding can act as confirmation for the long overlay.
3. Carry-cost overlay on entries (`candidates.py` ~194-202):
   - Funding settles every 8h; a Mon→Mon long incurs up to ~15 settlements.
     High positive funding on a pick is an expected carry cost;
     `nextFundingTime` tells when the next payment lands inside the hold.
   - Optionally scale weekly weight by `1/(1 + k*|lastFundingRate|)` or reject
     picks above a funding percentile threshold (e.g. 90th).
4. Sentiment regime gate (before scoring):
   - Cross-sectional funding spread across the 4 symbols is a fast crowd-
     positioning signal; e.g. skip a week if median funding is extreme vs its
     own trailing history (contrarian gate on momentum).
