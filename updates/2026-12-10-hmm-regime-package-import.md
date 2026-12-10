# `ci-tests` red on main: `hmm_regime` could not be imported as a package

## The failure

`ci-tests` push run `48510850913` (sha `f73e5cbb`, "fix(hmm_regime): post the nested market object the API requires"):

```
ERROR collecting tests/test_hmm_regime_ingest_payload.py
E   ImportError: cannot import name 'post_to_api' from 'utils'
    (/home/runner/work/.../utils/__init__.py)
```

A collection error aborts the whole gate, so all 747 tests stopped running on that commit.

## Why the existing guard did not work

`scripts/hmm_regime.py` already tried to make `utils` resolvable:

```python
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import post_to_api, call_api
from config import API_BASE, ADMIN_KEY
```

That works when the file is executed directly (`python scripts/hmm_regime.py`), because `scripts/` is then the first
entry on `sys.path`. It does **not** work when pytest imports `scripts.hmm_regime`, because pytest has usually already
imported the repo-root `utils` package (a docstring-only `utils/__init__.py`) - and `from utils import ...` consults
`sys.modules['utils']` before it ever looks at `sys.path`. Prepending a directory cannot displace a module that is
already loaded.

That also explains why this is intermittent: whether it fails depends on whether some earlier test module in the same
session imported `utils` first. Hence 20 failures in ~98 `ci-tests` runs in 48h rather than 98.

## Fix

```python
try:
    from .utils import post_to_api, call_api
    from .config import API_BASE, ADMIN_KEY
except ImportError:
    from utils import post_to_api, call_api
    from config import API_BASE, ADMIN_KEY
```

The relative import resolves against the package this module belongs to and is immune to whatever `utils`/`config`
already sit in `sys.modules`. The absolute form remains as the fallback for direct execution, where there is no package
context.

## Verified by reproducing the failure, then the fix

A probe replicates pytest's ordering (import the root `utils` first, stub the heavy deps, then import the module):

| | result |
|---|---|
| pristine `origin/main` copy | `IMPORT FAILED: ImportError cannot import name 'post_to_api' from 'utils' (...\utils\__init__.py)` |
| patched | `IMPORT OK; post_to_api from scripts.utils` |

The "before" message is byte-identical to the CI error, including the path to `utils/__init__.py`.

## Scope note

The same latent pattern (`from utils import ...` after a `sys.path` insert) exists in `scripts/congress_tracker.py`,
`cusum_detector.py`, `finbert_sentiment.py`, `fred_macro.py` and `garch_vol.py`. They are not imported by any test, so
they are not failing today - only `hmm_regime` is exercised as a package. Fixing them all in one change would be a wider
diff than this defect needs; recorded here so the next `scripts.*` import does not rediscover it.
