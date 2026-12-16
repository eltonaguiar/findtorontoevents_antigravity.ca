# #2395 - audit the rule-derived CME calendar against the CME product snapshot.
#
# data/cme_calendar/cme_calendar_2026-12-16.json is the CME product-calendar
# extract (last trade / first notice per contract). This test pins
# tools/futures_roll_calendar.py against it for every snapshot contract that the
# rule module supports (CL, ES, GC, ZN), including holiday-shifted dates such as
# CLF27 (Christmas), ESM27 (Juneteenth) and ZNH27 (Good Friday).
import json
from datetime import date, datetime
from pathlib import Path

import pytest

from tools.futures_roll_calendar import (
    add_business_days,
    generate_rows,
    is_business_day,
    third_friday,
)

SNAPSHOT = Path(__file__).resolve().parents[1] / 'data' / 'cme_calendar' / 'cme_calendar_2026-12-16.json'

# Roots the rule module can generate. The snapshot also carries NG and ZC,
# which have no rule implementation yet (not part of this holiday audit).
SUPPORTED_ROOTS = ('CL', 'ES', 'GC', 'ZN')
START_YEAR = 2015
END_YEAR = 2035


def _load_snapshot():
    return json.loads(SNAPSHOT.read_text(encoding='utf-8'))


def _rule_index():
    rows = generate_rows(list(SUPPORTED_ROOTS), START_YEAR, END_YEAR)
    return {row.contract_symbol: row for row in rows}


def _cme_code(root, code):
    # CME product pages use the clearing-style code for ZN ('21Z26' -> ZNZ26).
    if root == 'ZN' and code.startswith('21'):
        return 'ZN' + code[2:]
    return code


def _parse(value):
    return datetime.strptime(value, '%d %b %Y').date() if value else None


def _cases():
    snapshot = _load_snapshot()
    index = _rule_index()
    cases = []
    for root in SUPPORTED_ROOTS:
        for contract in snapshot.get(root, []):
            code = _cme_code(root, contract['code'])
            if code in index:
                cases.append((index[code], contract))
    return cases


CASES = _cases()
CASE_IDS = [rule.contract_symbol for rule, _ in CASES]


@pytest.mark.parametrize('rule, cme', CASES, ids=CASE_IDS)
def test_last_trade_matches_cme_snapshot(rule, cme):
    expected = _parse(cme['last_trade'])
    assert expected is not None, rule.contract_symbol
    assert date.fromisoformat(rule.expiry) == expected, (
        rule.contract_symbol, rule.expiry, expected.isoformat()
    )


@pytest.mark.parametrize('rule, cme', CASES, ids=CASE_IDS)
def test_first_notice_matches_cme_snapshot(rule, cme):
    expected = _parse(cme['first_notice'])
    if expected is None:
        pytest.skip('CME snapshot has no first notice (cash-settled)')
    assert rule.fnd is not None, rule.contract_symbol
    assert date.fromisoformat(rule.fnd) == expected, (
        rule.contract_symbol, rule.fnd, expected.isoformat()
    )


@pytest.mark.parametrize('rule, cme', CASES, ids=CASE_IDS)
def test_roll_date_is_5_bd_before_cme_first_notice(rule, cme):
    # Gate 1 requirement: roll = FND - 5 business days, using actual CME FND.
    expected = _parse(cme['first_notice'])
    if expected is None:
        pytest.skip('CME snapshot has no first notice (cash-settled)')
    assert date.fromisoformat(rule.roll_date) == add_business_days(expected, -5)


def test_snapshot_audit_covers_all_supported_roots():
    assert {rule.root for rule, _ in CASES} == set(SUPPORTED_ROOTS)


def test_snapshot_audit_is_not_vacuous():
    # 153 contracts at snapshot 2026-12-16; guard against a silently empty audit.
    assert len(CASES) >= 150


def test_clf27_christmas_shift_is_holiday_aware():
    # Naive 3 business days before 2026-12-25 is 2026-12-22; CME last trade is
    # 2026-12-21 because the 25th is Christmas, so the count starts from the
    # last business day before it (2026-12-24).
    assert add_business_days(date(2026, 12, 25), -3) == date(2026, 12, 22)
    assert _rule_index()['CLF27'].expiry == '2026-12-21'


def test_esm27_juneteenth_shifts_third_friday():
    # Third Friday Jun 2027 is 2027-06-18 (Juneteenth observed); CME says 06-17.
    assert third_friday(2027, 6) == date(2027, 6, 18)
    assert not is_business_day(date(2027, 6, 18))
    assert _rule_index()['ESM27'].expiry == '2027-06-17'


def test_znh27_good_friday_shift():
    # Good Friday 2027-03-26 is a CBOT rate-futures holiday in the window.
    assert _rule_index()['ZNH27'].expiry == '2027-03-19'


def test_gcz27_new_year_is_not_shifted_back_into_december():
    # 1 Jan 2028 is a Saturday and CME trades 2027-12-31 (no Friday shift).
    assert is_business_day(date(2027, 12, 31))
    assert _rule_index()['GCZ27'].expiry == '2027-12-29'
