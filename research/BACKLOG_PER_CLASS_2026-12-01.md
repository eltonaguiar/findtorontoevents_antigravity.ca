# Per-class research backlog — 120 experiments + 50 follow-ups

Created 2026-12-01 after the 578-cell matrix and the cost test
(`research/EDGE_VERDICT_PER_CLASS_2026-12-01.md`). The starting fact: **no class
beats friction today, and the one cell that clears Bonferroni is significantly
negative after costs.**

So this is not a list of "tune the model" chores. Each item is an attempt to find a
*different* edge, or to prove one doesn't exist, with a stated kill condition. Every
item obeys rule M-107 (pre-register before reading returns) and gets a cost test
before any claim.

Legend: **[PRE]** pre-register first · **[COST]** must pass the economics test ·
**kill:** the condition that closes the thread honestly.

---

# CRYPTO (20)

1. **[PRE][COST]** Funding-rate carry: predict sign of funding, not price. Kill if net carry < cost after 3 months.
2. **[PRE][COST]** Cross-sectional momentum: rank 30 pairs, long top / short bottom decile, daily. Kill if Sharpe < 1.0 net.
3. **[PRE]** Test whether ETHUSDT 4h/16h survives a wider fold set (5 folds, 3 seeds). Kill on any seed with AUC < 0.50.
4. **[PRE][COST]** Maker-side fill model for ETHUSDT: does a limit entry change the sign? Kill if fill probability < 30%.
5. **[PRE]** Order-book imbalance (if a depth feed exists) at 1h. Kill at AUC < 0.53.
6. **[PRE]** On-chain flows (exchange netflow) vs 1d direction. Kill if lift over null < 0.02.
7. **[PRE]** Weekend-gap effect: does Friday-close → Monday-open direction differ from intraday? Kill if AUC ≈ 0.50.
8. **[PRE][COST]** Volatility-regime conditioning: trade the matrix only in high-vol regimes. Kill if sample shrinks below 300 trades.
9. **[PRE]** Stablecoin depeg events as a leading indicator for BTC. Kill on n < 20 events.
10. **[PRE]** Test whether the `range` feature carries the CRYPTO signal too (as it did in FX). If yes, it is a microstructure artifact, not information.
11. **[PRE]** Perp-spot basis as a predictor. Kill if basis is already arbitraged away (residual autocorr ≈ 0).
12. **[PRE]** Hour-of-day seasonality, tested properly (24 cells, Bonferroni over 24).
13. **[PRE]** Liquidation-cascade detection: large negative moves followed by continuation vs reversal.
14. **[COST]** Re-price the whole CRYPTO block at maker fees (2 bps) and report both columns — never one.
15. **[PRE]** Test whether crypto's higher mean AUC (0.5169) is just higher volatility, i.e. AUC vs null after vol-matching.
16. **[PRE]** Multi-asset lead-lag: BTC leads altcoins at 4h? Kill if lead > 1 bar (already arbitraged).
17. **[PRE]** News/announcement calendar overlay (exchange listings, halvings).
18. **[PRE]** Ensemble across 3 models (HGB, LightGBM, logistic) — does ensembling beat one model out-of-sample?
19. **[COST]** Slippage as a function of order size: at what position size does ETHUSDT's +1.9 bps vanish?
20. **Write-up:** a "CRYPTO: no tradable edge" note with the failed attempts listed, so the next agent doesn't repeat them.

# FOREX (20)

