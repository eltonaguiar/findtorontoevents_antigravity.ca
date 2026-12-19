# Phase 0 Root-Cause Questionnaire

Answer every question from artifacts in THIS repo (SQL, JSONL, code) - never from
memory or from a previous edition's snapshot. Each answer maps to a failure mode
(H1-H10). Fill the `Answer` line; leave it `UNKNOWN` rather than guessing.

## A. Measurement (H1)

Q1. Can the headline WR/PF for each asset class be reproduced by direct SQL on
`at_pick_outcomes`? (clean-row predicate: `status IN ('WON','LOST') AND pnl_pct IS
NOT NULL AND resolved_at IS NOT NULL AND (resolver_version IS NULL OR
resolver_version NOT LIKE 'backfill%')`)
Answer: 2026-12-19 - yes; CRYPTO n=27,743, FOREX 520, EQUITY 190, COMMODITY 75,
FUTURES 39, MEME 13, ETF 2, BOND 1 (28,724 clean of 36,388).

Q2. What share of each class's WR comes from rows that are capped by construction
(`resolution_method` = TP_HIT or SL_HIT)?
Answer: 2026-12-19 - CRYPTO 26,164/27,743 (TP_HIT 9,662 at WR 99.68%, SL_HIT 16,502
at WR 0) - i.e. the class WR/PF is mostly TP/SL geometry, not edge. Non-capped
(MANUAL): CRYPTO 1,411 WR 71.65% PF 2.395; FOREX 371 WR 34.77% PF 0.942;
COMMODITY 60 WR 48.33% PF 1.181.

Q3. Is the intrabar-vs-approx resolution basis persisted anywhere queryable?
Answer: 2026-12-19 - NOT in MySQL. `outcome_resolver.py` collapses exit_reason
`_REPLAY`/`_RESOLVED` into the TP_HIT/SL_HIT enum. In committed JSON:
134 intrabar_replay, 316 unclassified, 28 time exits, 5 trailing, 4 live_price of
487 closed picks. Until this is persisted, intrabar enforcement is unverifiable.

Q4. How many clean rows are `forward_test_only`?
Answer: 2026-12-19 - 0 of 28,724 (the flag was never written before PR #2488).
Every verdict so far is backtest-informed, not forward-proven.

## B. Signal content (H6 / H8)

Q5. What is the WR of each (class, strategy) at n>=30 on NON-capped rows?
Answer: UNKNOWN - not yet run per strategy. Run before generating any variant.

Q6. Is any class's WR significantly below 50% (i.e. is the signal invertible)?
Answer: UNKNOWN at class level on non-capped rows. The TP/SL-capped mix makes the
naive class WR meaningless; compute on MANUAL/TIME_EXPIRED rows only.

## C. Leakage (H7)

Q7. Do any features/columns use information from after entry?
Answer: partially checked - `at_pick_outcomes` has no feature columns, but
`volatility_atr` is populated on only 1,331 of 28,724 rows, so any ATR-conditioned
analysis is selection-biased. Check `closed_picks.json` keys against entry_time.

## D. Regime (H9)

Q8. Has the PnL mean shifted structurally over the forward ledger's life?
Answer: UNKNOWN - CUSUM on `reports/forward_observations.jsonl` not run this
cycle. The H-119 path peaked +59% and drew down -63.8%, which is consistent with
a regime shift but not proof.

## E. Costs (H10)

Q9. Is the cost model calibrated to actual fills?
Answer: UNKNOWN - 26bp round-trip is assumed for crypto. Alpaca paper fills
exist for equities; no realized slippage study has been done.

## F. Data scarcity (H3)

Q10. Which classes could reach n>=100 with available data?
Answer: only CRYPTO, FOREX, EQUITY today. COMMODITY (75), FUTURES (39), MEME (13),
ETF (2), BOND (1) are below the promotion minimum - they need more history or
more symbols, not more strategy variants.

## Stop condition

If Q1 or Q3 is not "yes/persisted", do not run any new strategy batch - fix the
measurement layer first (H1). That is the standing P0.
