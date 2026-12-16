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
    # Weekend + CME holidays calendar
    if d.weekday() >= 5:
        return False
    return d.isoformat() not in CME_HOLIDAYS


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


def contract_symbol(root: str, year: int, month: int) -> str:
    yy = str(year)[-2:]
    return f"{root}{MONTH_CODES[month]}{yy}"


def es_nq_row(root: str, year: int, month: int) -> ContractRow:
    # Cash-settled equity index futures: last trade = third Friday of contract month.
    # No FND. Roll 5 business days before last trade (common liquidity roll).
    expiry = third_friday(year, month)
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


def cl_row(year: int, month: int) -> ContractRow:
    # CL (NYMEX): trading terminates 3 business days prior to 25th calendar day
    # of month prior to contract month. FND is business day after last trade.
    # Delivery month is `month`; prior month is month-1.
    prev_year = year if month > 1 else year-1
    prev_month = month-1 if month > 1 else 12
    day25 = date(prev_year, prev_month, 25)
    last_trade = add_business_days(day25, -3)
    fnd = add_business_days(last_trade, 1)
    roll = add_business_days(fnd, -5)
    return ContractRow("CL", contract_symbol("CL",year,month), last_trade.isoformat(), fnd.isoformat(), roll.isoformat(),
                       "5_bd_before_fnd_last_trade_3bd_before_25th_of_prior_month_rule_derived")


def gc_row(year: int, month: int) -> ContractRow:
    # GC (COMEX): delivery in contract month; FND = first business day of delivery month.
    # Last trading day is usually business day prior to last business day of delivery month.
    # Rule-derived approximation.
    fnd = first_business_day(year, month)
    last_biz = last_business_day(year, month)
    last_trade = add_business_days(last_biz, -2)  # approx
    roll = add_business_days(fnd, -5)
    return ContractRow("GC", contract_symbol("GC",year,month), last_trade.isoformat(), fnd.isoformat(), roll.isoformat(),
                       "5_bd_before_fnd_fnd_first_bd_delivery_month_last_trade_approx_rule_derived")


def zn_zb_row(root: str, year: int, month: int) -> ContractRow:
    # ZN/ZB (CBOT): FND is first business day of delivery month; last trade 7 BD before last BD of delivery month.
    fnd = first_business_day(year, month)
    last_biz = last_business_day(year, month)
    last_trade = add_business_days(last_biz, -7)
    roll = add_business_days(fnd, -5)
    return ContractRow(root, contract_symbol(root,year,month), last_trade.isoformat(), fnd.isoformat(), roll.isoformat(),
                       "5_bd_before_fnd_fnd_first_bd_delivery_month_last_trade_7bd_before_month_end_rule_derived")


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
    ap.add_argument("--end-year", type=int, default=2026)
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
