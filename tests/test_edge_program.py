"""Deterministic tests for tools/edge_program.py (no network, no real data)."""
import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import edge_program as ep  # noqa: E402


def mk_trades(n, excess=0.01, symbols=("A", "B", "C", "D")):
    return [{"symbol": symbols[i % len(symbols)], "entry_date": "2024-%02d-01" % (i % 12 + 1),
             "exit_date": "2024-%02d-15" % (i % 12 + 1), "dir": 1, "gross": excess,
             "ret": excess, "excess": excess} for i in range(n)]


def mk_spec(**params):
    return {"id": "T-1", "hypothesis": "h", "payer": "p", "cost_bps_rt": 10,
            "benchmark": "cash", "params": params}


# ------------------------------------------------------------------ DSR
def test_dsr_punishes_multiple_trials():
    ex = [-0.006, 0.014] * 50   # SR ~= 0.4 per trade, n = 100
    d2 = ep.dsr(ex, 2)
    d218 = ep.dsr(ex, 218)
    assert d2 is not None and d218 is not None
    assert 0 < d218 < d2 < 1.0     # more trials -> lower deflated probability


def test_dsr_needs_a_sample():
    assert ep.dsr([0.01] * 5, 218) is None


# ------------------------------------------------------------------ bootstrap
def test_bootstrap_positive_sample_has_positive_lower_bound():
    ex = [0.01, 0.02, 0.03, 0.015, 0.025] * 10
    clusters = {"d%02d" % (i % 10): [x] for i, x in enumerate(ex)}
    lb, ub = ep.cluster_bootstrap(ex, clusters, B=2000)
    assert lb is not None and 0 < lb < ub


def test_bootstrap_is_seeded():
    ex = [0.01, -0.01, 0.02, 0.0, 0.01] * 10
    clusters = {"d%02d" % (i % 10): [x] for i, x in enumerate(ex)}
    assert ep.cluster_bootstrap(ex, clusters, B=500) == ep.cluster_bootstrap(ex, clusters, B=500)


# ------------------------------------------------------------------ equity units
def test_monthly_excess_is_minus_cost_when_strategy_equals_benchmark():
    """Holding exactly what the benchmark holds must show excess == -cost, not +skill."""
    dates = ["2024-01-%02d" % d for d in range(1, 29)]
    px = [100 + i for i in range(len(dates))]
    series = {"A": {d: (p, p) for d, p in zip(dates, px)}}
    trades = [{"symbol": "A", "entry_date": dates[0], "exit_date": dates[-1], "dir": 1,
               "gross": 0.0, "ret": 0.0, "excess": 0.0}]
    ex, months, sm, bm = ep.monthly_excess(dates, series, trades, "same_symbol", ".", 0.0)
    assert len(ex) == 1
    assert ex[0] == pytest.approx(0.0, abs=1e-12)      # identical exposure -> no excess
    ex, months, sm, bm = ep.monthly_excess(dates, series, trades, "same_symbol", ".", 0.0010)
    assert -0.002 < ex[0] < -0.0005                     # only the cost remains
    assert sm[0] < bm[0]


def test_no_lookahead_on_entry_day():
    """A trade entering on day t must not earn day t's jump."""
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    series = {"A": {dates[0]: (100, 100), dates[1]: (100, 110),   # +10% jump on entry day
                    dates[2]: (110, 110), dates[3]: (110, 110)}}
    trades = [{"symbol": "A", "entry_date": dates[1], "exit_date": dates[3], "dir": 1,
               "gross": 0.0, "ret": 0.0, "excess": 0.0}]
    ex, months, sm, bm = ep.monthly_excess(dates, series, trades, "cash", ".", 0.0)
    assert sm[0] == pytest.approx(0.0)   # jump happened before entry


# ------------------------------------------------------------------ verdicts
def test_verdict_insufficient_below_g1():
    s = ep.summarise(mk_trades(10), mk_spec(), 218, 200)
    assert s["verdict"] == "INSUFFICIENT_DATA"


def test_verdict_proven_requires_every_gate():
    ex = [0.04, 0.06] * 50
    months = ["%04d-%02d" % (2016 + i // 12, i % 12 + 1) for i in range(100)]
    trades = mk_trades(100, excess=0.05)
    s = ep.summarise(trades, mk_spec(), 218, 500, monthly=ex, monthly_dates=months,
                     strat_m=[0.05] * 100, bench_m=[0.0] * 100)
    assert all(s["gates"].values()), s["gates"]
    assert s["verdict"] == "PROVEN"


def test_verdict_concentration_blocks_proof():
    ex = [0.04, 0.06] * 50
    months = ["%04d-%02d" % (2016 + i // 12, i % 12 + 1) for i in range(100)]
    trades = [{"symbol": "NVDA", "entry_date": "2024-01-01", "exit_date": "2024-01-31",
               "dir": 1, "gross": 0.05, "ret": 0.05, "excess": 0.05}] * 90 + \
              [{"symbol": "AMD", "entry_date": "2024-01-01", "exit_date": "2024-01-31",
                "dir": 1, "gross": 0.05, "ret": 0.05, "excess": 0.05}] * 10
    s = ep.summarise(trades, mk_spec(), 218, 500, monthly=ex, monthly_dates=months,
                     strat_m=[0.05] * 100, bench_m=[0.0] * 100)
    assert s["gates"]["G4_symbol_share_le_35pct"] is False
    assert s["verdict"] == "NOT_PROVEN"


def test_verdict_killed_when_interval_entirely_negative():
    ex = [-0.02, -0.03, -0.01, -0.025] * 25
    months = ["%04d-%02d" % (2016 + i // 12, i % 12 + 1) for i in range(100)]
    s = ep.summarise(mk_trades(100, excess=-0.02), mk_spec(), 218, 500, monthly=ex,
                     monthly_dates=months, strat_m=[-0.02] * 100, bench_m=[0.0] * 100)
    assert s["verdict"] == "KILLED"
