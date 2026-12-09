"""Regression: _compute_strategy_stats must not compare pnl_pct None with 0.

Main run 48235246880 (DNA Mutation Cycle) died with
TypeError: '>' not supported between instances of 'NoneType' and 'int'
at alpha_engine/dna_mutation_engine.py:106, because a closed pick carried
"pnl_pct": null.  A null PnL is not a win; it must be treated as 0.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
MOD_PATH = REPO_ROOT / "alpha_engine" / "dna_mutation_engine.py"


def _load():
    spec = importlib.util.spec_from_file_location("dna_mutation_engine_under_test", MOD_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    # The module re-wraps sys.stdout/stderr on win32 at import time, which tears
    # down pytest's capture objects; skip that block while loading it.
    with patch.object(sys, "platform", "linux"):
        spec.loader.exec_module(mod)
    return mod


def test_none_pnl_does_not_raise_and_is_not_a_win():
    mod = _load()
    rows = [
        {"strategy": "s1", "status": "OPEN", "pnl_pct": None},
        {"strategy": "s1", "status": "WON", "pnl_pct": 1.5},
        {"strategy": "s1", "status": "LOST", "pnl_pct": -0.8},
        {"strategy": "s1", "status": "OPEN", "pnl_pct": 0.2},
    ]
    stats = mod._compute_strategy_stats(rows)["s1"]
    assert stats["total_trades"] == 4
    assert stats["wins"] == 2  # WON + the positive OPEN row; None and -0.8 are not wins
    assert stats["avg_pnl_pct"] == round((0.0 + 1.5 - 0.8 + 0.2) / 4, 4)
