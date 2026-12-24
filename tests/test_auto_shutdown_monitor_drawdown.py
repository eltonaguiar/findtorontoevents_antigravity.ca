"""Regression tests for the auto-shutdown monitor gate (2026-12-24).

Two defects are pinned here.

1. The gate measured peak-to-trough drawdown of a *100%-allocation* compounded
   equity curve. In run 51568755494 that flagged 27 of 47 sources, including
   mega_mutation (n=100, WR 81%, rolling Sharpe 12.06, dd=25%) and
   genome_mutations (n=51, Sharpe 9.93) alongside the truly dead bond_scanner
   (WR 9%, Sharpe -13.55) and kimi_riseoftheclaw_equity_breakout (WR 9%, Sharpe
   -26.99). A wide-dispersion high-Sharpe source must survive; a bleed must not.

2. The gate never asked whether a source was still emitting picks, so a shut-down
   source kept failing CI forever. Dead sources now get RETIRED and must never
   reach HARD_STOP, because the workflow fails the build on `grep HARD_STOP`.
"""
from __future__ import annotations

import math
import random
import statistics
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools import auto_shutdown_monitor as mon  # noqa: E402
from tools.auto_shutdown_monitor import (  # noqa: E402
    HARD_STOP_DRAWDOWN_SIGMA,
    HARD_STOP_SINGLE_TRADE_LOSS,
    MIN_TRADES_FOR_HARD_STOP,
    RETIRE_AFTER_DAYS,
    check_source,
    drawdown_path_sigma,
    drawdown_sd_units,
    load_source_liveness,
    max_drawdown_pct_of_equity,
    max_drawdown_pct_of_profits,
)


def _pct(returns):
    """Wrap return fractions the way trading_picks stores them (11.13 = 11.13%)."""
    return [{"pnl_pct": r * 100.0} for r in reversed(returns)]


def _clustered(wr, win, loss, n, cluster):
    """WR of `win` closes in runs of `cluster`, one `loss` close between runs."""
    n_win = int(round(wr * n))
    n_loss = n - n_win
    out = []
    placed_w = placed_l = 0
    while placed_w < n_win:
        take = min(cluster, n_win - placed_w)
        out.extend([win] * take)
        placed_w += take
        if placed_l < n_loss:
            out.append(loss)
            placed_l += 1
    return out


def _old_compounded_mdd(returns):
    """The pre-2026-12-24 metric, kept to show what the gate used to say."""
    equity = peak = 1.0
    worst = 0.0
    for r in returns:
        equity *= (1.0 + r)
        if equity <= 0:
            return 1.0
        peak = max(peak, equity)
        worst = max(worst, (peak - equity) / peak)
    return worst


class FakeCursor:
    """Serves per-source closed picks; every other query is a no-op."""

    def __init__(self, returns):
        self.rows = _pct(returns)

    def execute(self, *a, **k):
        return None

    def fetchall(self):
        return self.rows


# A source with 81% winners, +2% each, taking -8% in runs of 3 losses between
# 3-win runs: rolling Sharpe 8.3, net +0.10%/trade, but the 100%-allocation
# curve falls 40% from peak - the old gate called this a shutdown.
HIGH_SHARPE = _clustered(0.81, 0.02, -0.08, 100, 3)

# bond_scanner, reconstructed: 81 closes, 9% WR, Sharpe -13.55.
DEAD_SOURCE = [0.004] * 7 + [-0.015] * 74


def test_high_sharpe_wide_dispersion_source_is_not_hard_stop():
    assert _old_compounded_mdd(HIGH_SHARPE) > 0.20  # the old gate fired here
    res = check_source(FakeCursor(HIGH_SHARPE), "high_sharpe")
    assert res["n"] == 100
    assert res["rolling_sharpe"] > 5.0
    assert res["drawdown_path_sigma"] < HARD_STOP_DRAWDOWN_SIGMA
    assert res["status"] == "OK"


def test_dead_live_source_still_hard_stops():
    res = check_source(FakeCursor(DEAD_SOURCE), "bond_scanner")
    assert res["n"] == 81
    assert res["wr"] < 0.10
    assert res["rolling_sharpe"] < 0
    assert res["drawdown_path_sigma"] > HARD_STOP_DRAWDOWN_SIGMA
    assert res["status"] == "HARD_STOP"
    assert "path-sigma" in res["reasons"][0]


