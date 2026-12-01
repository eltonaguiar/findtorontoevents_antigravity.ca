# Reconciliation: external review vs the sealed tests in this repo

**Date:** 2026-12-01
**Subject:** an outside model's cross-check ("no ML predicts direction; HAR-RV plus TSMOM plus vol
targeting is the legitimate playbook"). Claim by claim, against what this repo has actually measured.

## Summary

Its **diagnosis is right and matches my numbers**: no directional ML edge exists. Its **prescription is
wrong for this repo**, because the exact strategy it recommends has already been sealed and rejected
here — twice, on long panels. And three of its specific numbers attributed to "the COMS pack" are not
in the pack.

## Claim by claim

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| 1 | No ML model predicts direction with high certainty | **AGREE** | Directional AUC 0.51-0.52 across every class I have tested; the 4-minute forward test returned 50.0% on 26 observations, p=1.0 |
| 2 | Volatility (magnitude) is the tractable object | **AGREE** | HAR beats GBM on QLIKE in 19 of 30 comparisons; GBM quantiles are worse than unconditional in 27 of 30 (T304, `research/ML_ALGORITHMS_DEEP_DIVE_2026-11-30.md`) |
| 3 | "Simple trailing 20-bar std often beats complex ML after costs" | **PARTLY** | True against GBM on QLIKE. But implied vol beats HAR outright at forecasting crypto range: DVOL QLIKE 0.432 vs HAR 0.885 (BTC), 0.632 vs 1.707 (ETH), and adding flow features to HAR makes it *worse* (`research/NB14_DERIBIT_IV_2026-12-01.md`). "HAR is the best vol model" is too strong |
| 4 | "HAR-3 R² = 0.424 commodities, 0.407 bonds, per the COMS pack" | **NOT IN THE PACK** | Grepping every `research/*.md` and `*.json`, the only 0.424s are a BTC Sharpe ratio and a SPY buy-and-hold drawdown; 0.407 is a SPY Sharpe in `H266_REPLICATION`. Neither is a HAR R² for commodities or bonds |
| 5 | "504 crypto direction tests, 1 hit vs 25.2 expected" | **NOT IN THE PACK** | The only 504 in the repo is `CSCV PBO 0.504 ≈ coin flip` (`research/screen_log_2026-11-29.md:218`). No 504-test crypto screen exists here |
| 6 | "The FX Hammer strategy collapsed upon replication" | **NOT IN THE PACK** | No file in `research/` or `reports/` mentions an FX Hammer |
| 7 | **"12-month TSMOM on diversified futures is the proven, viable playbook, Sharpe 0.5-1.0"** | **CONTRADICTED** | `T235_TSMOM_2026-11-30.json`: 293 months, +32.16 bp/month net, t=1.894, t_IS=1.65, **t_OOS=0.927**, verdict **REFUTED**. `T242_LONGPANEL_TSMOM`: **5 of 5 FAIL**. `T243_LONGPANEL_MA200`: every line FAIL, "no \|t\| approaches 2.8 in both halves". `T239_XASSET_MA200`: **4 of 4 FAIL** |
| 8 | "Volatility targeting improves Sharpe" | **CONTRADICTED** | T304: "vol-target no risk-adjusted gain". My own variance-swap sizing study: volatility targeting adds +0.045 out-of-sample Sharpe, which is inside noise |
| 9 | "Expect a 35-40% win rate with high payoff" | **DOES NOT HOLD HERE** | The TSMOM test actually won 59% of months net and still failed significance — the failure is in the effect size, not the hit rate |

## What this changes

Nothing in the current plan, and one thing worth recording: **TSMOM was already eliminated before this
review arrived.** The reviewer presents it as the safe fallback, which is precisely the role it played in
my own search — and it did not survive a sealed test on 293 months with a date-clustered standard error.

What is left standing after both my tests and this review:

1. **Volatility level is forecastable** (HAR, or implied vol where it exists). It is a sizing input, not
   an edge.
2. **No directional signal survives costs** in any class I have tested.
3. **The variance risk premium is the only positive-expectation structure found**, and its gate does not
   work (best Bonferroni-corrected p 0.33).

## Method note

A review that cites numbers to "the pack" should be checked against the pack before it is adopted.
Three of nine claims here could not be located in this repository at all, and one of those (the 504-test
crypto screen) is the kind of number that would have changed a conclusion if it were real.