21. **[PRE]** Determine whether the USDCHF 1h edge is `range` alone by ablation: model with `range` removed. Expect AUC ≈ 0.50 — confirms the mechanism.
22. **[PRE]** Test the same `range` effect across all 8 FX pairs. If it's only USDCHF, it's a data artifact of that series, not a market effect.
23. **[PRE]** Stale-quote detection: count bars where close is unchanged but high/low moved. Quantify contamination.
24. **[PRE]** Weekend-gap handling: drop bars adjacent to gaps and re-run. Does the FX edge survive?
25. **[PRE]** Re-run FX at 4h and 1d horizons only (cost is lower per unit of move). Kill if still flat.
26. **[COST]** Model at realistic FX spread for a retail venue (5–8 bps, not 2.3) and report.
27. **[PRE]** Session effects: London/NY/Tokyo split — is the edge concentrated in one session (making it a liquidity artifact)?
28. **[PRE]** Carry-trade direction (interest differential) as a predictor at 1d+. Kill if lift < 0.02.
29. **[PRE]** Cross-sectional FX momentum (rank 10 pairs). Kill if Sharpe < 0.8 net.
30. **[PRE]** Central-bank calendar overlay (FOMC/ECB decision days) — volatility regime filter.
31. **[PRE]** Test the bid-ask bounce hypothesis directly: does AUC drop to ~0.5 using mid prices instead of last?
32. **[PRE]** Autocorrelation of the *spread* if available; else proxy by `range − |close−open|`.
33. **[PRE]** Test 15m and 30m bars — if the edge is pure bounce, it should grow as the horizon shortens.
34. **[PRE]** Does the FX edge survive on a *different data source* for the same pair? This is the decisive artifact test.
35. **[PRE]** Regime split: trending vs ranging (ADX). Kill if edge exists only in one regime with n < 300.
36. **[PRE]** Test whether `range` predicts *volatility* better than direction — if so, pivot to a vol product.
37. **[COST]** If any FX idea survives, price it with a 1-pip + 0.5-pip slippage assumption and require 2× margin.
38. **[PRE]** Test weekend positioning effect (Friday close → Sunday open).
39. **[PRE]** Verify the volume==0 fix covers every FX series (it was the earlier silent-drop cause).
40. **Write-up:** document the bid-ask-bounce mechanism clearly, because it will recur in every high-frequency cell.

# STOCKS (20)

41. **[PRE]** PYPL 1d/3d (Bonferroni p=0.205) needs an independent hold-out period, not a reshuffle. Kill on failure.
42. **[PRE]** Sector-neutral: demean returns by sector before predicting. Removes beta contamination.
43. **[PRE]** Cross-sectional ranking across 49 stock series instead of per-symbol time series.
44. **[COST]** Add realistic slippage for small caps (10–20 bps) and re-price everything.
45. **[PRE]** Earnings-date windows excluded vs included — is the signal event-driven?
46. **[PRE]** Test a pure factor model (momentum + low-vol) as the null the ML must beat.
47. **[PRE]** Survivorship check: is the stock cache survivor-biased? If yes, all stock AUCs are upward biased.
48. **[PRE]** Adjusted vs unadjusted closes — verify the matrix reads adjusted prices.
49. **[PRE]** Volume z-score as the only feature (the FX lesson: test single features first).
50. **[PRE]** Gap-open vs intraday continuation at 1d.
51. **[PRE]** Test whether the model is just learning the market factor: regress predictions on SPY return.
52. **[PRE]** Post-earnings drift with actual earnings dates.
53. **[PRE]** High-volume breakout (52-week high) test with proper Bonferroni.
54. **[PRE]** Short-interest / borrow data if available.
55. **[COST]** Model with a 1-day holding period including overnight gap risk.
56. **[PRE]** Test whether STOCKS' low mean AUC (0.5039) improves at 5d/7d horizons only.
57. **[PRE]** Remove the 8 FX series now correctly reclassified and confirm the STOCKS numbers move (they should).
58. **[PRE]** Re-run the entire STOCKS block after the classification fix and diff vs 2026-11-30.
59. **[PRE]** Walk-forward with 5 folds instead of 3 on the best 10 stock cells.
60. **Write-up:** publish the corrected STOCKS numbers and explicitly retract the polluted 2026-11-30 STOCKS figure.

# ETF (20)

61. **[PRE]** SPY 1h/4h: Bonferroni p=1.000, CI ±110 bps. Establish whether this is a 737-sample fluke before spending more.
62. **[PRE]** Test whether the SPY cell is just intraday seasonality (open/close effects).
63. **[PRE]** ETF mean-reversion at the close (last 30 min) — a different, cheaper structure.
64. **[PRE]** Cross-sectional ETF rotation (SPY/QQQ/TLT/GLD) at monthly horizon.
65. **[PRE]** Test the classic 200-day MA trend filter as a *benchmark* the ML must beat.
66. **[PRE]** Sector ETF relative strength (XLK/XLF/XLE).
67. **[PRE]** Volatility-targeted SPY (scale position by inverse vol) — does it beat buy-and-hold on Sharpe?
68. **[COST]** Re-price ETF at 1 bps (institutional) and 5 bps (retail) to bracket the answer.
69. **[PRE]** Test whether ETF edge is just exposure to the underlying's beta — the beta column already reported.
70. **[PRE]** VIX regime conditioning (needs VIX data — check cache).
71. **[PRE]** Verify no look-ahead in the intraday ETF cache (timestamps UTC, no duplicate bars).
72. **[PRE]** Test a pairs trade (SPY/QQQ spread) instead of direction.
73. **[PRE]** Month-end / rebalance-flow effects.
74. **[PRE]** Test whether 4h resampling (label="left") misaligns anything for ETFs specifically.
75. **[PRE]** Compare ETF vs its constituents — is the ETF signal just aggregation noise reduction?
76. **[PRE]** Test turnover cost: how many trades per year does the strategy imply? (1,512/yr already reported.)
77. **[PRE]** Re-run ETF block with a 7-fold walk-forward.
78. **[PRE]** Test the ETF block excluding 2020 and 2022 (crisis years) — is the signal crisis-only?
79. **[COST]** Compute the break-even cost at which each ETF cell stops working. Report that number.
80. **Write-up:** ETF verdict with the break-even cost table.

