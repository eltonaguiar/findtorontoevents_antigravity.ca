"""Offline tests for live-monitor/sports_clv_writer.py.

No network, no database: every test either exercises a pure function or drives
the SQL builder against a fake cursor.
"""

import datetime as dt
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
_LM = os.path.join(_REPO, "live-monitor")
if _LM not in sys.path:
    sys.path.insert(0, _LM)

import sports_clv_writer as w  # noqa: E402


# ------------------------------------------------------------------ clv math

def test_clv_pct_matches_the_tables_own_convention():
    # Verified against stored rows on 2026-12-13: opening 1.72 -> closing 13.00
    # is stored as 655.8140, i.e. (13/1.72 - 1) * 100.
    assert w.clv_pct(1.72, 13.00) == 655.814
    assert w.clv_pct(2.08, 1.02) == -50.9615
    assert w.clv_pct(1.94, 2.00) == 3.0928


def test_clv_pct_refuses_non_prices():
    assert w.clv_pct(0, 2.0) is None
    assert w.clv_pct(1.0, 2.0) is None
    assert w.clv_pct(None, 2.0) is None
    assert w.clv_pct("x", 2.0) is None


def test_implied_prob():
    assert w.implied_prob(2.0) == 0.5
    assert w.implied_prob(1.0) is None
    assert w.implied_prob(None) is None


def test_devig_proportional_removes_the_margin():
    fair, overround = w.devig_proportional([1.91, 1.91])
    assert overround == pytest.approx(0.04712, abs=1e-5)
    assert sum(fair) == pytest.approx(1.0)
    assert fair[0] == pytest.approx(0.5)


def test_devig_proportional_rejects_a_bad_price_mix():
    fair, overround = w.devig_proportional([2.0, 0.5])
    assert fair == []
    assert overround is None


# ------------------------------------------------------------- ledger rows

def test_bet_id_is_stable_and_price_sensitive():
    a = w.bet_id_for("ev1", "h2h", "Home", "2026-12-13 19:00:00", 2.10)
    b = w.bet_id_for("ev1", "H2H", "home", "2026-12-13 19:00:00", 2.10)
    c = w.bet_id_for("ev1", "h2h", "Home", "2026-12-13 19:00:00", 2.11)
    assert a == b, "identity must not depend on case"
    assert a != c, "a different taken price is a different bet"
    assert a.startswith("sha1:") and len(a) == 45


def test_flatten_maps_the_frozen_row_shape():
    row = {
        "event_id": "ev1", "sport": "basketball_nba", "league": "NBA",
        "home_team": "Home", "away_team": "Away",
        "commence_time": "2026-12-13T19:00:00Z",
        "market": "h2h", "selection": "Home", "point": None,
        "taken_price": 2.10, "taken_at": "2026-12-13T18:00:00Z",
        "soft_book": "betway", "soft_book_available_at": "2026-12-13T17:59:00Z",
        "sharp_book": "pinnacle",
        "sharp_snapshot_at_entry": {"selection": 2.02, "other": 1.84},
        "sharp_snapshot_at_close": {"selection": 2.05, "other": 1.82},
        "closing_snapshot_at": "2026-12-13T18:59:00Z", "snapshot_count_24h": 6,
        "devig_method": "proportional",
        "p_fair_entry": 0.4911, "p_fair_close": 0.4840,
        "entry_ev": 0.0313, "clv_fair": 0.0164, "clv_raw_vs_sharp": -0.0244,
        "overround_entry": 0.0412, "overround_close": 0.0431,
        "venue": {"eligible": True, "reasons": ["V1", "V5"], "quarantined": False},
        "stake_pct": 0.0075, "result": None, "pnl_pct": None,
        "bankroll_after": None,
    }
    flat = w.flatten_bet_row(row)
    assert flat["sharp_entry_selection"] == 2.02
    assert flat["sharp_entry_other"] == 1.84
    assert flat["sharp_close_selection"] == 2.05
    assert flat["venue_eligible"] == 1
    assert flat["venue_quarantined"] == 0
    assert flat["venue_reasons"] == "V1,V5"
    assert flat["commence_time"] == "2026-12-13 19:00:00"
    assert flat["taken_at"] == "2026-12-13 18:00:00"
    assert flat["bet_id"].startswith("sha1:")
    assert set(w._BET_COLUMNS) == set(flat.keys())


def test_flatten_defaults_registered_at_to_the_prereg_date():
    flat = w.flatten_bet_row({"event_id": "e", "market": "h2h",
                              "selection": "X", "taken_at": "2026-12-13T00:00:00Z",
                              "taken_price": 2.0})
    assert flat["registered_at"] == "2026-12-13"
    assert flat["sharp_book"] == "pinnacle"
    assert flat["devig_method"] == "proportional"
    assert flat["venue_eligible"] == 0


