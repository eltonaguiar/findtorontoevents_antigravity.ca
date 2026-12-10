"""Load scripts/<stem>.py without leaving its `utils`/`config` in sys.modules.

`scripts/hmm_regime.py` does `from utils import post_to_api, call_api`, meaning
scripts/utils.py. The repo ALSO has a top-level `utils/` package that does not export
those names, and a top-level `config.py` that is different from `scripts/config.py`
(the scripts one is missing DATA_DIR / FOREX_SYMBOLS / BOND_SYMBOLS that other test
modules import).

pytest imports EVERY test module during collection, before any fixture teardown runs. So a
helper that merely puts scripts/ on sys.path and imports leaks `sys.modules['config'] =
scripts/config.py` into the collection of later modules, which then fail with
"cannot import name 'DATA_DIR' from 'config'". That is exactly how #1957 kept CI red.

Fix: restore sys.modules and sys.path IMMEDIATELY after the import, inside load_script().
The returned module object keeps its own references, so nothing downstream needs the cache.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
_NAMES = ("utils", "config")


def load_script(stem: str):
    """Import scripts/<stem>.py and return it with sys.modules left as we found it."""
    saved_path = list(sys.path)
    saved = {name: sys.modules.pop(name, None) for name in _NAMES}
    sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        module = importlib.import_module(stem)
    finally:
        sys.path[:] = saved_path
        for name in _NAMES:
            sys.modules.pop(name, None)
            if saved[name] is not None:
                sys.modules[name] = saved[name]
    return module
