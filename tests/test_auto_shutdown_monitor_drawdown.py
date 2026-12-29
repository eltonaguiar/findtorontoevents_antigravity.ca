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

3. Issue #2620: CLOSED_STATUSES omitted TIME_EXIT, which is 85.6% of the live
   closed rows, so the verdict and the --diagnose windows were computed on the
   minority of closes that hit a bracket. TIME_EXIT is now a closed status.
"""
from __future__ import annotations

import math
import random
import re
import sqlite3
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pymysql
import pymysql.cursors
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
    # `unblocked_scanner`, not `bond_scanner`: a source already in
    # BLOCKED_SOURCE_SYSTEMS gets the non-gating BLOCKED verdict instead (see
    # tests/test_auto_shutdown_monitor_blocked.py), which is a different contract.
    res = check_source(FakeCursor(DEAD_SOURCE), "unblocked_scanner")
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
    assert check_source(FakeCursor(DEAD_SOURCE), "unblocked_scanner",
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
                "drawdown_sd_units", "drawdown_path_sigma", "days_since_pick",
                "days_since_close", "reasons"):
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


def _closed(returns, last_close):
    """Rows the way DIAGNOSIS_SQL returns them: newest first, each with a date."""
    n = len(returns)
    return [{"pnl_pct": r * 100.0, "closed_at": last_close - timedelta(days=n - 1 - i)}
            for i, r in enumerate(returns)]


class _DatedCursor:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, *a, **k):
        return None

    def fetchall(self):
        return self.rows


class FakeDB:
    """Routes the monitor's three queries by SQL shape."""

    def __init__(self, picks, liveness_rows=None, liveness_error=None, closed_at=None,
                 strategies=None, statuses=None):
        self.picks = picks
        self.liveness_rows = liveness_rows
        self.liveness_error = liveness_error
        # {source: [datetime, ...]} oldest first, same order as `picks[source]`.
        self.closed_at = closed_at or {}
        # {source: [{"strategy", "n", "avg_pnl_pct", "wins"}, ...]}
        self.strategies = strategies or {}
        # {source: [{"status", "n", "avg_pnl_pct", "wins"}, ...]}
        self.statuses = statuses or {}
        self.statements = []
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
        self.db.statements.append(sql)
        if "DATEDIFF" in sql:
            if self.db.liveness_error:
                raise self.db.liveness_error
            self.rows = self.db.liveness_rows or []
        elif "DISTINCT source_system" in sql:
            self.rows = [{"source_system": s} for s in self.db.picks]
        elif "GROUP BY strategy" in sql:
            self.strategy_params = params
            self.rows = self.db.strategies.get(params[0], [])
        elif "GROUP BY status" in sql:
            self.status_params = params
            self.rows = self.db.statuses.get(params[0], [])
        else:
            source = params[0]
            rows = _pct(self.db.picks[source])
            dates = self.db.closed_at.get(source) or []
            if dates:
                # _pct reverses, so row i is the (n-1-i)-th close of `dates`.
                for i, row in enumerate(rows):
                    row["closed_at"] = dates[len(rows) - 1 - i]
            self.rows = rows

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
    db = FakeDB({"unblocked_scanner": DEAD_SOURCE},
                liveness_rows=[{"source_system": "unblocked_scanner", "days_since_pick": 2}])
    _, out, _ = _run_main(monkeypatch, db, capsys)
    assert out.count("HARD_STOP") == 1
    assert "Problems: 1" in out


NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


def test_a_frozen_close_cluster_is_stale_evidence_not_hard_stop():
    """Run 51611760049: alpha_engine_fast's HARD_STOP rests on 100 closes that
    all landed by 2026-05-25 while the source kept emitting, so RETIRED (which
    reads emit age) could never fire and the gate failed every night on a
    period that had ended 213 days earlier."""
    rows = _closed(DEAD_SOURCE, datetime(2026, 5, 25, tzinfo=timezone.utc))
    res = check_source(_DatedCursor(rows), "alpha_engine_fast",
                       days_since_pick=18, now=NOW)
    assert res["days_since_close"] == 213
    assert res["status"] == "STALE_EVIDENCE"
    assert "HARD_STOP" not in res["status"]
    # The evidence stays on the page: only the verdict leaves the gate.
    assert res["n"] == 81
    assert res["drawdown_path_sigma"] > HARD_STOP_DRAWDOWN_SIGMA


