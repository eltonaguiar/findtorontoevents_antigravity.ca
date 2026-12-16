"""#2395 — pin the roll calendar to the CME product-calendar extract (2026-12-16).

Values come from data/cme_calendar/cme_calendar_2026-12-16.json on main.
"""
from datetime import date

from tools.futures_roll_calendar import add_business_days, generate_rows


def _ix(roots=("CL", "GC", "ZN", "ES", "NQ", "6E", "ZB"), years=(2024, 2028)):
    rows = generate_rows(list(roots), years[0], years[1])
    return {r.contract_symbol: r for r in rows}


def test_cl_fnd_is_last_trade_plus_2bd():
    ix = _ix(("CL",))
    clf27 = ix["CLF27"]
    assert clf27.expiry == "2026-12-21"  # CME last trade
    assert clf27.fnd == "2026-12-23"     # CME first notice
    clg27 = ix["CLG27"]
    assert clg27.expiry == "2027-01-20"
    assert clg27.fnd == "2027-01-22"


def test_gc_fnd_is_last_bd_of_prior_month():
    ix = _ix(("GC",))
    gcz26 = ix["GCZ26"]
    assert gcz26.expiry == "2026-12-29"  # CME last trade
    assert gcz26.fnd == "2026-11-30"     # CME first notice
    gcf27 = ix["GCF27"]
    assert gcf27.fnd == "2026-12-31"
    assert gcf27.expiry == "2027-01-27"


def test_zn_fnd_and_last_trade_match_cme():
    ix = _ix(("ZN",))
    znh27 = ix["ZNH27"]
    assert znh27.expiry == "2027-03-19"  # 7 BD before last BD, Good Friday 2027-03-26 excluded (CME 21H27)
    assert znh27.fnd == "2027-02-26"     # CME 21H27 first notice
    znz26 = ix["ZNZ26"]
    assert znz26.fnd == "2026-11-30"


def test_roll_is_5bd_before_fnd_for_delivered_roots():
    ix = _ix()
    for sym in ("CLF27", "GCF27", "ZNH27", "ZNZ26"):
        r = ix[sym]
        assert date.fromisoformat(r.roll_date) == add_business_days(date.fromisoformat(r.fnd), -5), sym


def test_es_cash_settled_has_no_fnd():
    ix = _ix(("ES",))
    assert ix["ESZ26"].expiry == "2026-12-18"
    assert ix["ESZ26"].fnd is None
