"""Unit tests for tools/data_integrity/feature_drift.py."""
from __future__ import annotations

import json
import os
import random
import sys

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, REPO_ROOT)

from tools.data_integrity import feature_drift as fd  # noqa: E402


def test_manual_ks_similar_distributions():
    random.seed(0)
    a = [random.gauss(0, 1) for _ in range(200)]
    b = [random.gauss(0, 1) for _ in range(200)]
    p = fd._manual_ks_pvalue(a, b)
    assert p > 0.05  # shouldn't flag


def test_manual_ks_shifted_distributions():
    random.seed(1)
    a = [random.gauss(0, 1) for _ in range(200)]
    b = [random.gauss(3, 1) for _ in range(200)]
    p = fd._manual_ks_pvalue(a, b)
    assert p < 0.001


def test_kl_hist_identical_is_zero():
    a = [1.0, 2.0, 3.0, 4.0, 5.0] * 20
    kl = fd.kl_hist(a, list(a))
    assert abs(kl) < 1e-6


def test_kl_hist_shifted_is_positive():
    a = [1.0, 2.0, 3.0] * 30
    b = [7.0, 8.0, 9.0] * 30
    assert fd.kl_hist(a, b) > 1.0


def test_main_detects_drift(tmp_path):
    rows = []
    # Historical: confidence ~ 0.3
    for i in range(60):
        rows.append({
            "created_at": "2026-02-01 00:00:00",
            "confidence": 0.3 + (i % 5) * 0.01,
            "pnl_pct": 1.0, "risk_reward": 2.0,
        })
    # Recent: confidence ~ 0.8
    for i in range(60):
        rows.append({
            "created_at": "2026-04-10 00:00:00",
            "confidence": 0.8 + (i % 5) * 0.01,
            "pnl_pct": 1.0, "risk_reward": 2.0,
        })
    p = tmp_path / "closed.json"
    p.write_text(json.dumps(rows))
    rc = fd.main([
        "--closed", str(p),
        "--now", "2026-04-12T00:00:00Z",
        "--window-days", "30",
        "--min-n", "20",
        "--alpha", "0.01",
    ])
    assert rc == 2  # drift detected


def test_main_no_drift(tmp_path):
    rows = []
    for i in range(60):
        rows.append({
            "created_at": "2026-02-01 00:00:00",
            "confidence": 0.5, "pnl_pct": 1.0, "risk_reward": 2.0,
        })
    for i in range(60):
        rows.append({
            "created_at": "2026-04-10 00:00:00",
            "confidence": 0.5, "pnl_pct": 1.0, "risk_reward": 2.0,
        })
    p = tmp_path / "closed.json"
    p.write_text(json.dumps(rows))
    rc = fd.main([
        "--closed", str(p),
        "--now", "2026-04-12T00:00:00Z",
        "--window-days", "30",
    ])
    assert rc == 0


def test_manual_ks_identical_samples_is_p_one():
    """Identical distributions are the least surprising input, and the pure-python
    fallback used to answer p = 0.0 for them: the alternating Smirnov series
    cancels to zero at lam = 0, i.e. "certain drift" for no drift at all."""
    a = [0.5, 0.5, 0.5] * 20
    assert fd._manual_ks_pvalue(a, list(a)) == 1.0
    assert fd._manual_ks_pvalue([1.0, 2.0, 3.0, 4.0], [1.0, 2.0, 3.0, 4.0]) == 1.0


def test_manual_ks_pvalue_decreases_as_distributions_separate():
    """Guards the inversion, not just the endpoint: a 1e-4 shift scored p = 0.976
    while a total separation scored p = 0.011."""
    base = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    tiny = fd._manual_ks_pvalue(base, [x + 1e-4 for x in base])
    half = fd._manual_ks_pvalue(base, [x + 3.0 for x in base])
    whole = fd._manual_ks_pvalue(base, [x + 100.0 for x in base])
    assert tiny > 0.99
    assert tiny > half > whole
    assert whole < 0.05


def test_kolmogorov_q_is_continuous_across_the_series_switch():
    """The two series must meet at lam = 1, not step. Q'(1) is about -1.07, so a
    0.02 window may move by ~0.02 - a branch mismatch would move it by far more
    (the pre-fix alternating series reads 0.0 just below the switch)."""
    q = fd._kolmogorov_q
    assert abs(q(1.0) - 0.2700) < 1e-3  # Q(1.0) = 0.2700 for the Kolmogorov law
    assert abs(q(0.99) - q(1.01)) < 0.03
    assert q(0.99) > q(1.0) > q(1.01)  # monotone across the switch
    assert q(0.001) > 0.999999  # theta form keeps its precision near lam = 0
