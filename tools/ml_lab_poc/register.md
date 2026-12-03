# PoC suite registration - 2026-12-03T17:25Z (BEFORE any backtest run)
Engine: daily bars, signal on close t -> entry at close t (documented approximation),
forward hold H sessions (t+H close), NON-OVERLAPPING (after an entry, skip H bars).
Costs one-way: stocks 10bp, crypto 20bp, FX 4bp, ETF 5bp (round trip).
Stats: mean, hit (ret>0 vs 50% binomial p), t = mean/(sd/sqrt(n)). DECENT GATE:
p<0.05 AND t>2 AND n>=50 AND mean net > 0. Anything below is OBSERVE-only.
Universe caveats are stated per theory. ALL paper/research only.

THEORIES (elaborated):
S1 baseline  : stocks RSI(14)<30, H=20, 12 mega-caps (declared universe) - replicates community edge.
S5 regime    : S1 split by SPY>200dSMA (up) vs below (down) months -> answers R5 (does edge need an up-market?).
P1 cheap     : universe screened DYNAMICALLY each 20d on spot<10 AND avg$ vol>2M from 40 candidate
               names, OR on monthly momentum z -> then 20d forward (answers R6, small/cheap momentum).
               Caveat: candidate list is my judgment (documented, static) -> limits survivorship purity.
R3 cryptogate: crypto alt 20d-breakout-long ONLY WHEN BTC>200d (regime-gated) vs ungated -> answers R3.
F1 fx        : EURUSD/GBPUSD/USDJPY/AUDUSD/USDCHF 20/50 MA-cross entries, H=20, net of 4bp -> tests community's FX-trend-no-edge claim.
E1 etf       : Faber-style monthly rotation SPY/QQQ/IEF/GLD/BIL: hold top-2 by 10-month momentum when
               their own 10m>0 else BIL (cash proxy). H=21 (1 month), 12+ years -> the AUDIT2 pod
               POD-FABER-TAA direction, proven standalone.
O1 meme/OPT  : DATA GAPS documented, not run (no local historical chains; meme labels need DB).