# BOND (20)

81. **[PRE]** BOND produced 22 cells, 0 passes. First: confirm the 4 series (TLT/IEF/LQD/HYG) have clean, complete price history.
82. **[PRE]** Duration is driven by rates, not by its own price — test with a rates proxy (^TNX) as the feature.
83. **[PRE]** Yield-curve slope (10y−2y) as a predictor for TLT direction at 5d/10d.
84. **[PRE]** Rate-decision calendar overlay (FOMC days).
85. **[PRE]** Inflation-print (CPI) event windows.
86. **[PRE]** Credit-spread proxy: HYG vs IEF as a risk-appetite signal for equities — maybe the value is cross-class, not directional.
87. **[PRE]** Test TLT at weekly horizon only (duration is slow).
88. **[PRE]** Verify whether HYG (credit) behaves more like equity than bond — classify by behaviour, not by asset label.
89. **[PRE]** Re-run BOND with rate features once a rates series is cached.
90. **[PRE]** Test a duration-rotation strategy (TLT vs SHY) — relative, not absolute.
91. **[COST]** Bond ETF spreads widen in stress; model 10 bps, not 4.
92. **[PRE]** Check whether the 1h/4h BOND cell's negative lift (−0.0137) replicates — if it does, it's a *contrarian* signal worth testing inverted.
93. **[PRE]** Test whether bond predictability is only volatility (rates vol) and not direction.
94. **[PRE]** Add SHY/AGG/TIP/JNK to the cache and rerun for a fuller BOND block.
95. **[PRE]** Test TLT against SPY (flight-to-quality) as a conditional signal.
96. **[PRE]** Intraday bond ETFs are illiquid — verify the 1h bars aren't mostly stale quotes.
97. **[PRE]** Test monthly rebalancing horizon for BOND.
98. **[PRE]** Check whether BOND's flatness is a sample artifact (2024–2026 was a specific rate regime).
99. **[COST]** Report break-even cost for BOND cells (likely below any achievable spread).
100. **Write-up:** "BOND: no directional predictability from own price history; rates data is the missing input."

# FUTURES (20)

101. **[PRE]** FUTURES: 49 cells, 0 passes, best 0.5321. Document precisely which contracts are in the cache.
102. **[PRE]** Roll-adjustment check: are continuous futures series properly back-adjusted? If not, all results are contaminated.
103. **[PRE]** Test CL (crude) around inventory-report days (EIA Wednesdays).
104. **[PRE]** Basis/carry (contango vs backwardation) as a predictor — the classic commodity edge.
105. **[PRE]** Seasonality by contract month.
106. **[PRE]** Overnight session vs day session split.
107. **[PRE]** Test whether futures edge is just the underlying spot (compare CL vs USO).
108. **[PRE]** Term-structure slope as a feature.
109. **[PRE]** Test roll-yield harvest as a *carry* strategy, not directional.
110. **[PRE]** Verify contract multipliers and tick sizes against the cost model.
111. **[PRE]** Test whether the 0.5321 best cell is a single-contract fluke.
112. **[PRE]** Re-run with 5 folds.
113. **[PRE]** Check for gaps at contract roll dates that leak information.
114. **[PRE]** Test cross-commodity momentum (energy vs metals).
115. **[PRE]** Test whether futures respond to the same `range` feature as FX (microstructure artifact check).
116. **[COST]** Model futures at 1 tick + 0.5 tick slippage; report net per contract.
117. **[PRE]** Test overnight-only holding (avoid day-session noise).
118. **[PRE]** Test whether futures require a different feature set (open interest) — not currently available.
119. **[COST]** Compute break-even cost per contract.
120. **Write-up:** FUTURES verdict + the roll-adjustment caveat, which undermines every row if it fails.

---

# 50 follow-ups (cross-cutting, infrastructure, and governance)

