# audit3 evidence registry: canonicalize the deprecated MEME alias

**Date:** 2026-12-16
**Branch:** fix/2394-audit3-meme-canonical
**Related:** #2394 (CI failure digest)

## What was broken

`CI Tests` was red on `main` (runs 49895651568, 49851794814) in shard 1/3:

```
FAILED tests/test_audit3_evidence.py::test_real_repo_payloads_ingest_end_to_end
AssertionError: {'asset_class_claimed': 'MEME', 'asset_class_derived': 'MEME', ...}
assert 'MEME' in {'BOND','COMMODITY','CRYPTO','EQUITY','ETF','FOREX','FUTURES',
                  'PENNY_STOCK','MEMECOIN','UNKNOWN'}
```

The registry's own enum (`CLASSES`) and the test's `allowed` set use the canonical
`MEMECOIN`, but real backtest payloads still ship the deprecated `MEME` alias
(declared canonical in `alpha_engine/asset_class_labels.py`). `derive_asset_class`
passed the claim through unchanged, so a `MEME` claim produced a
`asset_class_derived` value outside the enum. The `coverage ratchet (gating)` job
was also red only because it fails when any shard fails.

Two separate leaks of the alias:
- `CLASS_TOKENS` mapped both `MEMECOIN` and `MEME` filename tokens to `MEME`.
- `derive_asset_class` / `class_is_mismatch` / the record's `asset_class_claimed`
  used the raw uppercased claim.

## What changed

`alpha_engine/audit3_evidence.py`
- New `_canon_class()` normalizes a class string through
  `alpha_engine.asset_class_labels.normalize` (with a local alias fallback so a
  missing import cannot crash ingestion).
- `derive_asset_class`, `class_is_mismatch`, and `_record`'s
  `asset_class_claimed` now use `_canon_class` instead of `_norm_symbol`.
- `CLASS_TOKENS`: `MEMECOIN` and `MEME` filename tokens both map to `MEMECOIN`.

`tests/test_audit3_evidence.py`
- Regression assertions: `derive_asset_class(None, "MEME") == "MEMECOIN"` and the
  result is always inside the enum.

## How it was verified

- `python -m pytest tests/test_audit3_evidence.py -q -p no:seleniumbase`
  → 15 passed, in a clean worktree checked out at `origin/main`.
- Regression proof: reverting only `alpha_engine/audit3_evidence.py` in that
  worktree makes `test_real_repo_payloads_ingest_end_to_end` and
  `test_symbol_derivation_beats_the_stored_column` fail again
  (`assert 'UNKNOWN' == 'MEMECOIN'`), so the new assertions catch the defect.
