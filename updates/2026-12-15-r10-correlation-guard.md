# 2026-12-15 — R10 cross-asset correlation guard

## What was missing

OVERALL Section 4 R10 (P1, OPEN) required every candidate to report factor betas
(SPY, HYG, TLT, GLD, carry) with pairwise |corr| > 0.6 merged into one sleeve so
correlated trials count once. There was no deterministic tool or snapshot for it.

## What changed

- Added `tools/correlation_guard.py` (stdlib only): OLS factor betas, R², pairwise
  exit-month return correlation, union-find sleeve merging at |corr| > 0.6,
  independent trial count, strict gate exit 2 on insufficient factor coverage.
- Added `tests/test_correlation_guard.py` (4 tests): exact coefficient recovery,
  merge chain + trial counting, insufficient-data strict gate, missing-factor flag.
- Added snapshot input/result under `docs/review_2026-12-15/` for 5 strategy-hub
  ETF sleeves (ETF_MOM_126, ETF_SECTOR_ROT_63, HERMES-ETF-MOM63-T3, ETF-SWEEP-1/2).
- Documented the rule, run command, results and limitations in
  `docs/R10_CORRELATION_GUARD.md`.

## Result

5 sleeves -> 3 independent sleeves (cluster SWEEP-1 + SWEEP-2 + MOM_126; standalone
SECTOR_ROT_63 and HERMES-ETF-MOM63-T3). Gate pass; no flags. SPY betas 0.54-0.78.

## Verification

`python -m pytest -q tests/test_correlation_guard.py` -> 4 passed.
`python tools/correlation_guard.py --input ... --strict` -> exit 0, gate_pass=true.
