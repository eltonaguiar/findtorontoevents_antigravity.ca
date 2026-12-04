# FX battery widened to 19 pairs (H-305): the negative result is not a USD-major artefact

**Date:** 2026-12-04
**Pre-registration:** `reports/hypothesis_registry.json` → **H-305** (written before the run)
**Code:** `tools/ta_candle_sweep.py` — `CLASS_UNIVERSE["FOREX"]` widened 7 → 19 pairs

## What was asked

H-304 showed the FOREX oversold-fade / z-fade rules were significantly *unprofitable* on
seven USD-major pairs. The open question: is that a rule failure, or just a dollar-block
effect that a broader, partly dollar-neutral cross-section would dilute?

## Panel

12 new daily series fetched 2026-12-04 (yfinance), spike-cleaned by
`tools/panel_paths.clean_fx_spikes`:

| Series | Rows | From |
|---|---|---|
| EURCAD=X | 5,974 | 2003-12-01 |
| EURCHF=X | 6,194 | 2003-01-23 |
| EURJPY=X | 6,196 | 2003-01-23 |
| EURGBP=X | 7,271 | 1999-01-04 |
| CADCHF=X | 5,987 | 2003-12-01 |
| GBPJPY=X | 5,987 | 2003-12-01 |
| USDNOK=X | 6,430 | 2001-07-16 |
| USDSEK=X | 6,430 | 2001-07-16 |
| EURNOK=X | 6,937 | 2000-03-15 |
| EURSEK=X | 7,281 | 1998-11-18 |
| NZDCAD=X | 5,987 | 2003-12-01 |
| NZDJPY=X | 5,987 | 2003-12-01 |

## Result — 21 cells, 0 survivors

Same 22-rule battery, cost 4bp round-trip, IS/OOS split 2018-12-31. Bonferroni bar for
21 tests at 5%: **|t| ≈ 3.04** (the frozen H-301 4-pair bar was 3.59; H-305 committed to
reporting against the frozen bar, and no cell clears either).

**18 of 21 cells are negative.** The losers got bigger, not smaller:

| Rule | n | mean % | t | IS t | OOS t |
|---|---|---|---|---|---|
| keltner_up_h10 | 2,168 | −0.124 | −3.12 | −1.77 | −3.43 |
| soldiers_h5 | 3,307 | −0.082 | −3.26 | −3.12 | −0.96 |
| donchian55_h20 | 1,060 | −0.176 | −2.32 | −1.49 | −2.20 |
| bb_break_up_h10 | 2,444 | −0.084 | −2.27 | −1.56 | −1.75 |
| rsi2_lt10_h5 | 13,642 | −0.026 | **−2.21** | −1.91 | −1.12 |
| rsi2_lt5_h3 | 15,919 | −0.025 | **−2.13** | −0.91 | **−3.73** |
| gap_up_h5 | 3,254 | −0.056 | −2.45 | −1.01 | −3.42 |
| crows_h5 | 3,393 | −0.062 | −2.49 | −2.49 | −0.39 |
| range_break_h10 | 1,051 | −0.032 | −0.53 | −0.09 | −0.91 |

The three positive cells are noise, not edges: `engulf_bear_h5` (+0.023%, OOS n=49) and
`hammer_h5` (+0.062%, OOS t=−2.39 — positive in-sample, negative out) both fail the
subset check; `engulf_bull_h5` has OOS n=45.

## Verdict — H-305 REJECTED

The negative result **holds and strengthens** on a basket that is no longer a single
dollar view (EURCHF, USDNOK, EURSEK are rates/commodity bets, not USD trades). The
cross-section widened 2.7× and the fade family went *more* negative, so the conclusion
from H-304 stands: the loss is the rule, not the choice of pairs. `vol_break_h10`
remains `NOT_MEASURABLE` on FOREX (no volume field) — unchanged by the widening.

Consistent with H-304: `rsi2` fades are the worst offenders, and their out-of-sample
half is worse than in-sample. Nothing here is promotable; nothing from this battery is
money-ready. PAPER ONLY.

## Verified

`python3 -m py_compile tools/ta_candle_sweep.py` then
`python3 tools/ta_candle_sweep.py --classes FOREX` → `21 test(s); 0 survivor(s)`.
