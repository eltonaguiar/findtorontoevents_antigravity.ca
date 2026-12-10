"""Load scripts/<stem>.py without colliding with the repo-root `utils` package.

`scripts/hmm_regime.py` does `from utils import post_to_api, call_api`, meaning
scripts/utils.py. In this repo there is ALSO a top-level `utils/` package that does not
export those names. Locally the scripts-dir sys.path entry wins, but on CI another test
has usually imported the root package first, so `utils` is already cached in sys.modules
and the import fails with "cannot import name 'post_to_api' from 'utils'" - which broke
CI Tests on 2026-12-10.

Fix: drop any cached `utils`/`config`, put scripts/ first on sys.path, import, then restore
the previous module objects so other tests see the world they expect.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"


def load_script(stem: str):
    saved_path = list(sys.path)
    saved = {name: sys.modules.pop(name, None) for name in ("utils", "config")}
    sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        module = importlib.import_module(stem)
        utils = importlib.import_module("utils")
    finally:
        sys.path[:] = saved_path
    return module, utils, saved


def restore(saved):
    for name in ("utils", "config"):
        sys.modules.pop(name, None)
        if saved.get(name) is not None:
            sys.modules[name] = saved[name]
