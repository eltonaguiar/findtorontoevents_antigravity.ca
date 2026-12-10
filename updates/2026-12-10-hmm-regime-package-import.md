# `ci-tests` red on main: two `sys.path` assumptions behind one collection error

## The visible failure

`ci-tests` push run `48510850913` (sha `f73e5cbb`):

```
ERROR collecting tests/test_hmm_regime_ingest_payload.py
E   ImportError: cannot import name 'post_to_api' from 'utils' (.../utils/__init__.py)
```

A collection error aborts the gate, so all 747 tests stopped running.

## Cause 1 — `from utils import` beats `sys.path`

`scripts/hmm_regime.py` prepended its own directory before importing:

```python
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import post_to_api, call_api
```

That works for `python scripts/hmm_regime.py`. It does **not** work when pytest imports `scripts.hmm_regime`, because
`from utils import ...` consults `sys.modules['utils']` **before** `sys.path`, and pytest has usually already imported the
repo-root `utils` package (docstring-only `__init__.py`). Prepending a directory cannot displace a loaded module. That is
also why it was intermittent - 20 failures in ~98 runs over 48h - it depended on collection order.

## Cause 2 — the same insert polluted the whole session

Switching to relative imports fixed cause 1 and the run went from one collection error to **four**:

```
ImportError: cannot import name 'DATA_DIR' from 'config' (.../scripts/config.py)
  test_ml_feature_contract.py, test_pr11_forex_registry.py, test_regime_gate.py,
  test_sl_distance_floor_gate.py   (FOREX_SYMBOLS, BOND_SYMBOLS respectively)
```

`scripts/config.py` (API keys) had displaced `alpha_engine/config.py` (`DATA_DIR`, `FOREX_SYMBOLS`, `BOND_SYMBOLS`) for
every later importer, because `scripts/utils.py:19` did `sys.path.insert(0, <scripts dir>)` unconditionally - and
`hmm_regime` imports it.

## Fix

`scripts/hmm_regime.py` - relative first, absolute fallback, and the redundant insert removed:

```python
try:
    from .utils import post_to_api, call_api
    from .config import API_BASE, ADMIN_KEY
except ImportError:
    from utils import post_to_api, call_api
    from config import API_BASE, ADMIN_KEY
```

`scripts/utils.py` - insert only when running as a script, which is the only case it is needed for:

```python
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from config import API_BASE, ADMIN_KEY
else:
    from .config import API_BASE, ADMIN_KEY
```

## Verified

Probe replicating pytest's ordering (root `utils` imported first, `alpha_engine/` on the path, heavy deps stubbed):

| | result |
|---|---|
| pristine `origin/main` | `IMPORT FAILED: ImportError cannot import name 'post_to_api' from 'utils' (...\utils\__init__.py)` |
| after cause-1 fix only | imports, but `sys.path[0] = scripts` and `config -> scripts/config.py` |
| final | `sys.path[0] = <repo root>`, `config -> alpha_engine/config.py`, `DATA_DIR ok`, `FOREX_SYMBOLS n=21` |

Direct execution still works: `python scripts/utils.py` exits 0 with `__package__` unset, taking the absolute-import
branch.
