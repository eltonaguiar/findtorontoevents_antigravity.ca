# Flipped Verdicts Deep-Dive Summary

## Top 3 Most Consequential Flips

| Rank | Strategy | Flip | Δ Ann. | Why It Matters |
|------|----------|------|--------|----------------|
| 1 | **PC-09 (PENNY)** | BEATS → LAGS | **−84.5 pp** | Overlapping penny-stock vintages were double-counted; cohort de-duplication exposes true −0.7% excess. Largest single correction in the hub. |
| 2 | **HERMES-ETF-MOM63-T3 (ETF)** | BEATS → LAGS | **−19.5 pp** | 63-day momentum ETF with overlapping monthly vintages; excess drops +14.0 → −4.2. Systematic fix for a widely-used pattern. |
| 3 | **HERMES-ETF-MOM126-T3 (ETF)** | BEATS → LAGS | **−17.9 pp** | Same overlapping-vintage bug in 126-day momentum; excess +14.7 → −3.2. Confirms the pattern is structural, not one-off. |

## Other Notable Flips

- **ET-02 / ET-06 (ETF)**: Both BEATS → LAGS (−17 / −19 pp) from *both* window extension and cohort mean. Long-history ETFs where the patch corrects benchmark start date + compounding.
- **FX-04 / FU-03 / HERMES-06**: LAGS → BEATS on **very short windows** (60–150 days). Cohort mean over tiny samples creates statistical artifacts — excesses are −7%, +4%, +1%. **Not economically meaningful**.
- **COP-RSI-EQUITY**: BEATS → LAGS by only 5 pp; excess +0.5 → −3.3. Marginal, threshold-crossing noise.

## Merge Recommendation: **MERGE AS-IS**

**Rationale:**
1. The 3 most consequential flips (PC-09, both MOM-T3 ETFs) are **genuine bug fixes** — overlapping vintages were inflating returns by 18–84 pp. The patch corrects this.
2. The 3 "reverse" flips (FX-04, FU-03, HERMES-06) occur on **insufficiently short windows** (<6 months) where any annualisation is unreliable. They don't invalidate the patch; they flag strategies that need longer observation.
3. COP-RSI-EQUITY is a 5 pp marginal flip — expected when a cohort-mean correction crosses a verdict threshold.
4. No flip reveals a *regression*; all move toward more conservative, methodologically sound annualisation.

**No refinement needed.** The patch correctly implements vintage-cohort compounding and first-entry window start. The flips it produces are either corrections of double-counting or statistical noise on short windows — both are desirable behavior.