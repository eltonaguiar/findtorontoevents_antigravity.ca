# Pre-registration — matrix extension to FOREX and FUTURES (sealed 2026-11-30)

**Why.** The 512-cell run (`research/PREDICTABILITY_MATRIX_2026-11-30.md`) covered STOCKS (263),
ETF (124), CRYPTO (90) and OTHER (35) cells and **zero FOREX and zero FUTURES cells**. Root cause
found after the run, not before any of its results were read for this purpose: two defects in
`tools/research/predictability_matrix.py` —

1. `classify(..., kind="panel")` tested `"_X_" in base` / `"_F_" in base`, but longpanel names are
   `AUDUSD_X`, `CL_F` (no trailing underscore), so all 24 FX/FUTURES series were labelled `OTHER`;
2. FX series carry `volume == 0` on every bar, so `vol_z` was all-NaN and `run_cell`'s `dropna()`
   removed every row, silently returning `None` for the whole class.

Both are fixed. This addendum re-registers the missing asset classes with the *same* protocol,
sealed before the extension run.

**Universe.** The 17 pairs (`AUDUSD_X`, `EURUSD_X`, `GBPUSD_X`, `NZDUSD_X`, `USDCAD_X`,
`USDCHF_X`, `USDJPY_X`, `EURGBP_X`, `EURJPY_X`, `GBPJPY_X`, …) and 7 futures (`CL_F`, `GC_F`,
`HG_F`, `NG_F`, `SI_F`, `ZC_F`, `ZS_F`) in `data/cache/longpanel/`.

**Protocol.** Identical to `prereg_predictability_matrix_2026-11-30.md`: causal features only,
expanding-window (`MAX_TRAIN` 4000) HistGradientBoosting, 3 contiguous test blocks over the last
45 % with a purge gap equal to the horizon, base-rate and shuffled-training-label nulls,
horizons 1/2/3/5/7 days, gate = pooled AUC ≥ 0.55 **and** AUC−null ≥ 0.02 **and** AUC > 0.50 in
≥ 2/3 folds **and** n_test ≥ 500.

**Counting.** 24 series × 5 horizons = 120 cells. Bonferroni α = 0.05/120 = 0.00042 per cell, applied
on the follow-up validation (non-overlapping rows + label permutation), not on the gate.

**What a pass would and would not mean.** A gate pass makes a cell a *candidate* for FX/commodity
only. It is not an edge, and it would still have to survive: non-overlapping evaluation, the
permutation null, a cost of 2 bp round trip, and a walk-forward holdout that post-dates this run.

**Expected outcome.** A null, given everything already measured. The purpose is to close the
coverage hole so "we tested every asset class" is true, not to fish for a pass.
