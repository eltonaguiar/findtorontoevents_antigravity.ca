# 2026-12-15 — Residual pandas 3.1.2 / numpy floor conflicts (#2356 follow-up)

## Broken
PR #2359 raised the numpy pin to `>=2.0.2` only in the root
`requirements.txt`. Two other requirement files still pinned an old numpy
1.x next to `pandas==3.1.2` (pandas 3.1.2 requires numpy>=2.0.2):

- `non_crypto_agent/requirements.txt`: `pandas==3.1.2` + `numpy==1.26.4`
- `trading_system/requirements.txt`: `pandas==3.1.2` + `numpy==1.26.0`

## Changed
- Replaced `numpy==1.26.4` with `numpy>=2.0.2` in
  `non_crypto_agent/requirements.txt`.
- Replaced `numpy==1.26.0` with `numpy>=2.0.2` in
  `trading_system/requirements.txt`.

## Verified
- `pip install --dry-run` resolves `non_crypto_agent/requirements.txt` for Python 3.12.
- `trading_system/requirements.txt` dry-run is blocked by a pre-existing unrelated
  package (`uvloop==0.19.0` has no wheel for the test platform); the pandas/numpy
  pair matches the root requirements.txt fix that already resolves.