## Verification & correctness
1. Add a regression test that fails if any class is classified into a neighbour's bucket (the `_X` bug, generalised over every cache).
2. Add a test asserting every class in `EXPECTED_CLASSES` yields ≥1 cell, or the run exits non-zero.
3. Unit-test `edge_economics.py` on a synthetic series with a *known* edge and a known cost, to prove the harness can report a positive net.
4. Add a synthetic null series (pure noise) to every matrix run and assert it never passes the gate.
5. Assert the purge gap is respected by construction (test that no train label index reaches into the test block).
6. Add a test that `resample_4h` produces no look-ahead (label="left" verified).
7. Verify `read_ohlcv` rejects files with duplicate timestamps rather than silently de-duplicating.
8. Add a data-freshness assertion to the matrix (fail if the newest bar is older than N days).

## Reproducibility
9. Pin the exact matrix command and env (`OMP_NUM_THREADS`, `PRED_WORKERS`) in the prereg doc.
10. Write the seed set (not just a single seed) into the prereg for any 5-fold rerun.
11. Store the file-list hash in the matrix payload so a rerun can prove it read the same inputs.
12. Version the cost table; a cost change must produce a new artifact, not overwrite.
13. Add `--dry-run` to every new tool that writes research output.

## Statistics
14. Add a permutation test over the *whole matrix* (max-statistic) rather than per-cell Bonferroni, which is conservative for correlated cells.
15. Implement Benjamini–Hochberg FDR alongside Bonferroni and report both.
16. Report the effective number of independent tests (cells are highly correlated across horizons).
17. Add a hold-out period never touched by fold selection.
18. Replace 3 fixed folds with combinatorial purged CV (CPCV) for the top cells.
19. Compute the deflated Sharpe ratio for any cell that claims profitability.
20. Add a reality-check test (White's) on the best cell.
21. Bootstrap the AUC itself, not just the net return.
22. Report the probability of backtest overfitting (PBO) for the top 20 cells.

## Cost modelling
23. Build a shared cost model module used by every tool (currently hardcoded per tool).
24. Add spread data where available instead of fixed bps.
25. Model slippage as a function of order size and bar volume.
26. Add a fill-probability model for limit orders.
27. Report break-even cost for every cell, not only the passing ones.
28. Add a funding-cost line for perpetual swaps.
29. Include borrow cost for short equity legs.
30. Make the cost test fail closed: no cost table entry → refuse to evaluate.

## Data
31. Add a rates series (^TNX or 10y yields) to unblock the BOND block.
32. Add order-book/depth data for CRYPTO if a source exists.
33. Add earnings dates for STOCKS.
34. Verify survivorship bias in the stock cache (delisted names present?).
35. Document every cache directory's provenance, timestamp convention and known gaps.
36. Add a stale-quote detector across all intraday series.
37. Cache a VIX series.
38. Add funding-rate history for crypto perps.

## CI & operations
39. Schedule the matrix run weekly with the artifact committed and a diff vs the prior week.
40. Fail CI if any class silently drops to zero cells.
41. Fail CI if the published verdict doc and the JSON disagree.
42. Add the cost test to the same workflow as the matrix so they can never diverge.
43. Add a `research/INDEX` entry for each new artifact automatically.
44. Add the matrix to the audit dashboard as a read-only panel (no picks, no signals).

## Honesty & governance
45. Adopt a standing rule: no cell may be called an "edge" without a cost test.
46. Require every verdict doc to state its own least-survivable number.
47. Record failed attempts in a permanent negative-results file (extends `research/NEGATIVE_RESULTS_FACTORS_2026-11-30.md`).
48. Add a "what would change this verdict" section to every per-class write-up (started in the edge verdict doc).
49. Retract the polluted 2026-11-30 STOCKS figure publicly in the docs and the dashboard notes.
50. Ask COMS peers to independently re-run one class each and compare numbers, so the verdict is not single-agent.

---

## Sequencing

**Do first (cheap, high information):** 21 (FX ablation), 10 (is `range` universal),
38 (cache provenance), 102 (roll adjustment), 82 (rates data for BOND), 57/58
(post-fix STOCKS rerun), 3/4 (harness self-tests).

**Do next (needs new data):** 31, 32, 33, 37, 38, 55 (funding), 83 (yield curve).

**Do last (expensive):** 18 (CPCV), 16 (effective tests), 25 (slippage model) — these
change the *precision* of the verdict, and the verdict's *direction* is already clear.

**The single most important item:** #3 — prove the cost harness can show a positive
number. A test that can only ever say "no" is not evidence.