def test_retired_source_is_never_hard_stop():
    """A shut-down source must not fail the workflow's `grep HARD_STOP` gate."""
    res = check_source(FakeCursor(DEAD_SOURCE), "bond_scanner",
                       days_since_pick=RETIRE_AFTER_DAYS)
    assert res["status"] == "RETIRED"
    assert res["days_since_pick"] == RETIRE_AFTER_DAYS
    # The evidence is still reported, only the verdict changes.
    assert res["drawdown_path_sigma"] > HARD_STOP_DRAWDOWN_SIGMA
    assert "HARD_STOP" not in res["status"]

    # One day short of the window it is still a live source and still stopped.
    assert check_source(FakeCursor(DEAD_SOURCE), "bond_scanner",
                        days_since_pick=RETIRE_AFTER_DAYS - 1)["status"] == "HARD_STOP"


def test_retired_at_custom_window():
    res = check_source(FakeCursor(DEAD_SOURCE), "bond_scanner",
                       days_since_pick=8, retire_after_days=7)
    assert res["status"] == "RETIRED"


def test_retirement_does_not_mask_an_unknown_age():
    """days_since_pick=None means liveness is unknown, so the source is live."""
    assert check_source(FakeCursor(DEAD_SOURCE), "x",
                        days_since_pick=None)["status"] == "HARD_STOP"


def test_hard_stop_requires_net_negative_sample():
    """Giving back 4+ sigma while still profitable is a sizing problem."""
    profitable_churn = [-0.05] * 40 + [0.04] * 60
    res = check_source(FakeCursor(profitable_churn), "churn")
    assert res["drawdown_path_sigma"] > HARD_STOP_DRAWDOWN_SIGMA
    assert res["status"] != "HARD_STOP"


def test_single_notional_catastrophe_hard_stops():
    """One -55% close cannot hide behind the sd it inflates."""
    returns = [-0.55] + [0.005] * 59
    assert drawdown_path_sigma(returns) < HARD_STOP_DRAWDOWN_SIGMA  # self-cancels
    res = check_source(FakeCursor(returns), "catastrophe")
    assert res["status"] == "HARD_STOP"
    assert "-55%" in res["reasons"][0]

    # A loss inside the clause is not enough on its own.
    mild = [-0.40] + [0.005] * 59
    assert check_source(FakeCursor(mild), "mild")["status"] != "HARD_STOP"
    assert -0.40 > -HARD_STOP_SINGLE_TRADE_LOSS


def test_path_sigma_is_sample_size_neutral_but_sd_units_is_not():
    """The gate must compare n=20 and n=100 sources on the same scale."""
    rng = random.Random(20261224)
    medians = {}
    for n in (20, 100):
        sigmas, units = [], []
        for _ in range(1500):
            returns = [rng.gauss(0.0, 1.0) for _ in range(n)]
            sigmas.append(drawdown_path_sigma(returns))
            units.append(drawdown_sd_units(returns))
        medians[n] = (statistics.median(sigmas), statistics.median(units),
                      sum(1 for s in sigmas if s > HARD_STOP_DRAWDOWN_SIGMA) / len(sigmas))

    assert medians[20][0] == pytest.approx(medians[100][0], rel=0.25)  # flat in n
    assert medians[100][1] > 2.0 * medians[20][1]  # grows like sqrt(n)
    # Driftless null: the gate fires on under 2% of pure-noise samples.
    assert medians[20][2] < 0.02
    assert medians[100][2] < 0.02


def test_drawdown_path_is_direction_and_order_aware():
    assert drawdown_path_sigma([0.01] * 50) == 0.0
    assert drawdown_path_sigma([-0.01] * 50) == float("inf")
    # Same 20 closes, different order. The five -5% closes clustered together
    # give back 0.25 of notional; spread out they give back 0.05.
    clustered = [-0.05] * 5 + [0.02] * 15
    spread = []
    wins = [0.02] * 15
    for i in range(15):
        spread.append(wins[i])
        if i in (2, 5, 8, 11, 14):
            spread.append(-0.05)
    assert sorted(clustered) == sorted(spread)
    assert drawdown_path_sigma(clustered) == pytest.approx(1.798, abs=1e-3)
    assert drawdown_path_sigma(spread) == pytest.approx(0.360, abs=1e-3)


def test_hard_stop_min_sample_guard_is_documented_value():
    assert MIN_TRADES_FOR_HARD_STOP >= 10
    assert HARD_STOP_DRAWDOWN_SIGMA > 2.5  # above the simulated null p99
    assert 0.0 < HARD_STOP_SINGLE_TRADE_LOSS < 1.0


