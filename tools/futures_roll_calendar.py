#!/usr/bin/env python3
"""Rule-derived futures roll calendar (paper/research only).

Generates contract expiration/FND/roll_date rows for ES,NQ,CL,GC,ZN,6E,ZB.
Rules are based on published CME/NYMEX/COMEX/CBOT contract specs; this is
NOT an authoritative exchange calendar. Verify against official CME calendars
before any production use.

Issue: #2395 (DATA-BLOCKER) Futures: Contract-level roll data + roll calendar missing
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass, asdict
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable, List, Optional

# CME/US exchange holidays 2015-2026 (non-authoritative, static list for research only).
# Source: CME Group holiday schedules published annually. Includes US federal holidays
# observed by CME. Verify against official CME calendars before production use.
CME_HOLIDAYS: set[str] = {
    # 2015
    "2015-01-01", "2015-01-19", "2015-02-16", "2015-05-25", "2015-07-03",
    "2015-09-07", "2015-11-26", "2015-12-25",
    # 2016
    "2016-01-01", "2016-01-18", "2016-02-15", "2016-05-30", "2016-07-04",
    "2016-09-05", "2016-11-24", "2016-12-26",
    # 2017
    "2017-01-02", "2017-01-16", "2017-02-20", "2017-05-29", "2017-07-04",
    "2017-09-04", "2017-11-23", "2017-12-25",
    # 2018
    "2018-01-01", "2018-01-15", "2018-02-19", "2018-05-28", "2018-07-04",
    "2018-09-03", "2018-11-22", "2018-12-25",
    # 2019
    "2019-01-01", "2019-01-21", "2019-02-18", "2019-05-27", "2019-07-04",
    "2019-09-02", "2019-11-28", "2019-12-25",
    # 2020
    "2020-01-01", "2020-01-20", "2020-02-17", "2020-05-25", "2020-07-03",
    "2020-09-07", "2020-11-26", "2020-12-25",
    # 2021
    "2021-01-01", "2021-01-18", "2021-02-15", "2021-05-31", "2021-07-05",
    "2021-09-06", "2021-11-25", "2021-12-24",
    # 2022
    "2022-01-01", "2022-01-17", "2022-02-21", "2022-05-30", "2022-07-04",
    "2022-09-05", "2022-11-24", "2022-12-26",
    # 2023
    "2023-01-02", "2023-01-16", "2023-02-20", "2023-05-29", "2023-07-04",
    "2023-09-04", "2023-11-23", "2023-12-25",
    # 2024
    "2024-01-01", "2024-01-15", "2024-02-19", "2024-05-27", "2024-07-04",
    "2024-09-02", "2024-11-28", "2024-12-25",
    # 2025
    "2025-01-01", "2025-01-20", "2025-02-17", "2025-05-26", "2025-07-04",
    "2025-09-01", "2025-11-27", "2025-12-25",
    # 2026
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-05-25", "2026-07-03",
    "2026-09-07", "2026-11-26", "2026-12-25",
}

MONTH_CODES = {1:"F",2:"G",3:"H",4:"J",5:"K",6:"M",7:"N",8:"Q",9:"U",10:"V",11:"X",12:"Z"}
CODE_TO_MONTH = {v:k for k,v in MONTH_CODES.items()}
QUARTERLY_MONTHS = [3,6,9,12]  # H,M,U,Z


@dataclass
class ContractRow:
    root: str
    contract_symbol: str
    expiry: str
    fnd: Optional[str]
    roll_date: str
    rule: str
    source: str = "rule_derived_verify_against_cme"


def is_business_day(d: date) -> bool:
    # Weekend + CME holidays calendar. The static list covers 2015-2026; later
    # years (the CME snapshot runs to 2034) use the computed federal holidays.
    if d.weekday() >= 5:
        return False
    if d.isoformat() in CME_HOLIDAYS:
        return False
    return d.year < 2021 or d.isoformat() not in us_federal_holidays(d.year)


def add_business_days(d: date, n: int) -> date:
    step = 1 if n >= 0 else -1
    remaining = abs(n)
    cur = d
    while remaining > 0:
        cur += timedelta(days=step)
        if is_business_day(cur):
            remaining -= 1
    return cur


def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    # weekday: Mon=0..Sun=6, n=1-based
    d = date(year, month, 1)
    while d.weekday() != weekday:
        d += timedelta(days=1)
    d += timedelta(days=7*(n-1))
    return d


def third_friday(year: int, month: int) -> date:
    return nth_weekday(year, month, 4, 3)


def last_business_day(year: int, month: int) -> date:
    # last calendar day of month then step back to business day
    if month == 12:
        d = date(year+1,1,1) - timedelta(days=1)
    else:
        d = date(year, month+1, 1) - timedelta(days=1)
    while not is_business_day(d):
        d -= timedelta(days=1)
    return d


def first_business_day(year: int, month: int) -> date:
    d = date(year, month, 1)
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


def _observed(d: date) -> date:
    # Weekend-observed date (Sat -> Fri, Sun -> Mon) for US federal holidays.
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


def us_federal_holidays(year: int) -> set[str]:
    # US federal holidays observed by CME (same convention as CME_HOLIDAYS),
    # for years beyond the static 2015-2026 list. New Year's Day is not
    # shifted back into the prior year: CME trades on 31 Dec when 1 Jan is a
    # Saturday (the static list has 2022-01-01 but not 2021-12-31).
    out = {date(year, 1, 1).isoformat()}
    out.add(nth_weekday(year, 1, 0, 3).isoformat())    # Martin Luther King Jr. Day
    out.add(nth_weekday(year, 2, 0, 3).isoformat())    # Presidents Day
    memorial = date(year, 5, 31)                       # Memorial Day: last Monday of May
    while memorial.weekday() != 0:
        memorial -= timedelta(days=1)
    out.add(memorial.isoformat())
    if year >= 2021:                                  # Juneteenth (federal since 2021)
        out.add(_observed(date(year, 6, 19)).isoformat())
    out.add(_observed(date(year, 7, 4)).isoformat())   # Independence Day
    out.add(nth_weekday(year, 9, 0, 1).isoformat())    # Labor Day
    out.add(nth_weekday(year, 11, 3, 4).isoformat())   # Thanksgiving
    out.add(_observed(date(year, 12, 25)).isoformat())  # Christmas
    return out


def good_friday(year: int) -> date:
    # CBOT interest-rate futures close on Good Friday (Easter Sunday - 2 days).
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    easter = date(year, month, day + 1)
    return easter - timedelta(days=2)


def contract_symbol(root: str, year: int, month: int) -> str:
    yy = str(year)[-2:]
    return f"{root}{MONTH_CODES[month]}{yy}"


def es_nq_row(root: str, year: int, month: int) -> ContractRow:
    # Cash-settled equity index futures: last trade = third Friday of contract
    # month, moved to the prior business day when that Friday is an exchange
    # holiday (e.g. ESM27: Juneteenth observed 2027-06-18 -> last trade 06-17).
    # No FND. Roll 5 business days before last trade (common liquidity roll).
    expiry = third_friday(year, month)
    while not is_business_day(expiry):
        expiry -= timedelta(days=1)
    roll = add_business_days(expiry, -5)
    return ContractRow(root, contract_symbol(root,year,month), expiry.isoformat(), None, roll.isoformat(),
                       "5_bd_before_last_trade_third_friday_no_fnd_cash_settled")


def sixe_row(year: int, month: int) -> ContractRow:
    # 6E: quarterly, last trade 2 business days before third Wednesday.
    # Approximate FND as last trade day for this rule-derived calendar.
    third_wed = nth_weekday(year, month, 2, 3)
    last_trade = add_business_days(third_wed, -2)
    roll = add_business_days(last_trade, -5)  # conservative 5bd before last trade
    return ContractRow("6E", contract_symbol("6E",year,month), last_trade.isoformat(), last_trade.isoformat(), roll.isoformat(),
                       "5_bd_before_last_trade_2bd_before_third_wed_rule_derived")


def prev_month(year: int, month: int):
    return (year - 1, 12) if month == 1 else (year, month - 1)


def kth_last_business_day(year: int, month: int, k: int) -> date:
    """k-th last business day of the month (k=1 is the last business day)."""
    cur = last_business_day(year, month)
    for _ in range(k - 1):
        cur = add_business_days(cur, -1)
    return cur


def cl_last_trade(year: int, month: int) -> date:
    """CL: 3 BD before the 25th of the month before delivery.

    If the 25th is a non-business day, count 3 BD back from the last business
    day before the 25th (e.g. Dec 2026: 25th is a holiday, anchor Dec 24,
    last trade Dec 21).
    """
    py, pm = prev_month(year, month)
    d25 = date(py, pm, 25)
    if is_business_day(d25):
        return add_business_days(d25, -3)
    anchor = d25 - timedelta(days=1)
    while not is_business_day(anchor):
        anchor -= timedelta(days=1)
    return add_business_days(anchor, -3)


def cl_row(year: int, month: int) -> ContractRow:
    # CL (NYMEX): FND = last trade + 2 BD (CME calendar: CLF27 last trade
    # 2026-12-21, first notice 2026-12-23). Roll = FND - 5 BD.
    last_trade = cl_last_trade(year, month)
    fnd = add_business_days(last_trade, 2)
    roll = add_business_days(fnd, -5)
    return ContractRow("CL", contract_symbol("CL", year, month), last_trade.isoformat(), fnd.isoformat(), roll.isoformat(),
                       "5_bd_before_fnd_fnd_last_trade_plus_2bd_last_trade_3bd_before_25th_of_prior_month_rule_derived")


def gc_row(year: int, month: int) -> ContractRow:
    # GC (COMEX): last trade 3rd-last BD of the delivery month; FND = last BD
    # of the month before delivery (CME: GCZ26 last trade 2026-12-29, first
    # notice 2026-11-30; GCF27 first notice 2026-12-31).
    py, pm = prev_month(year, month)
    fnd = last_business_day(py, pm)
    last_trade = kth_last_business_day(year, month, 3)
    roll = add_business_days(fnd, -5)
    return ContractRow("GC", contract_symbol("GC", year, month), last_trade.isoformat(), fnd.isoformat(), roll.isoformat(),
                       "5_bd_before_fnd_fnd_last_bd_prior_month_last_trade_3rd_last_bd_delivery_month_rule_derived")


def zn_zb_row(root: str, year: int, month: int) -> ContractRow:
    # ZN/ZB (CBOT): last trade 7 BD before the last BD of the delivery month
    # (CME 21H27: last trade 2027-03-19, first notice 2027-02-26; 21Z26 first
    # notice 2026-11-30). FND = last BD of the month before delivery.
    # '7 BD before' is the 8th-last BD counting the last one (Mar 2027 -> 03-22),
    # and CBOT rate futures also close on Good Friday (2027-03-26), -> 03-19.
    py, pm = prev_month(year, month)
    fnd = last_business_day(py, pm)
    last_trade = kth_last_business_day(year, month, 8)
    gf = good_friday(year)
    if last_trade < gf <= last_business_day(year, month):
        last_trade = add_business_days(last_trade, -1)
    roll = add_business_days(fnd, -5)
    return ContractRow(root, contract_symbol(root, year, month), last_trade.isoformat(), fnd.isoformat(), roll.isoformat(),
                       "5_bd_before_fnd_fnd_last_bd_prior_month_last_trade_7bd_before_last_bd_rule_derived")


def generate_rows(roots: Iterable[str], start_year: int, end_year: int) -> List[ContractRow]:
    rows: List[ContractRow] = []
    for root in roots:
        for year in range(start_year, end_year+1):
            months = QUARTERLY_MONTHS if root in ("ES","NQ","ZN","ZB","6E") else list(range(1,13))
            # CL/GC trade many months; include monthly for coverage.
            for month in months:
                if root in ("ES","NQ"):
                    rows.append(es_nq_row(root, year, month))
                elif root == "6E":
                    rows.append(sixe_row(year, month))
                elif root == "CL":
                    rows.append(cl_row(year, month))
                elif root == "GC":
                    rows.append(gc_row(year, month))
                elif root in ("ZN","ZB"):
                    rows.append(zn_zb_row(root, year, month))
                else:
                    raise ValueError(f"unsupported root: {root}")
    # deterministic sort
    rows.sort(key=lambda r: (r.root, r.expiry, r.contract_symbol))
    return rows


def write_csv(rows: List[ContractRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(asdict(rows[0]).keys()))
        w.writeheader()
        for r in rows:
            w.writerow(asdict(r))


def write_json(rows: List[ContractRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(r) for r in rows], indent=2) + "\n")


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--roots", default="ES,NQ,CL,GC,ZN,6E,ZB")
    ap.add_argument("--start-year", type=int, default=2015)
    ap.add_argument("--end-year", type=int, default=2028)
    ap.add_argument("--out-csv", default="data/futures/roll_calendar_rule_derived.csv")
    ap.add_argument("--out-json", default="data/futures/roll_calendar_rule_derived.json")
    args = ap.parse_args()
    roots = [r.strip().upper() for r in args.roots.split(",") if r.strip()]
    rows = generate_rows(roots, args.start_year, args.end_year)
    write_csv(rows, Path(args.out_csv))
    write_json(rows, Path(args.out_json))
    print(f"rows={len(rows)} roots={roots} out_csv={args.out_csv} out_json={args.out_json}")


if __name__ == "__main__":
    main()
