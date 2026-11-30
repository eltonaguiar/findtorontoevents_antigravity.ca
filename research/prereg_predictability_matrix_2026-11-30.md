# Pre-registration — cross-asset multi-horizon predictability matrix (2026-11-30)

Sealed before the first run of `tools/research/predictability_matrix.py`.

Question: at 1h / 4h / 1d / 2d / 3d / 5d / 7d, **is any symbol predictably directional**, and do
volume or size explain whatever predictability appears?

## Design

- **One pipeline for every series.** No per-symbol feature or hyper-parameter tuning — a tuned
  winner is not evidence of predictability, it is evidence of the search.
- Features (all causal, computed on bar `t` only): log returns at lags 1/3/5/10/20, realised vol over
  10/20 bars and their ratio, bar range and body normalised by close, volume z-score (20), log dollar
  volume, close z-score over 20 bars, distance to the 20/50-bar mean.
- Label: direction of the return from `close[t]` to `close[t+h]`, `h` in bars of that series.
- Model: `HistGradientBoostingClassifier(max_iter=60, max_depth=3, learning_rate=0.08,
  min_samples_leaf=40)`, fixed seed.
- Validation: **walk-forward, expanding window, 3 contiguous test folds**, with a **purge gap of `h`
  bars** between train end and test start so no training label overlaps the test window.
- Two nulls, both reported for every cell:
  1. **base rate** — the test window's own up-share and the majority-class accuracy;
  2. **shuffled label null** — the identical pipeline with the *training* labels permuted, one
     rep, scored on the same test block.
- Per-symbol stability: pooled AUC plus the three fold AUCs.

## Gate for "predictable" (a cell must clear all four)

1. pooled out-of-sample **AUC ≥ 0.55**;
2. pooled AUC exceeds the **shuffled-label null AUC by ≥ 0.02**;
3. AUC **> 0.50 in at least 2 of 3 folds**;
4. **n_test ≥ 500** bars.

Multiple testing: the run is one trial per (series, horizon) cell; the count is recorded in the
artifact and the Bonferroni/DSR bar is quoted for the winner. A cell that clears the gate is a
**candidate**, not a result, until it also survives the live forward log.

## Volume / size diagnostics (pre-specified)

On the best daily-equity cell only: split the pooled test rows by **volume tercile** (thresholds from
the training window) and by **market-cap quintile** (shares outstanding × close, point-in-time from
`data/cache/fundamentals_shares_v2`), and report AUC inside each bucket plus the shuffled-null AUC
inside that same bucket. "Volume matters" requires the high-volume bucket's AUC to beat its own
shuffled null, not merely to exceed the low-volume bucket.

## What would make me say the theory is right

A single (symbol, horizon) cell passing all four gate items, with the volume/size cut showing the
effect concentrated where the mechanism predicts, **and** the live forward prediction resolving in the
same direction with a calibrated probability. Anything less is reported as no demonstrated edge.
