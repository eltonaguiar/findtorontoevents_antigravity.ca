"""#2395 — futures roll calendar: roll_date == FND - 5 business days."""
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools import futures_roll_calendar as F  # noqa: E402


def test_roll_is_five_bdays_before_fnd():
    # CLF27 FND Wed 23 Dec 2026 -> 5 business days back: 22,21,18,17,16 Dec
    assert F.roll_date_for_fnd(date(2026, 12, 23)) == date(2026, 12, 16)


def test_weekend_is_skipped():
    # FND Mon 2026-12-28 -> Fri 25 excluded? 25 Dec 2026 is a Friday (holiday not in source)
    # business days back: 25 (Fri), 24, 23, 22, 21 -> 21 Dec
    assert F.roll_date_for_fnd(date(2026, 12, 28)) == date(2026, 12, 21)
    # FND Tue 2027-01-05 -> 4,3,31 Dec, 30, 29 -> 29 Dec 2026
    assert F.roll_date_for_fnd(date(2027, 1, 5)) == date(2026, 12, 29)


def test_parse_and_build_from_calendar():
    cal = {"CL": [
        {"contract_month": "Jan 2027", "code": "CLF27", "first_notice": "23 Dec 2026",
         "last_trade": "21 Dec 2026", "settlement": "21 Dec 2026"},
        {"contract_month": "Bad", "code": "X", "first_notice": ""},
    ]}
    rows = F.build_roll_calendar(cal)
    assert len(rows) == 1
    r = rows[0]
    assert r["code"] == "CLF27"
    assert r["first_notice"] == "2026-12-23"
    assert r["roll_date"] == "2026-12-16"
    assert r["roll_date"] == F.roll_date_for_fnd(date.fromisoformat(r["first_notice"])).isoformat()
    assert r["last_trade"] == "2026-12-21"


def test_repo_calendar_file_builds_and_next_roll():
    cal = F.load_calendar()
    assert cal, "data/cme_calendar/cme_calendar_*.json is missing"
    rows = F.build_roll_calendar(cal)
    assert rows
    for r in rows:
        fnd = date.fromisoformat(r["first_notice"])
        assert r["roll_date"] == F.roll_date_for_fnd(fnd).isoformat()
        assert date.fromisoformat(r["roll_date"]) < fnd
    nr = F.next_roll(rows, "CL", date(2026, 12, 16))
    assert nr is not None and nr["code"] == "CLF27"
