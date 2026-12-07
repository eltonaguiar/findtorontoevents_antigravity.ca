"""Tests for tools/audit_survivor_overlap.py.

The tool's only job is to re-score survivor lists by entry month, so the tests
pin the two things that can silently break it: the clustered t itself, and the
verdict that decides a list "dies on clustering".
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.audit_survivor_overlap import (  # noqa: E402
    _clustered_t, _design_effect, _raw_t, _trade_summary, _verdict,
)


def _trades(month_means, per_month=3):
    """Build trades whose entry months have the given mean net_pct."""
    out = []
    for i, m in enumerate(month_means):
        month = "2019-%02d" % (i % 12 + 1)
        for j in range(per_month):
            out.append({"entry_ts": month + "-%02d" % (j + 1), "net_pct": m})
    return out


def test_clustered_t_ignores_within_month_replication():
    """Replicating the same month N times must not change the clustered t."""
    base = [0.5, -0.2, 0.9, 0.1, 0.4, -0.1, 0.7, 0.2]
    one = _clustered_t(_trades(base, per_month=1))[0]
    many = _clustered_t(_trades(base, per_month=5))[0]
    assert one is not None
    assert math.isclose(one, many, rel_tol=1e-9)


def test_clustered_t_is_lower_than_raw_when_within_month_values_agree():
    """Overlap with identical same-month trades inflates the raw t."""
    trades = _trades([1.0, 0.8, 1.2, 0.9, 1.1, 1.0], per_month=4)
    raw = _raw_t([t["net_pct"] for t in trades])
    clustered, k = _clustered_t(trades)
    assert k == 6
    assert clustered is not None and raw is not None
    assert clustered < raw


def test_clustered_t_requires_six_clusters():
    trades = _trades([1.0, 1.0, 1.0, 1.0, 1.0], per_month=4)
    assert _clustered_t(trades) == (None, 5)


def test_design_effect_is_squared_t_ratio():
    assert _design_effect(4.0, 2.0) == 4.0
    assert _design_effect(None, 2.0) is None


def test_verdict_names_the_failure():
    dies = {"t_raw": 3.0, "t_clustered": 1.2}
    holds = {"t_raw": 3.0, "t_clustered": 2.6}
    small = {"t_raw": 1.1, "t_clustered": 0.9}
    assert _verdict(dies) == "DIES_ON_CLUSTERING"
    assert _verdict(holds) == "SURVIVES_BOTH"
    assert _verdict(small) == "BELOW_BAR_BOTH"
    assert "UNVERIFIABLE" in _verdict({"t_raw": 3.0, "t_clustered": None})


def test_trade_summary_pools_oos_and_is():
    trades = _trades([0.4, 0.6, 0.2, 0.5, 0.3, 0.7], per_month=2)
    rec = _trade_summary(trades)
    assert rec["n"] == 12
    assert rec["clusters"] == 6
    assert rec["t_raw"] is not None and rec["t_clustered"] is not None
