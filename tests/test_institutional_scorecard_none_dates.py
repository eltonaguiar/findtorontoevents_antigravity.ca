"""Regression: explicit None in a pick field must not break institutional scoring.

The module used `p.get("exit_date", "")` style defaults. A default only covers a
MISSING key: when the key exists with value None, sorting compares None against str
and raises TypeError ("'<' not supported between instances of 'NoneType' and 'str'"),
and `.get("regime_at_entry", "").lower()` raises AttributeError on None.

cycle_metrics_runner catches failures per module and still exits 0, so the scorecard
silently lost its risk-management and validation components on every live run.
"""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine.institutional_scorecard import (  # noqa: E402
    score_market_resilience,
    score_risk_management,
    score_validation,
)


def _pick(**kw):
    base = {
        "id": "p1",
        "status": "WON",
        "exit_date": "2026-12-01",
        "entry_date": "2026-11-01",
        "entry_price": 100.0,
        "take_profit": 110.0,
        "stop_loss": 95.0,
        "pnl_pct": 5.0,
        "regime_at_entry": "bull",
    }
    base.update(kw)
    return base


@pytest.mark.parametrize("bad", [None, ""])
def test_risk_management_survives_none_exit_date(bad):
    picks = [_pick(id="a"), _pick(id="b", exit_date=bad), _pick(id="c", exit_date="2026-12-03")]
    out = score_risk_management(picks, {})
    assert out["max"] == 45
    assert out["details"]["recovery_pts"] in (0, 5, 10)


@pytest.mark.parametrize("bad", [None, ""])
def test_risk_management_survives_none_regime(bad):
    # >=5 high-vol picks is the branch that calls .lower() on the field
    picks = [_pick(id=str(i), regime_at_entry=(None if i < 6 and bad is None else bad or "bull"))
             for i in range(8)]
    out = score_risk_management(picks, {})
    assert out["details"]["stress_pts"] in (0, 5, 10)


@pytest.mark.parametrize("bad", [None, ""])
def test_validation_survives_none_entry_date(bad):
    picks = [_pick(id=str(i), entry_date=("2026-11-%02d" % (i + 1))) for i in range(24)]
    picks[3]["entry_date"] = bad
    out = score_validation(picks)
    assert out["max"] == 45


def test_none_dates_sort_first_without_raising():
    picks = [
        _pick(id="late", exit_date="2026-12-31"),
        _pick(id="none", exit_date=None),
        _pick(id="early", exit_date="2026-01-01"),
    ]
    order = [p["id"] for p in sorted(picks, key=lambda p: str(p.get("exit_date") or ""))]
    assert order == ["none", "early", "late"]
    assert score_risk_management(picks, {})["details"]["recovery_pts"] in (0, 5, 10)


@pytest.mark.parametrize("bad", [None, ""])
def test_market_resilience_survives_none_exit_date(bad):
    """score_market_resilience sliced p.get("exit_date")[:10] - None is not subscriptable."""
    picks = [_pick(id="w", status="WON"), _pick(id="l1", status="LOST", exit_date=bad),
             _pick(id="l2", status="LOST", exit_date="2026-12-03")]
    out = score_market_resilience(picks, {})
    assert out["max"] == 30
    assert out["details"]["crash_pts"] in (0, 5, 10)
