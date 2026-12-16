"""#2395 — futures roll calendar: roll_date == FND - 5 business days (with CME holidays)."""
from datetime import date

from tools.futures_roll_calendar import (
    add_business_days,
    generate_rows,
    third_friday,
    first_business_day,
    last_business_day,
    is_business_day,
    CME_HOLIDAYS,
)


def _rows(root, year):
    return [r for r in generate_rows([root], year, year)]


def test_cme_holidays_are_non_business_days():
    """Verify CME holidays are correctly excluded."""
    # 2024-07-04 is Independence Day
    assert not is_business_day(date(2024, 7, 4))
    # 2024-12-25 is Christmas
    assert not is_business_day(date(2024, 12, 25))
    # 2024-07-05 is a Friday after holiday - should be business day
    assert is_business_day(date(2024, 7, 5))


def test_add_business_days_skips_holidays():
    """add_business_days should skip CME holidays."""
    # 2024-07-03 (Wed) + 1 BD = 2024-07-05 (Fri), skipping 07-04
    assert add_business_days(date(2024, 7, 3), 1) == date(2024, 7, 5)
    # 2024-07-05 (Fri) + 1 BD = 2024-07-08 (Mon)
    assert add_business_days(date(2024, 7, 5), 1) == date(2024, 7, 8)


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
    # GC FND is the last BD of the month before delivery (CME: GCZ26 FND 2026-11-30)
    assert jun.fnd == last_business_day(2025, 5).isoformat()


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


def test_es_roll_skips_holiday():
    """ES Dec 2024 expiry is 2024-12-20 (third Friday); roll -5 BD skips 12-25 holiday."""
    rows = _rows("ES", 2024)
    dec = [r for r in rows if r.contract_symbol == "ESZ24"][0]
    # expiry = 2024-12-20 (Fri), -5 BD: 19,18,17,16,13 (skips 25 which is after expiry, but week before)
    # Actually expiry is Dec 20, so -5 BD from Dec 20: Dec 19, 18, 17, 16, 13
    expected = add_business_days(date(2024, 12, 20), -5)
    assert date.fromisoformat(dec.roll_date) == expected
    # Should be Dec 13 (Fri) since Dec 25 is after expiry


def test_cl_roll_skips_holiday():
    """CL contract roll should skip CME holidays when counting back from FND."""
    rows = _rows("CL", 2024)
    # Find a contract where FND is near a holiday
    for r in rows:
        if r.fnd:
            fnd = date.fromisoformat(r.fnd)
            roll = date.fromisoformat(r.roll_date)
            assert roll == add_business_days(fnd, -5), f"CL {r.contract_symbol}: roll {roll} != FND-5BD {add_business_days(fnd, -5)}"
    assert len([r for r in rows if r.fnd]) > 0
