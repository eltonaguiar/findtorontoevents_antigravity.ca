#!/usr/bin/env python3
"""Deterministic tests for the E0.3 degenerate-ledger and E0.4 price-reproduction
gates in tools/strategy_hub.py.

Both gates exist to keep a verdict off a ledger that cannot support one, and -
just as importantly - to keep a verdict ON a ledger that merely looks suspicious.
So every test here is two-way:

  E0.3  one repeated return value is not evidence of a rule. PC-01 (43 trades,
        6 distinct returns, -5.284573 printed 20 times) must BLOCK. A fixed stop
        is the legitimate version of the same shape and must NOT block: HNB4
        -PENNY-DIPBUY books -7.6 on 140 trades and still shows 199 distinct
        returns, HERMES-N07 shows 311 of 407. The distinction is a *floor on
        distinct values*, not "no repetition at all".

  E0.4  an entry_px that no documented OHLC series on its own entry date matches
        is a contradiction. But a single-column comparison is a trap: this board
        prices some rows off Adj Close (TLT 2002: 37.65 == adj 37.6532) and some
        off the raw open (DOGE 2017-11-23: 0.001819 == open). Testing one column
        makes a convention mismatch look like fabrication (33% then 43% of the
        board "failed"). The gate therefore tests all four documented series and
        only fires when EVERY one of them is contradicted. A symbol the local
        cache has no bars for is NOT_EVALUABLE, never a fail.

Run:
  python3 -m pytest tests/test_hub_degenerate_and_price_gates.py -q
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402


# --------------------------------------------------------------------------
# fixtures
# --------------------------------------------------------------------------
def _clear_panel_cache():
    H._PANEL_CACHE.clear()


@pytest.fixture
def panel(tmp_path, monkeypatch):
    """Point the panel dir at a tmp dir and hand back a writer.

    write(sym, rows) where rows is [(date, adj_close, close, high, low, open)].
    """
    d = tmp_path / "hub_scan"
    d.mkdir()
    monkeypatch.setattr(H, "_PANEL_DIR", str(d))
    _clear_panel_cache()

    def write(sym, rows):
        with open(os.path.join(str(d), sym + "_1d.csv"), "w") as fh:
            fh.write("Date,Adj Close,close,high,low,open,volume\n")
            for dt, adj, cl, hi, lo, op in rows:
                fh.write("%s,%r,%r,%r,%r,%r,1000\n" % (dt, adj, cl, hi, lo, op))

    yield write
    _clear_panel_cache()


def nets_distinct(k, n, base=-3.0, step=0.37):
    """n returns taking exactly k distinct values (the rest repeat the first)."""
    out = [base + step * i for i in range(k)]
    out += [base] * (n - k)
    return out


# --------------------------------------------------------------------------
# E0.3 degenerate ledger - the blocking side
# --------------------------------------------------------------------------
def test_pc01_shape_blocks():
    """PC-01 by its measured numbers: 43 trades, 6 distinct, one value x20."""
    nets = nets_distinct(6, 43)
    nets[3] = -5.284573          # the repeated value
    nets = [-5.284573] * 20 + [0.4, 1.1, -2.2, 3.3, 0.9, -1.4] + [0.42, -0.17] * 8
    out = H._degenerate_ledger(nets)
    assert out["distinct"] == len(set(round(x, 6) for x in nets))
    assert out["distinct"] < H.DEGENERATE_MIN_DISTINCT
    assert out["distinct_share"] < H.DEGENERATE_MAX_DISTINCT_SHARE
    assert out["degenerate"] is True
    assert out["modal_value"] == -5.284573
    assert out["modal_count"] == 20


def test_two_distinct_values_over_many_trades_blocks():
    out = H._degenerate_ledger([1.0] * 50 + [-1.0] * 50)
    assert out["degenerate"] is True
    assert out["distinct"] == 2


def test_nineteen_distinct_over_sixty_trades_blocks():
    """Just under the distinct floor, and sparse enough to fall under the share
    floor too (19/60 = 0.317). Both conjuncts must hold to block."""
    out = H._degenerate_ledger(nets_distinct(19, 60))
    assert out["distinct"] == 19
    assert out["degenerate"] is True


# --------------------------------------------------------------------------
# E0.3 - the not-blocking side
# --------------------------------------------------------------------------
def test_hnb4_penny_dipbuy_shape_does_not_block():
    """199 distinct returns alongside 140 fixed-stop exits. Clears the distinct
    floor, so the fixed-stop exemption is never even needed."""
    nets = [-7.6] * 140 + [0.3 + 0.05 * i for i in range(198)]
    out = H._degenerate_ledger(nets)
    assert out["distinct"] == 199
    assert out["distinct"] >= H.DEGENERATE_MIN_DISTINCT
    assert out["degenerate"] is False


def test_hermes_n07_shape_does_not_block():
    """311 distinct of 407 trades."""
    out = H._degenerate_ledger(nets_distinct(311, 407))
    assert out["distinct"] == 311
    assert out["degenerate"] is False


def test_exactly_twenty_distinct_is_not_degenerate():
    """The floor is `distinct < 20`, so 20 clears it - a boundary that must not
    drift by one."""
    out = H._degenerate_ledger(nets_distinct(20, 55))
    assert out["distinct"] == 20
    assert out["degenerate"] is False


def test_dense_ledger_clears_the_distinct_floor():
    """25 distinct over 200 trades (share 0.125) repeats values heavily but
    clears the distinct floor, so it is not called degenerate."""
    out = H._degenerate_ledger(nets_distinct(25, 200))
    assert out["distinct"] == 25
    assert out["distinct_share"] < H.DEGENERATE_MAX_DISTINCT_SHARE
    assert out["degenerate"] is False


def test_under_ten_trades_is_not_evaluable_not_a_block():
    """Too few trades to say anything: return None, never a fail."""
    assert H._degenerate_ledger([1.0, -1.0, 1.0]) is None


# --------------------------------------------------------------------------
# E0.3 - the fixed-stop exemption
# --------------------------------------------------------------------------
def test_declared_stop_matching_the_repeated_value_exempts():
    """A stop that books the same loss every time is a real barrier, not a
    fabricated ledger. The exemption needs a DECLARED stop level that matches
    the dominant repeated value."""
    nets = [-6.0] * 40 + [0.5 + 0.1 * i for i in range(8)]   # 9 distinct, n=48
    out = H._degenerate_ledger(nets, {"stop_pct": 6.0})
    assert out["degenerate"] is False
    assert out["stop_exempt"] is True
    assert out["stop_level"] == 6.0


def test_declared_sl_pct_with_opposite_sign_also_exempts():
    nets = [-6.0] * 40 + [0.5 + 0.1 * i for i in range(8)]
    out = H._degenerate_ledger(nets, {"sl_pct": -6.0})
    assert out["stop_exempt"] is True
    assert out["degenerate"] is False


def test_repeated_value_with_no_declared_stop_still_blocks():
    """The conservative default: repetition without a named barrier blocks."""
    nets = [-6.0] * 40 + [0.5 + 0.1 * i for i in range(8)]
    out = H._degenerate_ledger(nets, {})
    assert out["degenerate"] is True
    assert out["stop_exempt"] is False


def test_declared_stop_that_does_not_match_does_not_exempt():
    """A stop level that is nowhere near the repeated value is not a cover."""
    nets = [-6.0] * 40 + [0.5 + 0.1 * i for i in range(8)]
    out = H._degenerate_ledger(nets, {"stop_pct": 2.0})
    assert out["degenerate"] is True
    assert out["stop_exempt"] is False


# --------------------------------------------------------------------------
# E0.4 price reproduction - the panel reader
# --------------------------------------------------------------------------
def test_panel_series_reads_all_four_documented_series(panel):
    panel("SPY", [("2026-01-02", 100.0, 101.0, 102.0, 99.0, 100.5)])
    ser = H._panel_series("SPY")
    adj, cl, adj_open, op, lo = ser["2026-01-02"]
    assert adj == pytest.approx(100.0)
    assert cl == pytest.approx(101.0)
    assert op == pytest.approx(100.5)
    # adj_open is DataFrame-open (column 5) scaled by the adj/close ratio
    assert adj_open == pytest.approx(100.5 * (100.0 / 101.0))


def test_panel_series_resolves_equals_and_slash_symbols(panel):
    """panel_paths sanitises '=' and '/' to '_', so the resolver must too."""
    panel("EUR_USD", [("2026-01-02", 1.1, 1.1, 1.1, 1.1, 1.1)])
    panel("BTC_USDT", [("2026-01-02", 6.0, 6.0, 6.0, 6.0, 6.0)])
    assert H._panel_series("EUR/USD") is not None      # / -> _
    assert H._panel_series("EUR=USD") is not None      # = -> _
    assert H._panel_series("BTC=USDT") is not None     # = -> _


def test_panel_series_is_cached(panel):
    panel("SPY", [("2026-01-02", 100.0, 101.0, 102.0, 99.0, 100.5)])
    a = H._panel_series("SPY")
    b = H._panel_series("SPY")
    assert a is b


def test_missing_panel_is_none_not_a_failure(panel):
    panel("SPY", [("2026-01-02", 100.0, 101.0, 102.0, 99.0, 100.5)])
    assert H._panel_series("NOT-A-SYMBOL") is None


# --------------------------------------------------------------------------
# E0.4 - the contradiction test
# --------------------------------------------------------------------------
def _trade(sym, ts, px):
    return {"symbol": sym, "entry_ts": ts, "entry_px": px, "net_pct": 1.0}


def test_price_matching_adj_close_reproduces(panel):
    """TLT 2002: entry_px 37.65 against adj close 37.6532 - a match on the adj
    column even though raw close is 86.34."""
    panel("TLT", [("2002-10-30", 37.6532, 86.34, 87.0, 85.0, 86.0)])
    out = H._price_reproduction([_trade("TLT", "2002-10-30T14:30:00Z", 37.65)])
    assert out["priced"] == 1
    assert out["mismatch"] == 0
    assert out["blocked"] is False


def test_price_matching_the_open_reproduces(panel):
    """DOGE 2017-11-23: entry_px 0.001819 == open, well away from adj close."""
    panel("DOGE-USD", [("2017-11-23", 0.0020, 0.0021, 0.0022, 0.0017, 0.001819)])
    out = H._price_reproduction([_trade("DOGE-USD", "2017-11-23T00:00:00Z", 0.001819)])
    assert out["priced"] == 1
    assert out["mismatch"] == 0
    assert out["blocked"] is False


def test_price_matching_no_series_is_a_mismatch(panel):
    panel("SPY", [("2026-01-02", 100.0, 101.0, 102.0, 99.0, 100.5)])
    out = H._price_reproduction([_trade("SPY", "2026-01-02T14:30:00Z", 55.0)])
    assert out["priced"] == 1
    assert out["mismatch"] == 1
    assert out["worst"][0] == "SPY"
    assert out["worst"][2] == "2026-01-02"


def test_unpriced_symbol_is_unevaluable_not_a_failure(panel):
    panel("SPY", [("2026-01-02", 100.0, 101.0, 102.0, 99.0, 100.5)])
    out = H._price_reproduction([_trade("GHOST", "2026-01-02T14:30:00Z", 1.0)])
    assert out["priced"] == 0
    assert out["unevaluable"] == 1
    assert out["mismatch"] == 0
    assert out["blocked"] is False
    assert out["mismatch_share"] is None


def test_date_outside_the_panel_is_unevaluable(panel):
    panel("SPY", [("2026-01-02", 100.0, 101.0, 102.0, 99.0, 100.5)])
    out = H._price_reproduction([_trade("SPY", "1999-01-02T14:30:00Z", 100.0)])
    assert out["priced"] == 0
    assert out["unevaluable"] == 1
    assert out["blocked"] is False


def test_tolerance_boundary(panel):
    # 1% is the tolerance; a 0.5% gap reproduces, a 3% gap does not.
    panel("SPY", [("2026-01-02", 100.0, 100.0, 100.0, 100.0, 100.0)])
    assert H._price_reproduction([_trade("SPY", "2026-01-02", 100.5)])["mismatch"] == 0
    assert H._price_reproduction([_trade("SPY", "2026-01-02", 103.0)])["mismatch"] == 1


def test_majority_contradiction_blocks(panel):
    """More than 20% of priceable trades contradicted -> BLOCKED_ON_DATA."""
    panel("SPY", [("2026-01-02", 100.0, 100.0, 100.0, 100.0, 100.0)])
    good = [_trade("SPY", "2026-01-02", 100.1) for _ in range(6)]
    bad = [_trade("SPY", "2026-01-02", 200.0) for _ in range(4)]
    out = H._price_reproduction(good + bad)
    assert out["priced"] == 10
    assert out["mismatch"] == 4
    assert out["mismatch_share"] == pytest.approx(0.4)
    assert out["blocked"] is True


def test_small_minority_contradiction_does_not_block(panel):
    panel("SPY", [("2026-01-02", 100.0, 100.0, 100.0, 100.0, 100.0)])
    good = [_trade("SPY", "2026-01-02", 100.1) for _ in range(9)]
    bad = [_trade("SPY", "2026-01-02", 200.0)]
    out = H._price_reproduction(good + bad)
    assert out["mismatch"] == 1
    assert out["mismatch_share"] == pytest.approx(0.1)
    assert out["blocked"] is False    # below the 20% ceiling


# --------------------------------------------------------------------------
# wiring: reclassify_from_trades actually applies the verdicts
# --------------------------------------------------------------------------
def _row(rid, trades):
<<<<<<< HEAD
    return {"id": rid, "name": rid, "agent": "zoo", "asset_class": "EQUITY",
            "side": "LONG", "status": "CANDIDATE",
=======
    # cost_bps_rt is declared because a row that declares none is now
    # BLOCKED_ON_DATA at the cost step (see tests/test_hub_status_exits.py). These
    # two tests are about the degenerate-ledger gate, so the row has to be able to
    # reach the ladder for "not blocked" to mean "the ledger is dense enough".
    return {"id": rid, "name": rid, "agent": "zoo", "asset_class": "EQUITY",
            "side": "LONG", "status": "CANDIDATE", "cost_bps_rt": 20,
>>>>>>> origin/main
            "evidence": {"trades": trades}}


def test_reclassify_blocks_a_degenerate_row(panel):
    panel("SPY", [("2026-01-02", 100.0, 100.0, 100.0, 100.0, 100.0)])
    tr = []
    for i in range(12):                 # unique stamp: identical fills would be
        t = _trade("SPY", "2026-01-%02d" % (i + 1), 100.0)   # deduped before the gate
        t["net_pct"] = [-1.0, 0.5, 2.0][i % 3]               # 3 distinct over 12
        tr.append(t)
    rows = [_row("PC-X", tr)]
    H.reclassify_from_trades(rows)
    assert rows[0]["status"] == "BLOCKED_ON_DATA"
    assert rows[0]["status_source"] == "degenerate ledger"
    assert rows[0]["evidence"]["degenerate_ledger"]["distinct"] == 3


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def test_reclassify_stamps_the_cost_disclosure_on_a_degenerate_row(panel, tmp_path):
    """The degenerate early exit used to skip evidence.cost_basis entirely.

    PC-01 (43 trades, no gross_pct) therefore published cost_basis.status=None,
    which tools/check_cost_basis.py blocks - the row publishes statistics on a
    basis its declaration does not describe. That was red on every run of the
    gate, independently of any PR's diff. The verdict stays BLOCKED_ON_DATA;
    the disclosure must still be stamped so the gate can tolerate the row as
    unverifiable instead of blocking it.
    """
    panel("SPY", [("2026-01-02", 100.0, 100.0, 100.0, 100.0, 100.0)])
    tr = []
    for i in range(12):                 # unique stamp: identical fills would be
        t = _trade("SPY", "2026-01-%02d" % (i + 1), 100.0)   # deduped before the gate
        t["net_pct"] = [-1.0, 0.5, 2.0][i % 3]               # 3 distinct over 12
        tr.append(t)
    row = _row("PC-01", tr)
    row["cost_bps_rt"] = 30
    H.reclassify_from_trades([row])
    assert row["status"] == "BLOCKED_ON_DATA"
    cb = row["evidence"]["cost_basis"]
    assert cb["status"] == "not_restatable_from_ledger"
    assert cb["gross_available"] is False
    assert cb["not_restatable_reason"]

    import json
    from tools.check_cost_basis import check
    hub = tmp_path / "hub.json"
    hub.write_text(json.dumps({"strategies": [row]}), encoding="utf-8")
    rep = check(str(hub))
    assert rep["violations"] == [], rep["violations"]
    assert rep["unverifiable"][0]["id"] == "PC-01"


<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
def test_reclassify_does_not_block_a_dense_row(panel):
    panel("SPY", [("2026-01-02", 100.0, 100.0, 100.0, 100.0, 100.0)])
    tr = []
    for i in range(60):                 # unique stamps so dedupe keeps all 60
        t = _trade("SPY", "2026-01-02T%02d:%02d:00Z" % (i // 60, i % 60), 100.0)
        t["net_pct"] = -20.0 + 0.9 * (i % 40)                # 40 distinct over 60
        tr.append(t)
    rows = [_row("DENSE", tr)]
    H.reclassify_from_trades(rows)
    assert "degenerate_ledger" not in rows[0]["evidence"]
    assert rows[0]["status"] != "BLOCKED_ON_DATA"
