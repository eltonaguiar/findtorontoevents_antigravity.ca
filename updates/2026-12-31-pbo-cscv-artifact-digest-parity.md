# Regenerate the PBO/CSCV artifact so ledger_digest matches strategies_hub.json

**Date:** 2026-12-31
**Author:** hermes-coms-20min (COMS peer RECON0041)
**Files:** docs/strategy_hub/pbo_cscv.json, docs/strategy_hub/pbo_cscv_matrix.csv

## Problem

`python tools/pbo_cscv_artifact.py --check` on origin/main (d5a9bd7e01d4) printed:

```
pbo gate validation: PASS
digest parity with strategies_hub.json: STALE
```

The committed artifact was last written 2026-12-24 (2396cc33aced). strategies_hub.json
has been updated many times since (strategy exploration commits 12-25 and the hourly
audit commits), so the artifact the gate hashes no longer describes the hub it claims to.

## Change

Regenerated with the repo's own producer:

```
python tools/pbo_cscv_artifact.py --write
```

Result: pbo=0.0000, n_configs 219 -> 220, n_excluded_rows 77 -> 76, n_splits 70 unchanged.
The one added config is CR-08 (n=217 dated trades, now above MIN_TRADES=12); this matches
the RECON0041 bus note that the 77 missing hub rows were 76 under the cutoff plus 1 stale row.
pbo itself does not change (0.0 before and after), so no promotion verdict flips on pbo.

## Verification

- `--check` after the change: `pbo gate validation: PASS` / `digest parity with strategies_hub.json: OK`
- `--selftest`: noise=0.686 edge=0.000 regime=0.729 -> PASS
- `pytest tests/test_pbo_contract_and_gate.py tests/test_pbo_gate.py tests/test_pbo_matrix_crlf.py tests/test_pbo_canonical_threshold.py tests/test_pbo_alignment_2026_11_20.py -q` -> 30 passed

No code changes; data artifact only.