def test_check_source_does_not_hard_stop_on_tiny_sample():
    """A 3-trade sample that dips 23% from peak must not fail CI."""
    res = check_source(FakeCursor([0.10, -0.20, -0.13]), "tiny_source")
    assert res["n"] == 3
    assert res["status"] != "HARD_STOP"


def test_fixed_fractional_drawdown_stays_bounded_and_matches_alias():
    for returns in (HIGH_SHARPE, DEAD_SOURCE, [0.0007] + [-0.009] * 100,
                    [-0.05] * 40 + [0.04] * 60, []):
        mdd = max_drawdown_pct_of_equity(returns)
        assert 0.0 <= mdd <= 1.0
        assert mdd == max_drawdown_pct_of_profits(returns)
    assert max_drawdown_pct_of_equity([0.01] * 50) == 0.0
    # A monotone bleed saturates; it cannot exceed the bound.
    assert max_drawdown_pct_of_equity(DEAD_SOURCE) == pytest.approx(1.0, abs=0.2)


def test_json_keys_are_present_in_both_branches():
    empty = check_source(FakeCursor([]), "no_data")
    assert empty["status"] == "NO_DATA"
    full = check_source(FakeCursor(DEAD_SOURCE), "full")
    for key in ("source", "status", "n", "wr", "last10_wr", "rolling_sharpe",
                "max_drawdown_pct", "mdd_pct_of_profits",
                "drawdown_sd_units", "drawdown_path_sigma", "days_since_pick", "reasons"):
        assert key in empty
        assert key in full
    assert full["max_drawdown_pct"] == full["mdd_pct_of_profits"]


def _naive_sum(values):
    """Pre-3.12 builtin sum: plain left-to-right accumulation.

    CPython 3.12 changed sum() to Neumaier compensated summation, which rounds
    an identical-close sample to an exact mean and an exact 0.0 sd. 3.11 leaves
    a ~5e-18 residual instead. Pinning the sd-zero contract against *this*
    kernel keeps the assertion honest on every interpreter - a green run on
    3.12 is what let `sd <= 0.0` ship to a 3.11 shard on 2026-12-24.
    """
    total = 0.0
    for v in values:
        total += v
    return total


@pytest.mark.parametrize("n", [20, 40, 50, 100])
def test_sd_zero_holds_under_uncompensated_summation(monkeypatch, n):
    """The identical-close contract must not depend on how sum() rounds.

    Run 51588055988 (3.11 shard 1/3) failed here: the bleed scored
    2.0e16 sigma units rather than inf, because the residual sd was ~5e-18
    instead of 0.0 and `sd <= 0.0` never fired.
    """
    monkeypatch.setattr(mon, "sum", _naive_sum, raising=False)
    # The kernel really does leave a residual for identical closes: this is the
    # condition the tolerance exists for, not a hypothetical.
    raw_sd = math.sqrt(_naive_sum([(x - _naive_sum([-0.01] * n) / n) ** 2
                                   for x in [-0.01] * n]) / (n - 1))
    assert 0.0 < raw_sd < mon.SD_ZERO_TOL

    assert mon._stdev([-0.01] * n) == 0.0
    assert mon.drawdown_path_sigma([-0.01] * n) == float("inf")
    assert mon.drawdown_sd_units([-0.01] * n) == float("inf")
    assert mon.max_drawdown_pct_of_equity([-0.01] * n) == 1.0
    # A flat rise is still 0.0, not inf - direction still matters.
    assert mon.drawdown_path_sigma([0.01] * n) == 0.0


@pytest.mark.parametrize("n", [40, 50])
def test_sd_zero_tolerance_does_not_swallow_real_dispersion(monkeypatch, n):
    """Real picks are percent-scale; a 1e-12 tolerance must not eat them."""
    monkeypatch.setattr(mon, "sum", _naive_sum, raising=False)
    # One 1bp close in an otherwise flat sample is the smallest realistic
    # dispersion and must survive the tolerance.
    thin = [-0.01] * (n - 1) + [-0.0099]
    assert mon._stdev(thin) > mon.SD_ZERO_TOL
    assert mon.drawdown_path_sigma(thin) < float("inf")


def test_sd_zero_handling():
    """Identical closes: no dispersion to normalise against."""
    bleed = [-0.01] * 40
    assert drawdown_path_sigma(bleed) == float("inf")
    assert max_drawdown_pct_of_equity(bleed) == 1.0
    rise = [0.01] * 40
    assert drawdown_path_sigma(rise) == 0.0
    assert max_drawdown_pct_of_equity(rise) == 0.0