def test_build_clv_row_keeps_h2h_pointless():
    ev = {"id": "ev1", "sport": "basketball_nba", "home_team": "H",
          "away_team": "A", "commence_time": "2026-12-13T19:00:00Z"}
    row = w.build_clv_row(ev, {"name": "H", "price": 2.0}, 0.5,
                          observed_at="2026-12-13 18:50:00")
    # A NULL point is what stops the spread/total collision that made the
    # legacy rows unreadable (see updates/2026-12-13-sports-clv-closing-capture.md).
    assert row["outcome_point"] is None
    assert row["opening_price"] == row["closing_price"] == 2.0
    assert row["closing_implied_prob"] == 0.5
    assert row["closing_true_prob"] == 0.5
    assert row["clv_pct"] is None, "clv_pct is computed by SQL from the preserved open"


# --------------------------------------------------------------------- SQL

def test_clv_upsert_never_overwrites_the_open():
    sql = w._SQL_CLV_UPSERT
    assert "opening_price        = IF(opening_price > 0, opening_price, VALUES(opening_price))" in sql
    assert "clv_pct              = ROUND((VALUES(closing_price) / NULLIF(opening_price, 0) - 1) * 100, 4)" in sql
    assert "closing_price        = VALUES(closing_price)" in sql


def test_bets_upsert_covers_every_column_and_keeps_created_at():
    sql = w._SQL_BETS_UPSERT
    for col in w._BET_COLUMNS:
        assert "`%s`" % col in sql
    assert "`created_at` = VALUES" not in sql


# ---------------------------------------------------------------------- DB

class FakeCursor:
    def __init__(self, sink):
        self.sink = sink

    def execute(self, sql, params=None):
        self.sink.append((" ".join(sql.split()), params))

    def fetchone(self):
        return (0,)


class FakeConn:
    def __init__(self):
        self.calls = []
        self.commits = 0

    def cursor(self):
        return FakeCursor(self.calls)

    def commit(self):
        self.commits += 1


def test_write_clv_rows_executes_one_statement_per_row():
    conn = FakeConn()
    rows = [{"event_id": "a"}, {"event_id": "b"}]
    assert w.write_clv_rows(conn, rows) == 2
    assert conn.commits == 1
    assert len(conn.calls) == 2


def test_write_bet_rows_flattens_before_executing():
    conn = FakeConn()
    n = w.write_bet_rows(conn, [{"event_id": "e", "selection": "X",
                                 "market": "h2h", "taken_at": "2026-12-13T00:00:00Z",
                                 "taken_price": 2.0}])
    assert n == 1
    params = conn.calls[0][1]
    assert params["bet_id"].startswith("sha1:")
    assert params["registered_at"] == "2026-12-13"


def test_connect_refuses_without_a_password(monkeypatch):
    monkeypatch.setenv("SPORTS_DB_PASS", "")
    with pytest.raises(SystemExit) as exc:
        w.connect({})
    assert "SPORTS_DB_PASS" in str(exc.value)


def test_migrate_applies_the_checked_in_ddl():
    conn = FakeConn()
    applied = w.migrate(conn)
    assert applied
    assert any("CREATE TABLE IF NOT EXISTS" in a or a.startswith("CREATE TABLE") for a in applied)
    ddl = open(os.path.join(_LM, "sql", "sports_clv_v3_2026_12_13.sql"),
               encoding="utf-8").read()
    assert "lm_sports_clv_bets" in ddl
    assert "PRIMARY KEY (`bet_id`)" in ddl


# ------------------------------------------------------------ credit meter

class _RowCursor(FakeCursor):
    def __init__(self, sink, row):
        super().__init__(sink)
        self.row = row

    def fetchone(self):
        return self.row


class _RowConn(FakeConn):
    def __init__(self, row):
        super().__init__()
        self.row = row

    def cursor(self):
        return _RowCursor(self.calls, self.row)


def test_month_credits_used_parses_the_sum():
    conn = _RowConn((37,))
    assert w.month_credits_used(conn) == 37
    sql = conn.calls[0][0]
    assert "lm_sports_credit_usage" in sql
    assert "DATE_FORMAT" in sql


def test_month_credits_used_tolerates_null():
    assert w.month_credits_used(_RowConn((None,))) == 0
    assert w.month_credits_used(_RowConn(None)) == 0


def test_record_credit_use_skips_zero_and_writes_a_meter_row():
    conn = FakeConn()
    w.record_credit_use(conn, "basketball_nba", 0)
    assert conn.calls == []
    w.record_credit_use(conn, "basketball_nba", 2)
    assert "lm_sports_credit_usage" in conn.calls[0][0]
    assert conn.calls[0][1] == ("basketball_nba", 2)
    assert conn.commits == 1


def test_month_credits_used_never_sends_a_format_literal_in_the_sql_text():
    """Regression: the monthly guard silently read the LIFETIME meter.

    `'%%Y-%%m-01 00:00:00'` with no args is interpolated by nobody, so MySQL
    saw the literal doubled percent; DATE_FORMAT then returned the string
    '%Y-%m-01 00:00:00', which coerces to the zero date, so
    `request_time >= <zero date>` matched every row. Measured 2026-12-14 on
    lm_sports_credit_usage: shipped query 589, corrected 0, cap 450.
    The format string is a bound parameter now, so the SQL text carries no
    '%' except the one placeholder.
    """
    conn = _RowConn((0,))
    assert w.month_credits_used(conn) == 0
    sql, params = conn.calls[0]
    assert params == ("%Y-%m-01 00:00:00",)
    assert "%" not in sql.replace("%s", "")
