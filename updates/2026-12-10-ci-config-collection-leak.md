# #1957 fixed the `utils` collision but leaked `config` into collection

**Date:** 2026-12-10

## What broke after #1957

CI Tests stayed red (09:14Z, both 3.11 and 3.12):

```
ERROR collecting tests/test_ml_feature_contract.py
E   ImportError: cannot import name 'DATA_DIR' from 'config' (.../scripts/config.py)
ERROR collecting tests/test_pr11_forex_registry.py
E   ImportError: cannot import name 'FOREX_SYMBOLS' from 'config' (.../scripts/config.py)
ERROR collecting tests/test_regime_gate.py, tests/test_sl_distance_floor_gate.py  (same)
```

## Why

`load_script()` correctly swapped in `scripts/utils.py`, but it restored the previous modules from a
**module-scoped fixture teardown** - i.e. after the tests ran. pytest imports **every** test module
during collection, before any teardown. So during collection my helper left
`sys.modules['config'] = scripts/config.py`, and every later module that does
`from config import DATA_DIR` got the scripts copy, which does not define it.

Restoring "eventually" is not restoring.

## Fix

`load_script()` now restores `sys.modules` and `sys.path` **inside the function**, in a `finally`, right
after the import returns. The returned module object keeps its own references, so nothing downstream
needs the cache. The teardown fixtures are gone.

## Verification - the collision reproduced

Ran the two new test files together with the exact modules that failed, in one session:

```
tests/test_hmm_regime_ingest_payload.py
tests/test_position_sizing_payload.py
tests/test_regime_gate.py
tests/test_sl_distance_floor_gate.py
37 passed in 5.54s
```

Before the fix this combination fails at collection with `cannot import name 'DATA_DIR' from 'config'`.
`py_compile` clean on all three files.

## Lesson

Two consecutive CI regressions from the same change, both invisible locally: first a cached package that
shadowed `scripts/utils`, then a leaked `config` during collection. The general rule - **a test helper
must leave `sys.modules` exactly as it found it, immediately** - is now written at the top of the helper.