def test_liveness_degrades_to_all_live():
    class Broken:
        def execute(self, *a, **k):
            raise RuntimeError("access denied")

        def fetchall(self):
            return []

    class Empty:
        def execute(self, *a, **k):
            return None

        def fetchall(self):
            return []

    for cursor in (Broken(), Empty()):
        days, warning = load_source_liveness(cursor)
        assert days == {}
        assert warning is not None
        # The warning lands in the workflow's tee'd report; it must not trip
        # the HARD_STOP grep gate on its own.
        assert "HARD_STOP" not in warning


def test_liveness_maps_sources_and_skips_unknown_ages():
    class Rows:
        def execute(self, *a, **k):
            return None

        def fetchall(self):
            return [{"source_system": "a", "days_since_pick": 3},
                    {"source_system": "b", "days_since_pick": None},
                    {"source_system": "c", "days_since_pick": 41}]

    days, warning = load_source_liveness(Rows())
    assert warning is None
    assert days == {"a": 3, "c": 41}


class FakeDB:
    """Routes the monitor's three queries by SQL shape."""

    def __init__(self, picks, liveness_rows=None, liveness_error=None):
        self.picks = picks
        self.liveness_rows = liveness_rows
        self.liveness_error = liveness_error
        self.closed = False

    def cursor(self):
        return FakeDBCursor(self)

    def close(self):
        self.closed = True


class FakeDBCursor:
    def __init__(self, db):
        self.db = db
        self.rows = []

    def execute(self, sql, params=None):
        if "DATEDIFF" in sql:
            if self.db.liveness_error:
                raise self.db.liveness_error
            self.rows = self.db.liveness_rows or []
        elif "DISTINCT source_system" in sql:
            self.rows = [{"source_system": s} for s in self.db.picks]
        else:
            self.rows = _pct(self.db.picks[params[0]])

    def fetchall(self):
        return self.rows


def _run_main(monkeypatch, db, capsys, argv=None):
    monkeypatch.setattr(mon, "connect", lambda: db)
    monkeypatch.setattr(sys, "argv",
                        ["auto_shutdown_monitor.py"] + (argv or []))
    results = mon.main()
    out, err = capsys.readouterr()
    assert db.closed
    return results, out, err


def test_report_gates_live_sources_and_retires_dead_ones(monkeypatch, capsys):
    """End to end: the workflow greps stdout for HARD_STOP, so retired rows
    must never print it while a live dead source still must."""
    db = FakeDB({"bond_scanner": DEAD_SOURCE, "mega_mutation": HIGH_SHARPE},
                liveness_rows=[{"source_system": "bond_scanner", "days_since_pick": 45},
                               {"source_system": "mega_mutation", "days_since_pick": 1}])
    results, out, err = _run_main(monkeypatch, db, capsys)
    by_source = {r["source"]: r for r in results}
    assert by_source["bond_scanner"]["status"] == "RETIRED"
    assert by_source["mega_mutation"]["status"] == "OK"
    assert "HARD_STOP" not in out
    assert "[RETIRED]" in out
    assert "Retired" in out
    assert "Problems: 0" in out
    assert err == ""


def test_report_still_fails_the_gate_on_a_live_dead_source(monkeypatch, capsys):
    db = FakeDB({"bond_scanner": DEAD_SOURCE},
                liveness_rows=[{"source_system": "bond_scanner", "days_since_pick": 2}])
    _, out, _ = _run_main(monkeypatch, db, capsys)
    assert out.count("HARD_STOP") == 1
    assert "Problems: 1" in out


def test_report_warns_and_treats_everything_as_live_without_liveness(monkeypatch, capsys):
    db = FakeDB({"bond_scanner": DEAD_SOURCE}, liveness_error=RuntimeError("no access"))
    results, out, err = _run_main(monkeypatch, db, capsys)
    assert results[0]["status"] == "HARD_STOP"
    assert out.count("HARD_STOP") == 1
    assert "Liveness unavailable" in err
    assert "HARD_STOP" not in err


def test_json_mode_is_parseable(monkeypatch, capsys):
    import json

    db = FakeDB({"bond_scanner": DEAD_SOURCE},
                liveness_rows=[{"source_system": "bond_scanner", "days_since_pick": 45}])
    _, out, err = _run_main(monkeypatch, db, capsys, argv=["--json"])
    payload = json.loads(out)
    assert payload[0]["status"] == "RETIRED"
    assert err == ""
