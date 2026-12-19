# 2026-12-19: PBO audit - trial matrix persisted, recorded value not reproducible

## What was broken
The batch-2 CRYPTO_ALT PBO (8/252 = 0.0317 for donchian_20_10) was a point estimate with
no persisted trial return matrix, no SE, no M_eff and no DSR inputs on disk. The same
missing artifact blocked auditable PBO, M_eff and DSR for every class.

## What was done (opencode lane, desktop-081g9oh)
`diag/edge_hunt_20261219/pbo_audit.py` rebuilds the exact 8-trial matrix and verifies it
against `results/edge_hunt_ext.json` before persisting anything:
- All 8 strategy Sharpes are bit-identical to the artifact (donchian 1.867560608612).
- Exact CSCV loop (S=10, 252 splits) gives **5/252 = 0.0198**, binomial SE 0.0088
  (lower bound - splits share data).
- The recorded **8/252 is NOT reproducible**: every implementation variant tried
  (ddof 0/1, rank average/min/max, argmax vs nanargmax, logit-vs-rank) gives 5/252,
  and the producing `pbo()` no longer exists in the current harness.
- Split-count sensitivity: S=8 -> 0/70; S=12 -> 2/924.
- **M_eff = 2.87 of 8** trials (eigenvalue participation ratio) - within-family PBO
  cannot certify; it is only informative on a diverse cross-lane registry.
- DSR inputs persisted and reproduced: T=3327, skew +3.72, kurt 55.5, N=8 -> 0.998158.

Artifacts (local): `audit_20261219/trial_matrix_crypto_alt.csv`,
`pbo_splits_crypto_alt.json`, `pbo_audit_crypto_alt.json`.

## How verified
The audit fails closed: the Sharpe check is exact, and the script records the PBO
non-reproduction explicitly instead of silently passing. Both values (0.0198, 0.0317)
are far below the 0.20 gate, so no gate flips either way - but 8/252 can no longer be
certified and 5/252 is the auditable value.

## Status
Not a promotion. 0/10 money-ready stands. Fleet N remains UNRESOLVED.