def test_staleness_boundary_is_the_documented_window():
    fresh = _closed(DEAD_SOURCE, NOW - timedelta(days=mon.STALE_EVIDENCE_DAYS - 1))
    stale = _closed(DEAD_SOURCE, NOW - timedelta(days=mon.STALE_EVIDENCE_DAYS))
    assert check_source(_DatedCursor(fresh), "x", now=NOW)["status"] == "HARD_STOP"
    assert check_source(_DatedCursor(stale), "x", now=NOW)["status"] == "STALE_EVIDENCE"


def test_a_slow_turnover_source_is_not_excused_by_its_own_cadence():
    """A 28-day-hold book can be trading today with a 28-day-old newest close,
    so a flat 21-day window would excuse a live bleed on it. The window scales
    with the sample's own spacing: this book needs 84 days of silence."""
    def _spaced(gap_days, n=20):
        return [{"pnl_pct": p * 100.0,
                 "closed_at": NOW - timedelta(days=gap_days * (1 + i))}
                for i, p in enumerate([-0.05, 0.02] * (n // 2))]

    slow = check_source(_DatedCursor(_spaced(28)), "slow_book", now=NOW)
    assert slow["days_since_close"] == 28
    assert slow["status"] != "STALE_EVIDENCE"

    # Once it misses three of its own cycles it is a stall, not a live verdict.
    behind = [dict(r, closed_at=r["closed_at"] - timedelta(days=63))
              for r in _spaced(28)]
    stalled = check_source(_DatedCursor(behind), "slow_book", now=NOW)
    assert stalled["days_since_close"] == 91
    assert stalled["status"] == "STALE_EVIDENCE"


def test_an_aged_catastrophe_does_not_hard_stop_a_source_today():
    """Run 51611760049: combined_confidence_strategy was HARD_STOP on a -71.2%
    close from 2026-07-11 (166 days old) while the worst of its last 30 was
    -3%. A July loss is a fact about July; the verdict downgrades to the
    demotion its live Sharpe already earns, and says why the loss did not count.
    """
    # Reconstructed from the run: n=100, WR 36%, net -0.97%/trade,
    # path_sigma 1.45 (so the drawdown clause never fires - the worst-trade
    # clause is the only reason), newest close 16 days old (under the 21-day
    # staleness window, so the row is not stale either).
    body = [2.5 if i % 10 < 3 else -1.5 for i in range(99)]
    # Newest first; the catastrophe sits 166 days back, outside the window.
    shape = [(p, 1 + i) for i, p in enumerate(body[:59])]
    shape.append((-71.2, 166))
    shape += [(p, 168 + i) for i, p in enumerate(body[59:])]
    rows = [{"pnl_pct": p, "closed_at": NOW - timedelta(days=d)} for p, d in shape]

    res = check_source(_DatedCursor(rows), "combined_confidence_strategy", now=NOW)
    assert res["n"] == 100
    assert res["days_since_close"] == 1
    assert res["drawdown_path_sigma"] < HARD_STOP_DRAWDOWN_SIGMA
    assert res["status"] == "DEMOTE_TO_PAPER"
    assert any("166 days old" in r for r in res["reasons"])
    assert not any("HARD_STOP" in r for r in res["reasons"])

    # The same catastrophe inside the window still hard-stops, and the reason
    # carries its date so an operator can see the loss is current.
    live = [{"pnl_pct": -71.2, "closed_at": NOW - timedelta(days=3)}] + rows[1:]
    live_res = check_source(_DatedCursor(live), "catastrophe_today", now=NOW)
    assert live_res["status"] == "HARD_STOP"
    assert "2026-12-21" in live_res["reasons"][0]


def test_undated_closes_keep_the_verdict():
    """An unknown age must not excuse a bleed: missing `closed_at` is not
    evidence of staleness, and the gate is the only thing that fails CI."""
    res = check_source(FakeCursor(DEAD_SOURCE), "undated", now=NOW)
    assert res["days_since_close"] is None
    assert res["status"] == "HARD_STOP"


def test_a_live_bleed_still_fails_the_gate_beside_a_stale_row(monkeypatch, capsys):
    """The workflow greps stdout, so the two verdicts must be distinguishable
    there: a frozen source must not mask a live one, or add to it."""
    old = datetime(2026, 5, 25, tzinfo=timezone.utc)
    db = FakeDB({"frozen": DEAD_SOURCE, "live": DEAD_SOURCE},
                closed_at={"frozen": [old] * len(DEAD_SOURCE),
                           "live": [NOW - timedelta(days=1)] * len(DEAD_SOURCE)},
                liveness_rows=[{"source_system": "frozen", "days_since_pick": 1},
                               {"source_system": "live", "days_since_pick": 0}])
    results, out, _ = _run_main(monkeypatch, db, capsys)
    by_source = {r["source"]: r for r in results}
    assert by_source["frozen"]["status"] == "STALE_EVIDENCE"
    assert by_source["live"]["status"] == "HARD_STOP"
    assert out.count("HARD_STOP") == 1
    assert "Problems: 1" in out
    assert "[STALE_EVIDENCE]" in out


def test_report_warns_and_treats_everything_as_live_without_liveness(monkeypatch, capsys):
    db = FakeDB({"unblocked_scanner": DEAD_SOURCE}, liveness_error=RuntimeError("no access"))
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


# ---- diagnosis mode (2026-12-24) -------------------------------------------
# A HARD_STOP can rest on one old close: the gate reads the last 100 closes with
# no date filter, and the 30-day liveness rule only retires a source that has
# stopped emitting entirely. Diagnosis is what tells the two apart, so these
# tests pin that it reads the same closes as the gate and that it changes the
# verdict of nothing.

def _days_ago(days, now=None):
    now = now or datetime(2026, 12, 24, tzinfo=timezone.utc)
    return now - timedelta(days=days)


def test_diagnosis_reads_the_same_closes_the_gate_does():
    db = FakeDB({"bond_scanner": DEAD_SOURCE})
    cursor = db.cursor()
    gate = check_source(cursor, "bond_scanner")
    diag = mon.diagnose_source(cursor, "bond_scanner")
    assert diag["windows"][0]["n"] == gate["n"] == 81
    expected = sum(float(r) for r in DEAD_SOURCE) / len(DEAD_SOURCE) * 100.0
    assert diag["windows"][0]["net_pct"] == pytest.approx(round(expected, 3))
    assert diag["windows"][0]["path_sigma"] == gate["drawdown_path_sigma"]
    # Three windows over one fetch: the gate's, then 30 and 10 closes of it.
    assert [w["n"] for w in diag["windows"]] == [81, 30, 10]
    # Two close fetches (one per call), so three windows cost no extra query.
    assert sum(1 for s in db.statements if "closed_at FROM" in s) == 2


def test_diagnosis_separates_a_live_bleed_from_a_stale_cluster():
    """Same last-100 verdict, opposite reading: everything recent vs all old."""
    recent = [_days_ago(1)] * len(DEAD_SOURCE)
    stale = [_days_ago(200)] * len(DEAD_SOURCE)
    live = mon.diagnose_source(FakeDB({"s": DEAD_SOURCE}, closed_at={"s": recent}).cursor(), "s")
    dead = mon.diagnose_source(FakeDB({"s": DEAD_SOURCE}, closed_at={"s": stale}).cursor(), "s")
    assert live["recent"]["n"] == len(DEAD_SOURCE) and live["older"]["n"] == 0
    assert dead["recent"]["n"] == 0 and dead["older"]["n"] == len(DEAD_SOURCE)
    assert live["recent"]["net_pct"] < 0
    assert live["windows"][0]["newest"].date().isoformat() == "2026-12-23"
    assert dead["windows"][0]["oldest"].date().isoformat() == "2026-06-07"


def test_diagnosis_window_dates_follow_the_fetch_order():
    """`closed_at DESC` newest first, reversed into chronological order: the
    10-close window must be the newest ten, not the oldest ten."""
    dates = [_days_ago(100 - i) for i in range(100)]      # one per day, oldest first
    returns = [0.01] * 90 + [-0.05] * 10                  # the loss cluster is newest
    db = FakeDB({"s": returns}, closed_at={"s": dates})
    diag = mon.diagnose_source(db.cursor(), "s")
    assert diag["windows"][0]["net_pct"] > 0
    assert diag["windows"][2]["n"] == 10
    assert diag["windows"][2]["net_pct"] == pytest.approx(-5.0)
    assert diag["windows"][1]["n"] == 30
    assert diag["windows"][1]["net_pct"] == pytest.approx((20 * 1.0 - 10 * 5.0) / 30, abs=1e-6)


def test_diagnose_prints_for_flagged_sources_only_and_moves_no_verdict(monkeypatch, capsys):
    db = FakeDB({"unblocked_scanner": DEAD_SOURCE, "mega_mutation": HIGH_SHARPE},
                liveness_rows=[{"source_system": "unblocked_scanner", "days_since_pick": 2},
                               {"source_system": "mega_mutation", "days_since_pick": 1}])
    plain, out_plain, _ = _run_main(monkeypatch, db, capsys)
    db2 = FakeDB({"unblocked_scanner": DEAD_SOURCE, "mega_mutation": HIGH_SHARPE},
                 liveness_rows=[{"source_system": "unblocked_scanner", "days_since_pick": 2},
                                {"source_system": "mega_mutation", "days_since_pick": 1}])
    flagged, out, _ = _run_main(monkeypatch, db2, capsys, argv=["--diagnose"])
    assert [(r["source"], r["status"]) for r in plain] == \
           [(r["source"], r["status"]) for r in flagged]
    assert "Diagnosis of the flagged sources" in out
    assert out.count("\nunblocked_scanner\n") == 1
    assert "mega_mutation\n  last 100" not in out      # OK rows get no breakdown
    assert out_plain.count("Diagnosis") == 0
    assert "HARD_STOP" in out                          # the gate line still fires


def test_diagnose_json_stays_parseable(monkeypatch, capsys):
    import json

    db = FakeDB({"unblocked_scanner": DEAD_SOURCE},
                liveness_rows=[{"source_system": "unblocked_scanner", "days_since_pick": 2}])
    _, out, err = _run_main(monkeypatch, db, capsys, argv=["--json", "--diagnose"])
    payload = json.loads(out)
    assert payload["sources"][0]["status"] == "HARD_STOP"
    assert payload["diagnosis"][0]["source"] == "unblocked_scanner"
    assert err == ""


def test_diagnosis_counts_distinct_close_days(capsys):
    """A window stamped in one backfill pass is not a chronological series, so
    its path_sigma is row order, not a drawdown path. The count says so."""
    flat = [0.01] * 100                       # 100 closes, all one day
    spaced = [_days_ago(100 - i) for i in range(100)]   # one per day
    day = mon.datetime(2026, 12, 24, tzinfo=mon.timezone.utc)
    same = mon.diagnose_source(FakeDB({"s": flat}, closed_at={"s": [day] * 100}).cursor(), "s")
    spread = mon.diagnose_source(FakeDB({"s": flat}, closed_at={"s": spaced}).cursor(), "s")
    assert same["windows"][0]["dates"] == 1
    assert spread["windows"][0]["dates"] == 100
    mon.print_diagnosis([same, spread])
    out = capsys.readouterr().out
    assert "(1 day)" in out and "(100 days)" not in out


def test_degenerate_sigma_prints_as_inf(capsys):
    """Identical losing closes divide by zero: print `inf`, not a 17-digit number."""
    day = mon.datetime(2026, 12, 24, tzinfo=mon.timezone.utc)
    mon.print_diagnosis([mon.diagnose_source(
        FakeDB({"s": [-0.01] * 30}, closed_at={"s": [day] * 30}).cursor(), "s")])
    out = capsys.readouterr().out
    assert "path_sigma=  inf" in out
    assert "e+" not in out


def test_worst_closes_carry_dates(capsys):
    """`worst trade=-50%` alone cannot separate one trade from a repeated shape."""
    now = datetime(2026, 12, 24, tzinfo=timezone.utc)
    returns = [0.01] * 27 + [-0.50, -0.02, -0.30]
    dates = [_days_ago(30 - i, now) for i in range(30)]   # oldest first
    rep = mon.diagnose_source(FakeDB({"s": returns}, closed_at={"s": dates}).cursor(),
                              "s", now=now)
    assert [c["pnl_pct"] for c in rep["worst_closes"]] == [-50.0, -30.0, -2.0]
    assert [c["date"] for c in rep["worst_closes"]] == ["2026-12-21", "2026-12-23", "2026-12-22"]
    mon.print_diagnosis([rep])
    assert ("worst closes: -50.0% on 2026-12-21, -30.0% on 2026-12-23, "
            "-2.0% on 2026-12-22") in capsys.readouterr().out


def test_worst_closes_survive_a_null_date():
    rep = mon.diagnose_source(FakeDB({"s": [-0.4]}).cursor(), "s")
    assert rep["worst_closes"] == [{"pnl_pct": -40.0, "date": None}]


def test_strategy_breakdown_separates_a_dragging_strategy(capsys):
    """etf_all_strategies runs 7 strategies. A source-level WR of 3% cannot say
    whether one of them is the problem, and the fix is per strategy."""
    rows = [{"strategy": "etf_rsi2_pullback", "n": 22, "avg_pnl_pct": -2.4, "wins": 1},
            {"strategy": "etf_faber_tactical", "n": 5, "avg_pnl_pct": 0.6, "wins": 3}]
    rep = mon.diagnose_source(FakeDB({"etf_all_strategies": DEAD_SOURCE[:27]},
                                     strategies={"etf_all_strategies": rows}).cursor(),
                              "etf_all_strategies")
    assert [s["strategy"] for s in rep["strategies"]] == ["etf_rsi2_pullback", "etf_faber_tactical"]
    assert rep["strategies"][0]["wr"] == pytest.approx(1 / 22, abs=5e-4)
    assert rep["strategies"][0]["net_pct"] == -2.4
    mon.print_diagnosis([rep])
    out = capsys.readouterr().out
    # wr rounds to 3 decimals, so 1/22 prints as 4%, matching the gate's own wr.
    assert "by strategy: etf_rsi2_pullback n=22 WR=4% net=-2.40%" in out


def test_emit_age_prints_beside_close_age(capsys):
    """A source that emits today and last closed in May is accumulating open risk
    no close-based gate can see, and RETIRE_AFTER_DAYS cannot reach it either
    because it reads emit age. The two ages have to be visible together."""
    dates = [datetime(2026, 5, 25, tzinfo=timezone.utc) + timedelta(days=i)
             for i in range(4)]
    rep = mon.diagnose_source(
        FakeDB({"alpha_engine_fast": [-0.4, -0.5, -0.6, -0.7]},
               closed_at={"alpha_engine_fast": dates}).cursor(),
        "alpha_engine_fast", now=datetime(2026, 12, 24, tzinfo=timezone.utc),
        days_since_pick=1)
    assert rep["days_since_pick"] == 1
    mon.print_diagnosis([rep])
    out = capsys.readouterr().out
    assert "last pick 1d ago, last close 2026-05-28" in out


def test_emit_age_is_optional(capsys):
    """Liveness can be unavailable; the diagnosis must still print."""
    rep = mon.diagnose_source(FakeDB({"s": [-0.4, -0.5, -0.6]}).cursor(), "s")
    assert rep["days_since_pick"] is None
    mon.print_diagnosis([rep])
    assert "last pick" not in capsys.readouterr().out


def test_open_picks_separates_a_live_book_from_bookkeeping(capsys):
    """A HARD_STOP with nothing open is already stopped; the verdict only has
    money attached while picks are still held, and that is the difference
    between urgent and an entry in a kill list."""
    db = FakeDB({"dead": [-0.4, -0.5, -0.6]})
    for count in (0, 37):
        rep = mon.diagnose_source(db.cursor(), "dead", open_picks=count)
        assert rep["open_picks"] == count
        mon.print_diagnosis([rep])
        out = capsys.readouterr().out
        assert ("nothing left to stop" if count == 0 else "open picks: 37") in out


def test_open_exposure_scan_is_report_only():
    """An unavailable exposure count must not change a verdict or raise."""
    class Broken(FakeDB):
        def cursor(self):
            cur = super().cursor()
            real = cur.execute

            def execute(sql, params=None):
                if "closed_at IS NULL" in sql:
                    raise RuntimeError("access denied")
                return real(sql, params)

            cur.execute = execute
            return cur

    assert mon.load_open_exposure(Broken({}).cursor()) == {}


def test_strategy_breakdown_covers_the_window_it_explains():
    """The breakdown must describe the closes the verdict was built from.

    multi_asset_copytrader is judged on its last 100 closes and has thousands
    behind them. A GROUP BY over the whole history put `n=2804` in a row that
    says `n=100`, so the line claimed a composition for a sample it was not
    measuring. The subquery keeps it to the gate's own window.
    """
    db = FakeDB({"multi_asset_copytrader": DEAD_SOURCE[:100]})
    cursor = db.cursor()
    mon.diagnose_source(cursor, "multi_asset_copytrader")
    assert cursor.strategy_params == ("multi_asset_copytrader",
                                      mon.DIAGNOSIS_WINDOWS[0][1],
                                      mon.MIN_STRATEGY_TRADES)
    sql = [s for s in db.statements if "GROUP BY strategy" in s][0]
    assert "ORDER BY closed_at DESC LIMIT %s" in sql.replace("\n", " ")


def test_status_mix_separates_a_resolver_artifact(capsys):
    """The fixture below is the mix measured on live trading_picks for
    non_crypto_consensus on 2026-12-25 after TIME_EXIT entered the gate: its
    last 100 closes are TIME_EXIT n=98 (0 wins, net 0%), LOST n=1 (0 wins,
    -3.47%) and TP_HIT n=1 (1 win, +4.52%). Before #2620 the same window was
    LOST n=99 + TP_HIT n=1 over nine scattered days across seven months. A win
    rate over those closes is a statement about how the resolver labelled them,
    so the mix - not the WR - is what tells a reader whether the number is an
    edge or a label."""
    rows = [{"status": "TIME_EXIT", "n": 98, "avg_pnl_pct": 0.0, "wins": 0},
            {"status": "LOST", "n": 1, "avg_pnl_pct": -3.4668, "wins": 0},
            {"status": "TP_HIT", "n": 1, "avg_pnl_pct": 4.52, "wins": 1}]
    rep = mon.diagnose_source(FakeDB({"s": DEAD_SOURCE[:100]}, statuses={"s": rows}).cursor(),
                              "s")
    assert [s["status"] for s in rep["statuses"]] == ["TIME_EXIT", "LOST", "TP_HIT"]
    assert rep["statuses"][0]["wr"] == 0.0
    assert rep["statuses"][2]["wr"] == 1.0
    mon.print_diagnosis([rep])
    out = capsys.readouterr().out
    assert ("by status: TIME_EXIT n=98 WR=0% net=+0.00%, LOST n=1 WR=0% net=-3.47%, "
            "TP_HIT n=1 WR=100% net=+4.52%") in out


def test_status_mix_covers_the_window_it_explains():
    """Same rule as the strategy breakdown: the mix must describe the closes the
    verdict was built from, never the source's whole history."""
    db = FakeDB({"s": DEAD_SOURCE[:100]})
    cursor = db.cursor()
    mon.diagnose_source(cursor, "s")
    assert cursor.status_params == ("s", mon.DIAGNOSIS_WINDOWS[0][1])
    sql = [s for s in db.statements if "GROUP BY status" in s][0]
    assert "ORDER BY closed_at DESC LIMIT %s" in sql.replace("\n", " ")


def test_status_mix_is_optional(capsys):
    """A column the host does not have must warn, not fail the run."""
    class Boom(FakeDBCursor):
        def execute(self, sql, params=None):
            if "GROUP BY status" in sql:
                self.db.statements.append(sql)
                raise RuntimeError("Unknown column 'status'")
            super().execute(sql, params)

    db = FakeDB({"s": DEAD_SOURCE[:30]})
    rep = mon.diagnose_source(Boom(db), "s")
    assert rep["statuses"] == []
    assert "Unknown column 'status'" in capsys.readouterr().err
    mon.print_diagnosis([rep])
    assert "by status" not in capsys.readouterr().out


def test_strategy_breakdown_is_optional(monkeypatch, capsys):
    """A missing `strategy` column must warn, not fail the run - the diagnosis
    block is evidence, and losing it would be worse than losing this line."""
    class Boom(FakeDBCursor):
        def execute(self, sql, params=None):
            if "GROUP BY strategy" in sql:
                self.db.statements.append(sql)
                raise RuntimeError("Unknown column 'strategy'")
            super().execute(sql, params)

    db = FakeDB({"bond_scanner": DEAD_SOURCE[:30]})
    rep = mon.diagnose_source(Boom(db), "bond_scanner")
    assert rep["strategies"] == []
    assert "Unknown column 'strategy'" in capsys.readouterr().err
    mon.print_diagnosis([rep])
    assert "by strategy" not in capsys.readouterr().out


# ---- issue #2620: TIME_EXIT is a close -------------------------------------
# Live trading_picks has exactly five closed statuses - TIME_EXIT, TP_HIT, LOST,
# SL_HIT, EXPIRED - and TIME_EXIT is 85.6% of them. The query under test filters
# rows by the status list embedded in its SQL, so these tests only pass if the
# SQL the monitor actually builds includes TIME_EXIT.

def _status_list(sql):
    """The status literals in a `status [NOT] IN (...)` clause of a query."""
    m = re.search(r"status\s+(?:NOT\s+)?IN\s*\(([^)]*)\)", sql)
    assert m, f"no status IN clause in: {sql}"
    return set(re.findall(r"'([^']+)'", m.group(1)))


class _StatusFilteringCursor:
    """Emulates the SQL status filter: returns only rows whose status the query
    asks for. If a query omits TIME_EXIT, TIME_EXIT rows vanish, as in MySQL."""

    def __init__(self, rows):
        self.all_rows = rows
        self.rows = []

    def execute(self, sql, params=None):
        allowed = _status_list(sql)
        if "GROUP BY strategy" in sql:
            self.rows = []
        elif "GROUP BY status" in sql:
            buckets = {}
            for r in self.all_rows:
                if r["status"] not in allowed:
                    continue
                b = buckets.setdefault(r["status"], [0, 0.0, 0])
                b[0] += 1
                b[1] += float(r["pnl_pct"])
                b[2] += 1 if float(r["pnl_pct"]) > 0 else 0
            self.rows = [{"status": s, "n": v[0], "avg_pnl_pct": v[1] / v[0], "wins": v[2]}
                         for s, v in buckets.items()]
        else:
            self.rows = [r for r in self.all_rows if r["status"] in allowed]

    def fetchall(self):
        return self.rows


def test_time_exit_is_a_closed_status_in_every_monitor_query():
    """#2620 regression: the verdict, the strategy breakdown, the status mix and
    the open-exposure query must share one closed-status set and it must include
    TIME_EXIT, the status that carries 85.6% of live closes."""
    assert "TIME_EXIT" in mon.CLOSED_STATUSES
    expected = set(mon.CLOSED_STATUSES)
    for name in ("DIAGNOSIS_SQL", "STRATEGY_SQL", "STATUS_SQL", "OPEN_SQL"):
        assert _status_list(getattr(mon, name)) == expected, name
    assert "'TIME_EXIT'" in mon._CLOSED_IN


def test_time_exit_closes_are_counted_in_verdict_and_diagnosis():
    """A source whose closes are TIME_EXIT must be judged on them: before #2620
    these rows were filtered out of DIAGNOSIS_SQL and the source read NO_DATA."""
    now = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    # Newest first, all within one hour so the 100-row window is the sample.
    rows = [{"status": "TIME_EXIT", "pnl_pct": p * 100.0,
             "closed_at": now - timedelta(minutes=i)}
            for i, p in enumerate([-0.012] * 80 + [0.03] * 20)]
    res = check_source(_StatusFilteringCursor(rows), "non_crypto_consensus", now=now)
    assert res["status"] != "NO_DATA"
    assert res["n"] == 100
    assert res["wr"] == pytest.approx(0.2)

    diag = mon.diagnose_source(_StatusFilteringCursor(rows), "non_crypto_consensus",
                               now=now)
    assert diag["windows"][0]["n"] == 100
    assert diag["windows"][0]["wr"] == pytest.approx(0.2)
    assert [w["n"] for w in diag["windows"]] == [100, 30, 10]
    assert sum(s["n"] for s in diag["statuses"]) == 100
    assert [s["status"] for s in diag["statuses"]] == ["TIME_EXIT"]


# ---- issue #2854: RESOLVE_FAILED closes are not trades, and no bare `%` -----
# pymysql's paramstyle is pyformat, and a query with args is formatted as
# `query % escaped_args`. A lone `%` in a LIKE pattern is therefore a runtime
# ValueError ("unsupported format character") for every execute() that passes
# params - DIAGNOSIS_SQL, STRATEGY_SQL and STATUS_SQL all do. These tests run the
# real query strings through pymysql's own formatter, so a bare `%` fails here
# instead of in the nightly gate.

class _EscapingConnection:
    """The one Connection method pymysql's Cursor.mogrify needs."""

    def escape(self, obj, mapping=None):
        return pymysql.converters.escape_item(obj, "utf8mb4", mapping=mapping)


@pytest.mark.parametrize("name,params", [
    ("DIAGNOSIS_SQL", ("bond_scanner", 100)),
    ("STRATEGY_SQL", ("bond_scanner", 100, 3)),
    ("STATUS_SQL", ("bond_scanner", 100)),
])
def test_gate_queries_format_with_their_real_params(name, params):
    """Every parameterized gate query must survive `query % args`."""
    sql = pymysql.cursors.Cursor(_EscapingConnection()).mogrify(
        getattr(mon, name), params)
    assert "%s" not in sql
    assert "'bond_scanner'" in sql
    for reason in mon._FAKE_RESOLVE_REASONS:
        assert "'%s'" % reason in sql


def test_fake_resolve_predicate_keeps_nulls_and_real_closes():
    """Exclude exactly the two reasons the resolver writes on a failed fetch.

    NULL exit_reason (a legacy close) and every other reason stay. An unknown
    RESOLVE_FAILED_* stays too: only the two recorded fake-close reasons are
    known non-trades, and a gate that drops an unfamiliar row is the failure
    that hides a bleed.
    """
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE t (exit_reason TEXT)")
    db.executemany("INSERT INTO t VALUES (?)", [
        (None,), ("TP_HIT",), ("TIME_EXIT",), ("SL_HIT",), ("",),
        ("RESOLVE_FAILED_BREAKEVEN",), ("RESOLVE_FAILED_MAX_RETRIES",),
        ("RESOLVE_FAILED_SOMETHING_ELSE",),
    ])
    kept = {r[0] for r in db.execute(
        "SELECT exit_reason FROM t WHERE " + mon._FAKE_RESOLVE_EXCLUDED)}
    assert kept == {None, "", "TP_HIT", "TIME_EXIT", "SL_HIT",
                    "RESOLVE_FAILED_SOMETHING_ELSE"}
