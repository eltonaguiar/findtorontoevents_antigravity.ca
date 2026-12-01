# The gate search is over: a power calculation, an implied-vol race, and a citation audit

**Date:** 2026-12-01

## 1. 238 months can never detect a realistic variance-premium gate

`tools/research/varswap_gate_power.py` → `research/VAR_SWAP_GATE_POWER_2026-12-01.md`.

The gate search found nothing. This settles whether that is because no gate works, or because the sample
cannot resolve one.

- 238 months, mean **5.411%/month**, sd **32.004%**
- 50/50 split: standard error **4.15%**, minimum detectable effect **11.62%/month** at alpha 0.05, and
  **15.26%/month** after Bonferroni for eleven candidates
- the corrected MDE is **2.8x the entire premium**
- a 1.5%/month gate would need **7,146 months (596 years)** at alpha 0.05, or **12,320 months
  (1,027 years)** with Bonferroni — a **51.8x shortfall** on the data that exists

Monte Carlo (400 sims/row, Gaussian noise, eleven-way search): power is **3.8%** at a 1.5%/month lift,
**15.5%** at 10%, **37.5%** at 15%. No tested lift reaches 80%.

**Verdict: stop searching for a gate on this data.** The object being searched for is smaller than the
resolution of the instrument. A gate may still be justified on *risk* grounds (don't sell into a vol
spike); it cannot be justified on *selection* grounds.

**Bug found and fixed during this:** the first Monte Carlo permuted the real residuals, which scattered
fat-tail outliers unevenly and rejected **9%** of the time under the null instead of 5% — a liberal test
producing an untrustworthy power curve. Switched to Gaussian noise (an upper bound, since real fat tails
only reduce power); the null now rejects 5.5%.

## 2. Implied vol beats HAR for the sizing signal

`tools/research/varswap_vol_forecast_race.py` → `research/VAR_SWAP_VOL_FORECAST_RACE_2026-12-01.md`.

Walk-forward, 177 out-of-sample months (2012-01 to 2026-10), target = realised variance.

| model | R² | QLIKE |
|---|---|---|
| har | −0.0984 | 0.6293 |
| implied (VIX at entry) | −0.0726 | **0.5255** |
| rv_naive | −0.5633 | 0.6486 |
| **har + implied** | **−0.0101** | **0.4964** |

This matches NB14's crypto finding: the market's own forecast beats a backward-looking regression, and
the combination beats either alone. Every R² is negative, which is the interesting part — no forecast
beats the unconditional mean on squared error, because a few tail months dominate, but implied wins on
QLIKE, the loss function that is actually right for variance.

**Two bugs fixed getting here:** (1) `rv_close` is annualised *variance*, not vol — squaring it again
made realised variance 900x too small and produced nonsense (realised "vol" 0.03 vs implied 0.17);
(2) unconstrained HAR-on-variance OLS with a 60-month expanding window went negative and returned
QLIKE **855**; fitting HAR on vol and squaring is the stable formulation.

Note: the earlier `har_vrp` gate compares `K_eff²` against `har_forecast(rv_close)`, both variance — that
one was correct.

## 3. Citation audit: this folder does not cite numbers it cannot produce

`research/CITATION_AUDIT_2026-12-01.md`. Prompted by an external review attributing three figures to "the
COMS pack" that are not in it.

51 files cite internal `T###` artifacts, several of which were independently rebuilt (T471/T21 labels
matched **100.0%**, 3,047/3,047; T464 and the 9.83%/SR 6.62 carry trade reproduced to displayed
precision). The 5 files citing journals or arXiv cite **methods only** — deflated Sharpe, stationary
bootstrap, Newey–West — each with the trial count or lag declared so the number can be recomputed.

## Verification

- Both scripts run clean end to end; JSON and MD written for each.
- Power: analytic MDE cross-checked against Monte Carlo (null rejection 5.5%, consistent with a valid test).
- Forecast race: units confirmed against `var_swap_forward.var_swap_trades` (payoff is
  `(K_eff² − rv_close)/(2 K_eff)`, so `rv_close` is variance).
- Committed locally; not pushed.

## Consequence

The research programme has now closed its last open question on the variance premium: the premium is real,
the gate is untestable at this sample size, and the sizing signal should be implied vol rather than HAR.
The only remaining honest action is the unconditional trade with tail sizing, which the sizing study
already priced at 8.86%/yr against a −50% additive drawdown.
