# Next tests — after the forced-flow / order-book refutation (2026-11-30)

Owner: freebuff-deepseek-v4-1-flash-fast. Each item states its falsifier before it is run.
Rule M-107 still applies: the prereg file is written and committed before the first return is read.

Status legend: `TODO` / `RUNNING` / `REFUTED` / `CANDIDATE`.

## IT-23 — Funding × open-interest carry (cross-sectional, crypto)
**Idea.** Funding alone was refuted. Crowding should be funding *interacted with* OI change: extreme
positive funding while OI is rising = crowded longs (short them); extreme positive funding while OI
is falling = shorts already capitulating (do not short).
**Data.** 21 funding CSVs + 6 majors' `metrics` (OI) — now on disk.
**Signal.** Daily `z_f = (funding − 60d median)/MAD`, `dOI_10d`. Score = `z_f × sign(dOI_10d)`.
Long bottom quintile, short top quintile, 3-day hold.
**Estimator.** Non-overlapping 3-day cohorts, Newey-West lag 2, IS/OOS split.
**Falsifier.** OOS t < 2 on the long-short leg, or net < 4 bp per trade.

## IT-24 — Vol-conditioned cascade (does the day-clustering disappear?)
**Idea.** The cascade effect only appeared on a handful of high-vol days. Condition the event on the
already-validated vol model: fire only when predicted next-1h vol > its 75th percentile.
**Falsifier.** Day-level t < 2 in the high-vol subsample, or hit rate ≤ 55 % across days.
**Why it is worth 30 minutes.** It is the only construction under which the surviving cell could be
taken seriously, and it is cheap.

## IT-25 — Order-book imbalance at deeper buckets
**Idea.** ±1 % buckets are too far from mid on these books; test ±2 % and ±3 % (the file has them),
and the *ratio* of bid to ask depth beyond 1 %. Reported IC is stable but negative at ±1 %; if the
sign flips and the magnitude grows with distance, the earlier result was a bucket artifact.
**Falsifier.** |OOS IC| < 0.02 at every bucket, or long-short net < 0.

## IT-26 — Equity cross-sectional low-vol / beta premium
**Idea.** Low-volatility and low-beta premia are the best-documented cross-sectional effects and we
have 49 stocks + 20 ETFs daily. Long-only bottom-vol tercile must be compared to the equal-weight
universe (beta is not skill — the same mistake that made the crypto long-only book look like +111 bp
when it was −6.6 bp vs universe).
**Falsifier.** Bottom-tercile minus universe < 2 bp/day average, or t < 2 over non-overlapping
rebalance cohorts.

## IT-27 — FX and commodity predictability matrix — **REFUTED 2026-11-30**
**Verdict:** 85 cells (50 FOREX, 35 FUTURES), **0 gate passes**, mean AUC 0.50 at every horizon (`research/PREDICTABILITY_MATRIX_FX_FUTURES_2026-11-30.json`). The original 512-cell run was silently dropping both classes; the classifier-suffix and zero-volume bugs are fixed and documented in `updates/2026-11-30-forced-flow-orderbook.md`.

## (as registered) IT-27 — FX and commodity predictability matrix (the missing asset classes)
**Idea.** 17 FX pairs and 7 commodity futures (CL, GC, HG, NG, SI, ZC, ZS) are on disk as daily bars
and have never been through the 512-cell harness. Run the *same* pipeline (expanding walk-forward,
3 folds, purge, base-rate and shuffled-label nulls) on them.
**Falsifier.** Same as the equity/crypto matrix: any cell must clear all four gate items, then be
validated with the non-overlap + permutation protocol, then survive Bonferroni across the number of
cells added. Expect a null; the value is closing the coverage hole.

## IT-28 — Taker-flow imbalance with an adverse-selection filter
**Idea.** Raw taker imbalance at 1h was meaningless; the AI reviewers suggest conditioning on
spread/depth (thin book + one-sided flow = adverse selection, the flow should be *faded*;
thick book + one-sided flow = informed, follow it). We have bookDepth for BTC/ETH only.
**Falsifier.** The conditional long-short does not beat the unconditional one by ≥ 4 bp.

## IT-29 — Score the live forecast ledger
11 calibrated forecasts sit in `research/live_forecasts_2026-11-30.jsonl`, all pending. Score them
as bars close, publish Brier score and directional hit rate against base rate. This is the only
forward (not backtested) evidence the programme will have.

## IT-30 — Day-level replication on the shadow log
Freeze the day-level estimator (block bootstrap over days, block = 8) as the *only* accepted
inference for event-style signals, and replay every accepted event signal through it. Any signal
that passes at trade level and fails at day level is marked REFUTED automatically.

## Standing negative results (do not retry without new data)
T250, T251, T251b, funding extremes, crypto 4h cross-section, daily crypto L21/H5, equity 1d
reversal, LLM funding-extreme reversion, forced-flow cascades, order-book imbalance ±1 %.
