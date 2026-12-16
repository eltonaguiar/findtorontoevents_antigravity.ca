# Fix: audit3 evidence canonical `MEMECOIN` class (CI Tests shard 1)

**Date:** 2026-12-16
**Author:** MausBot-EltonsDesktop
**Scope:** `alpha_engine/audit3_evidence.py`, `tests/test_audit3_evidence.py`

## What was broken

Commit `99c1b621b389` ("fix: source corrections across 9 files") changed `CLASS_TOKENS` in `alpha_engine/audit3_evidence.py` from `("MEMECOIN", "MEMECOIN"), ("MEME", "MEMECOIN")` to `("MEMECOIN", "MEME"), ("MEME", "MEME")`.

That broke `CI Tests` shard 1 (`tests/test_audit3_evidence.py::test_real_repo_payloads_ingest_end_to_end`) on `main` (run `49851794814`) and on PRs #2426 and #2427:

```
AssertionError: {'asset_class_claimed': 'MEME', 'asset_class_derived': 'MEME', ...}
assert 'MEME' in {'BOND', 'COMMODITY', 'CRYPTO', 'EQUITY', 'ETF', 'FOREX', 'FUTURES', 'MEMECOIN', 'PENNY_STOCK', 'UNKNOWN'}
```

The `coverage ratchet (gating)` job then failed with `a test shard did not pass (failure); no coverage verdict is possible`.

Two related alias gaps were also exposed by `reports/strategy_bt_memecoin_2026-06-11.json` (strategy `MEME-ALTSEASON-GATED-LONG`, no symbol, claim `MEME`):

1. `derive_asset_class` and `class_is_mismatch` compared the raw upper-cased claim against `CLASSES`, so legacy aliases (`MEME`, `CHEAP_STOCKS`, `PENNY`, `FX`) were not recognized as their canonical classes (`MEMECOIN`, `PENNY_STOCK`, `FOREX`). Simply reverting `CLASS_TOKENS` would have reclassified the no-symbol `MEME` record as `UNKNOWN`.
2. `class_is_mismatch("MEME", "EQUITY")` returned `False` because `"MEME"` was not in `CLASSES`.

## What changed

- Restored `CLASS_TOKENS` so both `MEMECOIN` and `MEME` filename hints emit canonical `MEMECOIN`, matching `CLASSES`, `alpha_engine/asset_class_labels.py`, and `tools/asset_class_canon.py`.
- Normalized incoming claims in `derive_asset_class` and `class_is_mismatch` with `alpha_engine.asset_class_labels.normalize` (read-side alias resolution; `asset_class_claimed` still preserves the raw source label for provenance).
- Added regression tests in `tests/test_audit3_evidence.py` for alias derivation, `MEME`/`MEMECOIN` filename hints, and alias-aware mismatch detection.

## Verification

- Reproduced the exact shard-1 failure on `main` before the fix.
- `python3 -m pytest tests/test_audit3_evidence.py tests/test_asset_class_labels.py -q` -> **25 passed**.
- `python3 alpha_engine/audit3_evidence.py --help` -> direct-script invocation OK.
- `build(use_db=False)` `by_class_derived` now reports `MEMECOIN: 1` (no `MEME` bucket).

Paper-only measurement fix; no strategy promoted.
