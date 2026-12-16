from datetime import date

from tools.futures_roll_calendar import (
    add_business_days,
    generate_rows,
    third_friday,
    first_business_day,
)


def _rows(root, year):
    return [r for r in generate_rows([root], year, year)]


def test_es_no_fnd_and_roll_is_5bd_before_expiry():
    rows = _rows("ES", 2025)
    dec = [r for r in rows if r.contract_symbol == "ESZ25"][0]
    assert dec.expiry == "2025-12-19"  # third Friday
    assert dec.fnd is None  # cash-settled, no FND
    assert dec.roll_date == add_business_days(date.fromisoformat(dec.expiry), -5).isoformat()


def test_nq_quarterly_months_only():
    rows = _rows("NQ", 2024)
    months = [r.contract_symbol[2] for r in rows]  # month code
    assert months == ["H", "M", "U", "Z"]


def test_cl_has_fnd_and_roll_is_5bd_before_fnd():
    rows = _rows("CL", 2024)
    jan = [r for r in rows if r.contract_symbol == "CLF24"][0]
    assert jan.fnd is not None
    fnd = date.fromisoformat(jan.fnd)
    roll = date.fromisoformat(jan.roll_date)
    assert roll == add_business_days(fnd, -5)


def test_gc_has_fnd_and_roll_is_5bd_before_fnd():
    rows = _rows("GC", 2025)
    jun = [r for r in rows if r.contract_symbol == "GCM25"][0]
    assert jun.fnd is not None
    assert date.fromisoformat(jun.roll_date) == add_business_days(date.fromisoformat(jun.fnd), -5)
    assert jun.fnd == first_business_day(2025, 6).isoformat()


def test_zn_has_fnd_and_roll_is_5bd_before_fnd():
    rows = _rows("ZN", 2025)
    mar = [r for r in rows if r.contract_symbol == "ZNH25"][0]
    assert mar.fnd is not None
    assert date.fromisoformat(mar.roll_date) == add_business_days(date.fromisoformat(mar.fnd), -5)


def test_roll_dates_monotonic_per_root():
    rows = generate_rows(["ES", "CL"], 2020, 2022)
    for root in ["ES", "CL"]:
        r = [x for x in rows if x.root == root]
        rolls = [x.roll_date for x in r]
        assert rolls == sorted(rolls)


def test_third_friday_known_value():
    assert third_friday(2025, 12) == date(2025, 12, 19)
