# `scripts/` was displacing `alpha_engine/config.py` in the test session

## After the first fix, four new collection errors

#1958 fixed `ImportError: cannot import name 'post_to_api' from 'utils'` by importing relatively in
`scripts/hmm_regime.py`. The next run failed with **four different** collection errors:

```
ImportError: cannot import name 'DATA_DIR' from 'config' (.../scripts/config.py)
  tests/test_ml_feature_contract.py
  tests/test_regime_gate.py
ImportError: cannot import name 'FOREX_SYMBOLS' from 'config' (.../scripts/config.py)
  tests/test_pr11_forex_registry.py
ImportError: cannot import name 'BOND_SYMBOLS' from 'config' (.../scripts/config.py)
  tests/test_sl_distance_floor_gate.py
```

## Why

`scripts/utils.py:19` did, unconditionally:

```python
# Ensure config is importable from same directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import API_BASE, ADMIN_KEY
```

Importing `scripts.utils` (which `hmm_regime` does) therefore put `scripts/` at `sys.path[0]` for the rest of the
interpreter. `alpha_engine/*.py` do `from config import DATA_DIR` expecting `alpha_engine/config.py`, but with `scripts/`
first they got `scripts/config.py` - a different module with API keys and no `DATA_DIR`. The path insert is a
process-global side effect triggered by an import.

## Fix

```python
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from config import API_BASE, ADMIN_KEY
else:
    from .config import API_BASE, ADMIN_KEY
```

A directly-run script has `__package__` unset and is the only case the insert is for. `hmm_regime.py` also drops its own
`sys.path.insert` - Python already puts a script's directory on `sys.path`, and the explicit insert was the second
contributor to the same pollution.

## Verified

Probe replicating pytest's ordering - root `utils` imported first, `alpha_engine/` on `sys.path`, heavy deps stubbed:

| state | `sys.path[0]` | `import config` resolves to |
|---|---|---|
| pristine `origin/main` | - | `ImportError: cannot import name 'post_to_api' from 'utils'` |
| after #1958 only | `scripts` | `scripts/config.py` (hence the four new errors) |
| **this change** | `<repo root>` | `alpha_engine/config.py`, `DATA_DIR ok`, `FOREX_SYMBOLS n=21` |

Direct execution preserved: `python scripts/utils.py` exits 0 on the absolute-import branch.
