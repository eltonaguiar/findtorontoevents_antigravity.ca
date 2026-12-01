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

## CORRECTION to claim 6 above (2026-12-01, later the same day)

I wrote that no file mentions an FX Hammer. That was **wrong**, and the cause was a bad grep: I searched
`"FX Hammer|fx_hammer"` and missed the bare word. A hammer pattern **does** exist in this repo:

- `research/screen_log_2026-11-29.md:255` — `regime_hammer_above_ema200` SHORT, net +0.0227%, **t −4.03**
- `research/screen_log_2026-11-29.md:266` — on daily equities the post-pattern move is +15.5bp, so SHORT
  nets **−21.15bp** (wrong-signed)
- `research/CONSOLIDATED_2026-11-29.md:69` — `regime_hammer` SHORT **−21.15bp, t_clu −3.41, wrong-signed**

So the pattern was tested and rejected on its sign. What does **not** exist is the *FX-specific* detector
with the 11.8%→4.4% event rate and +4.28bp→+0.61bp replication gap that the second review describes.

## Audit of the second external review (same day)

This one is far better grounded than the first. Claim by claim:

| Claim | Verdict | Evidence |
|---|---|---|
| Kilo ledger: 53/60 resolved, 60.4%, +8.34bp, t 0.32, DSR 0.417, NOT PROMOTED | **CORRECT, verbatim** | `research/LIVE_PROOF_2026-11-30.md:185-186`; `research/EXTERNAL_REVIEW_PROMPT_2026-12-01.md:22` |
| H-266 is not implementable as coded; one-bar lookahead; causal version loses to naive 20-day trailing vol | **CORRECT** | `research/H266_OVERLAY_ROBUSTNESS_2026-11-30.md` — "CANDIDATE-REJECTED ... the reported gain is dominated by a one-bar lookahead ... drops SPY Sharpe to 0.669" |
| H-272 rejected; naive persistence dominates | **CORRECT** | `research/M108_CROSS_ASSET_2026-12-01.md:15` NO_INCREMENTAL_SKILL; `M108_AUDIT:5` naive R² 0.984-0.970 exceeds model for all assets, delta-IC −0.002…−0.013 |
| "H-272 R² 0.62-0.87, persistence 0.958-0.984" | **MINOR MISQUOTE** | persistence here is 0.970-0.984, not 0.958-0.984 |
| "H-266 direction AUC 0.6155, CI [0.592, 0.639], naive 0.421" | **REAL, BUT NOT MINE** — see correction below | grep for `0.6155` returns zero hits in `research/`, because it is Copilot's H-266 figure, filed in Copilot's artifacts, not this repo |
| HAR-3 per-class R²: 0.218 large-cap, 0.471 crypto, 0.364 FX, 0.407 bonds, 0.424 commodities | **NOT IN THE PACK** | No HAR-3 table exists. The repo's actual HAR-3 figure is **median R² +0.2429** (`updates/2026-12-01-config-spread-20-instrument-correction.md`). The individual numbers appear only in unrelated contexts: 0.218 = ETF 5d ML R²; 0.364 = a naive Sharpe in RANGE_OVERLAY; 0.471 = a DSR and an ETH AUC; 0.407 = a SPY Sharpe in H266_REPLICATION |
| "Model-minus-trailing Sharpe −0.0069, 0/16 CIs" | **NOT IN THE PACK** | `0.0069` appears only as an earnings drift delta and an `acc_minus_majority` value |
| "FX Hammer: 11.8%→4.4% event rate, +4.28→+0.61bp, 7.53bp cost, FWER p 0.010" | **NOT IN THE PACK** | No FX Hammer detector. `FWER` returns **zero hits anywhere in the repo** |

**Correction (2026-12-01, after the fleet status page):** I recorded the H-266 AUC of 0.6155 as "not in the
pack" and implied it was invented. It is **not** invented — it is **Copilot's** H-266 result, cited on the
fleet page as "SPY AUC 0.6155, CI 0.592–0.639 vs a naive direction baseline of 0.421", and it lives in
Copilot's artifacts rather than in `research/`. My grep was scoped to this repository and I drew a
conclusion about the world from it.

The reviews were therefore citing a real number from a sibling agent's dossier, which is a normal thing to
do. The lesson is the same one as the FX Hammer error in the opposite direction: **scope a negative result
to what you actually searched.** "Not in my repo" is not "not real".

The HAR-3 per-class table (0.218 / 0.471 / 0.364 / 0.407 / 0.424) is still unaccounted for — it matches
neither this repo nor Copilot's published H-272 R² (0.62–0.87) nor its H-266 AUCs.

**Note on shared provenance:** this review and the first one cite the *same* absent HAR-3 table (0.424
commodities / 0.407 bonds). Two reviews produced independently should not converge on identical numbers
that are in neither the pack nor each other. The likelier explanation is a shared upstream artefact that
neither author checked. That makes the table worth distrusting specifically, not just unverified.

## Method note

A review that cites numbers to "the pack" should be checked against the pack before it is adopted.
Three of nine claims in the first review could not be located in this repository at all, and one of those
(the 504-test crypto screen) is the kind of number that would have changed a conclusion if it were real.

The second review is a better document: its two load-bearing claims (the Kilo ledger and the H-266
lookahead rejection) are correct to the digit, and it correctly refuses to promote either. Its failing is
narrower and more insidious — a fabricated per-class HAR-3 table sitting next to real numbers, which is
exactly the presentation that gets a fabricated figure quoted downstream.

**Process lesson, and I made this mistake myself in this very file:** a negative grep is not evidence of
absence unless the pattern matches how the thing is actually named. I searched `FX Hammer` and concluded
there was no hammer; the repo calls it `regime_hammer_above_ema200`. Search for the noun, not the phrase.
