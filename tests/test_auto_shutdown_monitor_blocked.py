"""Non-gating BLOCKED verdict for sources already in BLOCKED_SOURCE_SYSTEMS.

The Auto-Shutdown Source Monitor (run 52255538448, 2026-12-28) gated CI on
QuanEngine and bond_scanner, both of which audit_trail.quality_gates already
hard-blocks - their picks are hidden from every view. Stopping a source that
cannot trade is bookkeeping, and both rows had 0 open picks ("nothing left to
stop"). The BLOCKED verdict keeps every number in the JSON as evidence and
takes only that row out of the workflow's `grep HARD_STOP` gate, the same
contract RETIRED and STALE_EVIDENCE already use.

This is a contract-change *proposal* for owner review: issue #2854 forbids
loosening the gate, so nothing changes for a source that is not blocked - the
tests below pin both halves, including the fail-safe when the blocked-source
list cannot be read at all.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools import auto_shutdown_monitor as mon  # noqa: E402
from tools.auto_shutdown_monitor import (  # noqa: E402
    HARD_STOP_DRAWDOWN_SIGMA,
    check_source,
)


# bond_scanner, reconstructed in the existing monitor tests: 81 closes, 9% WR,
# Sharpe -13.55 - a HARD_STOP on path-sigma.
DEAD_SOURCE = [0.004] * 7 + [-0.015] * 74


@pytest.fixture(autouse=True)
def _fresh_blocked_cache():
    """The predicate is cached per process; no test may inherit another's."""
    mon._BLOCKED_CHECK = None
    yield
    mon._BLOCKED_CHECK = None


class FakeCursor:
    """Serves the closes for every query, like the existing monitor tests."""

    def __init__(self, returns):
        self.rows = [{"pnl_pct": r * 100.0} for r in reversed(returns)]

    def execute(self, *a, **k):
        return None

    def fetchall(self):
        return self.rows


def test_a_blocked_source_cannot_hard_stop():
    res = check_source(FakeCursor(DEAD_SOURCE), "bond_scanner")
    assert res["status"] == "BLOCKED"
    assert "HARD_STOP" not in res["status"]
    assert not any("HARD_STOP" in r for r in res["reasons"])
    # The evidence is still reported, only the verdict changes.
    assert res["n"] == 81
    assert res["wr"] < 0.10
    assert res["rolling_sharpe"] < 0
    assert res["drawdown_path_sigma"] > HARD_STOP_DRAWDOWN_SIGMA
    assert "blocked source system" in res["reasons"][0]


def test_an_unblocked_source_with_the_same_closes_still_hard_stops():
    res = check_source(FakeCursor(DEAD_SOURCE), "unblocked_scanner")
    assert res["status"] == "HARD_STOP"
    assert "path-sigma" in res["reasons"][0]


def test_quanengine_spelling_folds_to_blocked_and_alpha_engine_does_not():
    assert mon._is_blocked_source("QuanEngine") is True
    assert mon._is_blocked_source("quan_engine") is True
    assert mon._is_blocked_source("alpha_engine") is False
    assert mon._is_blocked_source("unblocked_scanner") is False


def test_a_raising_blocked_check_fails_safe_to_hard_stop(capsys):
    def boom(name):
        raise RuntimeError("blocked list exploded")

    mon._BLOCKED_CHECK = boom
    res = check_source(FakeCursor(DEAD_SOURCE), "bond_scanner")
    assert res["status"] == "HARD_STOP"
    assert "blocked-source check failed" in capsys.readouterr().err


def test_an_unimportable_blocked_list_fails_safe_to_hard_stop(monkeypatch, capsys):
    # A None entry in sys.modules makes the import raise ImportError.
    monkeypatch.setitem(sys.modules, "audit_trail.quality_gates", None)
    res = check_source(FakeCursor(DEAD_SOURCE), "bond_scanner")
    assert res["status"] == "HARD_STOP"
    assert "blocked-source list unavailable" in capsys.readouterr().err


class FakeDB:
    """Routes the monitor's queries by SQL shape (same ids as the monitor's)."""

    def __init__(self, picks):
        self.picks = picks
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
            self.rows = [{"source_system": s, "days_since_pick": 1} for s in self.db.picks]
        elif "DISTINCT source_system" in sql:
            self.rows = [{"source_system": s} for s in self.db.picks]
        elif "GROUP BY strategy" in sql or "GROUP BY status" in sql:
            self.rows = []
        elif "source_system, COUNT(*)" in sql:
            self.rows = []
        else:
            self.rows = [{"pnl_pct": r * 100.0}
                         for r in reversed(self.db.picks[params[0]])]

    def fetchall(self):
        return self.rows


def _run_main(monkeypatch, db, capsys):
    monkeypatch.setattr(mon, "connect", lambda: db)
    monkeypatch.setattr(sys, "argv", ["auto_shutdown_monitor.py"])
    results = mon.main()
    out, err = capsys.readouterr()
    return results, out, err


def test_report_prints_blocked_rows_outside_the_gate(monkeypatch, capsys):
    """The workflow greps stdout: a blocked row must never print HARD_STOP,
    while a live unblocked dead source in the same report still must."""
    db = FakeDB({"bond_scanner": DEAD_SOURCE, "unblocked_scanner": DEAD_SOURCE})
    results, out, err = _run_main(monkeypatch, db, capsys)
    by_source = {r["source"]: r for r in results}
    assert by_source["bond_scanner"]["status"] == "BLOCKED"
    assert by_source["unblocked_scanner"]["status"] == "HARD_STOP"
    assert out.count("HARD_STOP") == 1          # only the unblocked row
    assert "[BLOCKED]" in out
    assert "Problems: 1" in out                 # the blocked row is not a problem
    assert err == ""
