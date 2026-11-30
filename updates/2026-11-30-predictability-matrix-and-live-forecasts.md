# Cross-asset predictability matrix, one stress-tested candidate, and a live forecast ledger

**Date:** 2026-11-30
**Branch:** `ml/vol-overlay-carry-equity-tests-20261130` (not pushed)

## What was broken / missing

The fleet's ML work had produced nulls one strategy at a time, but nobody had asked the inverse
question with a single harness: *is any symbol/horizon measurably predictable at all, and does volume
or market capitalisation explain it?* The peer's 700-item todo set
(`research/ML_PREDICTABILITY_TODO_100_PER_CLASS_2026-11-30.md`) framed the question but had no runner
that could fail. Two specific traps were unaddressed: (a) comparing an AUC to 0.50 instead of to a
shuffled-label null, and (b) scoring overlapping forward labels as if they were independent.

## What was added

| Path | Purpose |
|---|---|
| `tools/research/predictability_matrix.py` | 512-cell matrix: one pipeline, 3 walk-forward folds, purge gap = horizon, base-rate **and** shuffled-label nulls per cell |
| `tools/research/validate_winner.py` | Stress-test one cell: non-overlapping stride, 100–200 label permutations, costed rule economics, parameter sensitivity, Bonferroni |
| `tools/research/volume_size_diagnostics.py` | Volume-tercile and market-cap-quintile AUC with a permutation null *inside* each bucket |
| `tools/research/live_forecast.py` | Live next-bar forecast, isotonic-calibrated on its own OOS folds, with an explicit "is this an edge" label |
| `tools/research/monitor_forecasts.py` | Resolves logged forecasts as bars arrive; prints hit rate, Brier vs base rate, calibration table |
| `research/prereg_predictability_matrix_2026-11-30.md` | Protocol sealed before the first run |

## Results

- **512 cells, 1 passes the pre-registered gate** (ETHUSDT, 4h bars, 16h horizon: AUC 0.5544).
- The matrix's own distribution shows why that is not a finding: mean AUC 0.5050, SD 0.0161, max
  3.07 SD, while the expected maximum of 512 pure-noise cells is ≈3.5 SD.
- Non-overlapping re-test: ETH **AUC 0.566, acc 55.4% vs 51.1% base, permutation p = 0.010**, stable
  across depth/iteration settings (0.542–0.573) — but **Bonferroni p = 1.000** over 512 trials, and the
  best costed rule is +16.5 bp/trade at **t = 1.10**.
- Equities: SPY 16h gets direction right 62.4% vs a 55.9% base rate yet nets **−0.5 bp/trade**; PYPL
  3d and AVGO 5d degrade to AUC 0.528/0.540 on non-overlapping rows.
- Volume/size: the largest-cap quintile shows AUC 0.643 (p = 0.012) but the **highest-volume bucket is
  the weakest** (0.543, p = 0.08) — no mechanism, and 8 bucket tests make one p≈0.01 expected.
- 11 live forecasts logged with calibrated probabilities; only ETH's 16h is labelled a candidate.

## Verification

- `py_compile` clean on all five new modules; every script exits 0.
- Matrix reproducibility: seed 20261130, 512 cells on re-run; thread pinning (`OMP_NUM_THREADS=1`)
  is required — unpinned, 10 workers × 20 OpenMP threads made 98 cells exceed 600 s, pinned the whole
  matrix takes ~2 minutes.
- Non-overlap is asserted by the stride inside `validate_winner.py`, and the permutation null is
  reported next to every gate cell rather than in place of it.
- `monitor_forecasts.py` run after logging: 11 forecasts, 0 resolvable yet (equity horizons are
  intraday-to-5-day; nothing had closed), ledger round-trips as valid JSONL.

## What this does NOT establish

No edge is claimed. The only forward-testable candidate is ETH 4h/16h, and it needs a resolved
forward ledger (≈300 non-overlapping trades) before any corrected claim is possible. Nothing was
promoted, wired into `production_scanner`, or written to a picks table.

## Addendum — iteration 2 (cross-sectional + LLM hypothesis)

Added `tools/research/crypto_cross_sectional.py`, `cross_sectional_daily.py` and
`funding_extreme_reversion.py`, each reporting gross next to net.

- Crypto 4h cross-section: gross long/short ≈ 0 at every lookback; the −14 to −17 bp net with
  t ≈ −4 to −5 is entirely the 20 bp cost. Pooled cross-symbol model OOS AUC 0.534, book −18.8 bp.
- Daily cross-section: crypto's only positive cell (21d/5d, +63 bp net, t 2.52) has an OOS half at
  a third of the IS half (t 1.18); equities' 1-day cells are a real reversal (gross −9.3 bp, t −9.3)
  smaller than cost.
- The long-only reversal book is positive on net (+111 bp, t 4.20) and **negative vs the equal-weight
  universe** (−6.6 bp, t −1.66) — beta, caught by the excess column before it could be believed.
- LLM-sourced funding-extreme reversion: gross +35.4 bp IS (t 3.61) → **−25.4 bp OOS (t −2.23)**,
  net −35.4 bp. Refuted on a sign flip.

Verification: all three scripts `py_compile` clean and exit 0; every result JSON validated by the
same load-and-print path used to produce the tables above; no result promoted, wired, or written to
any picks table.
