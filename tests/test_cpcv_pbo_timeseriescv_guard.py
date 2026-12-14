"""Regression: the cpcv_pbo purged-CV fallback must be loud, not silent.

When ``timeseriescv`` is not installed, ``cpcv_pbo()`` previously fell back to
an UNPURGED equal-block split with no signal to the caller — a number that
under-penalises overfitting was silently presented as a purged-CV PBO. The
fallback now emits a UserWarning so the integrity gap is visible.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import alpha_engine.anti_overfit_validator as aov  # noqa: E402


def test_cpcv_pbo_warns_when_timeseriescv_missing(monkeypatch):
    rng = np.random.default_rng(0)
    M = rng.normal(0.0, 0.01, size=(60, 4))
    monkeypatch.setattr(aov, "_TSCV_AVAILABLE", False)
    with pytest.warns(UserWarning, match="UNPURGED"):
        pbo = aov.cpcv_pbo(M, n_folds=4, n_test_groups=2)
    assert 0.0 <= pbo <= 1.0
