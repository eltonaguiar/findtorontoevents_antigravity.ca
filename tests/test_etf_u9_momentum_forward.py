#!/usr/bin/env python3
"""Tests for tools/etf_u9_momentum_forward.py — the H-324 pre-registration harness.

Pins the frozen decisions:
1. the screen reads no bar after the as-of date (look-ahead barrier);
2. selection is the top 3 by 252-session total return;
3. the 12 bps cost is charged once, on the first forward session;
4. fewer than 63 forward sessions is INSUFFICIENT, never KILL or SURVIVE;
5. cumulative net excess <= 0 is KILL; > 0 is SURVIVE only (no PROMOTE path).

Stdlib only — synthetic price dicts, no network.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools import etf_u9_momentum_forward as m


def _dates(n, start_day=1):
    start = date(2025, 1, start_day)
    return [(start + timedelta(days=i)).isoformat() for i in range(n)]


def _panel(n_dates=300, base=100.0, growth=None):
    """Synthetic 9-symbol panel. ``growth[sym]`` is the daily growth factor."""
    dates = _dates(n_dates)
    growth = growth or {}
    panel = {}
    for sym in m.UNIVERSE:
        g = growth.get(sym, 1.0)
        panel[sym] = {d: base * (g ** i) for i, d in enumerate(dates)}
    return panel, dates


def _entries(picks=("QQQ", "SPY", "IWM"), decision_date=None):
    return {
        "hypothesis_id": "H-324",
        "decision_date": decision_date,
        "picks": list(picks),
        "hold_sessions": m.HOLD_SESSIONS,
        "cost_rt_bp": m.COST_RT_BP,
    }


def test_screen_picks_top3_by_252_session_return():
    growth = {s: 1.0 for s in m.UNIVERSE}
    growth["GLD"] = 1.004
    growth["QQQ"] = 1.003
    growth["SPY"] = 1.002
    growth["TLT"] = 0.999
    panel, dates = _panel(growth=growth)
    out = m.momentum(panel, as_of=dates[-1])
    assert out["picks"] == ["GLD", "QQQ", "SPY"]
    assert out["decision_date"] == dates[-1]


def test_screen_ignores_bars_after_as_of():
    growth = {s: 1.0 for s in m.UNIVERSE}
    growth["QQQ"] = 1.002
    growth["SPY"] = 1.001
    growth["IWM"] = 1.0005
    panel, dates = _panel(growth=growth)
    as_of = dates[280]
    before = m.momentum(panel, as_of=as_of)
    # A future crash must not change the screen at as_of.
    for d in dates[281:]:
        panel["QQQ"][d] = panel["QQQ"][d] * 0.5
    after = m.momentum(panel, as_of=as_of)
    assert before["picks"] == after["picks"]
    assert before["decision_date"] == as_of == after["decision_date"]


def test_evaluate_insufficient_before_63_sessions():
    panel, dates = _panel(n_dates=300)
    entries = _entries(decision_date=dates[280])  # only 19 forward sessions
    out = m.evaluate(entries, panel)
    assert out["n_sessions"] == 19
    assert out["status"] == "INSUFFICIENT"


def test_evaluate_charges_cost_once_on_first_session():
    panel, dates = _panel(n_dates=400)
    entries = _entries(decision_date=dates[300])
    # Flat prices everywhere: strategy and benchmark both return 0 on every day.
    # The only difference must be the 12 bps initial switch cost.
    out = m.evaluate(entries, panel)
    assert out["n_sessions"] == m.HOLD_SESSIONS
    assert out["cumulative_strategy_pct"] == pytest.approx(-0.12, abs=1e-6)
    assert out["cumulative_benchmark_pct"] == pytest.approx(0.0, abs=1e-9)
    assert out["cumulative_excess_pct"] == pytest.approx(-0.12, abs=1e-6)


def test_evaluate_kill_when_excess_not_positive():
    panel, dates = _panel(n_dates=400)
    entries = _entries(decision_date=dates[300])
    out = m.evaluate(entries, panel)
    assert out["status"] == "KILL"
    assert out["gate"]["promotable"] is False


def test_evaluate_survive_when_excess_positive_but_never_promotes():
    # QQQ grows faster than the rest; top-3 includes QQQ, SPY, IWM.
    growth = {s: 1.0 for s in m.UNIVERSE}
    growth["QQQ"] = 1.002
    panel, dates = _panel(n_dates=400, growth=growth)
    entries = _entries(decision_date=dates[300])
    out = m.evaluate(entries, panel)
    assert out["status"] == "SURVIVE"
    assert out["gate"]["promotable"] is False


def test_evaluate_stops_at_63_sessions():
    panel, dates = _panel(n_dates=400)
    entries = _entries(decision_date=dates[300])
    out = m.evaluate(entries, panel)
    assert out["n_sessions"] == m.HOLD_SESSIONS
    assert out["last_session"] == dates[300 + m.HOLD_SESSIONS]
