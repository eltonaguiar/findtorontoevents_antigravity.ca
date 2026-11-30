# AI second opinions - forced-flow result + per-asset-class next tests (2026-11-30)

Prompt included: the six nulls, the forced-flow cell, and the day-clustering problem.

## freellmapi/deepseek-v4-pro-0813

__ERROR__ HTTPError: HTTP Error 502: Bad Gateway

## freellmapi/glm-5.3

##

## g4f.dev/openrouter-free

### 1. Day-Clustering: Fatal for *this* estimator; salvageable only with a **Day-Level Event Study**

The clustering is fatal for the **trade-level t-stat (0.09)** and **permutation test (p=0.22)** because they assume independent events. Your effective N is ~5 (cascade days), not ~N_trades. You have a **day-level effect**, not a trade-level one.

**Correct Estimator: Day-Clustered Fama-MacBeth (Event Study by Cascade Day)**
1.  **Define the unit of observation as the "Cascade Day" (d).** There are ~5–10 such days in OOS.
2.  **For each day d:** Run a cross-sectional regression across the 6 symbols:
    `r_{i,d} = α_d + β_d * Signal_{i,d} + ε_{i,d}`
    where `r_{i,d}` is the sum of net PnL for symbol *i* on day *d* (or the coefficient from a within-day time-series regression of 1h-forward returns on the signal).
3.  **Test H0: E[β_d] = 0** using the time-series of daily `β_d` estimates (Newey-West HAC standard errors with lag=1–2 to handle potential day-to-day autocorrelation in factor premiums).
    *   *Estimator:* `t = mean(β_d) / (std(β_d) / sqrt(N_days)) * sqrt((1-rho)/(1+rho))` approx.
4.  **Block Bootstrap the Days:** Resample *days* (with replacement) 10,000x, preserving within-day cross-correlation. Compute empirical p-value for mean daily portfolio return.

**Verdict:** If `mean(β_d)` is significant at 10% via this day-level test, it qualifies as a **candidate for sizing/vol overlay** (given your vol predictability edge), not a standalone directional strategy. If not, discard.

---

### 2. Three Highest-Value Next Tests

#### CRYPTO (5-min microstructure + 6mo history)
1.  **Vol-Conditioned Cascade:** Run the "sell cascade" signal **only on days where predicted 1h vol (from your R²=0.31 model) > 75th percentile**. Test if day-clustering disappears (i.e., signal works *consistently* on high-vol days) or if alpha concentrates further. *Cost check: 4bp round-trip requires >8bp gross on filtered subset.*
2.  **Funding Rate Basis + OI Delta (Cross-Sectional Carry):** Sort 6 majors daily on `(Funding Rate * sign(OI Change))`. Long negative (shorts pay longs + OI dropping), short positive. Test **daily rebalance, 1-day hold**. Targets the "funding flip" rejection: you need the *joint* signal, not funding alone. Net cost ~2bp/day (maker/taker blend).
3.  **Order Book Imbalance (OBI) Decay Horizon (BTC/ETH only, 3mo):** Using real depth (L2), compute `OBI = (BidVol_10bps - AskVol_10bps) / (BidVol_10bps + AskVol_10bps)`. Test **predictive R² for 5m/15m/30m/1h mid-price returns** conditional on spread < 2bps. *Only test: Does OBI add info *beyond* your vol forecast for sizing?* If IC
