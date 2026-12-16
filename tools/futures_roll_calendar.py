"""Futures roll calendar from CME contract calendars (#2395, 2026-12-16).

Data: ``data/cme_calendar/cme_calendar_*.json`` — extracted in-browser from the
public CME product calendar pages (no key). Each row carries the contract code,
first/last trade, settlement and first notice day (FND).

Rule (PREREG_futures_roll_tsmom_20261215.md Gate 1): roll = exactly 5 business
days before FND. Business days skip Saturdays and Sundays only (CME holiday
calendars are not in the source; a roll that lands on a holiday is moved to the
previous business day by ``_is_weekday``).

CLI:
    python tools/futures_roll_calendar.py [--date YYYY-MM-DD] [--out path]
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
CALENDAR_DIR = ROOT / "data" / "cme_calendar"
ROLL_BDAYS_BEFORE_FND = 5


def _parse_cme_date(s: str) -> Optional[date]:
    """Parse '23 Dec 2026' (CME product calendar date shape)."""
    s = (s or "").strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, "%d %b %Y").date()
    except ValueError:
        pass
    try:
        return datetime.strptime(s, "%d %B %Y").date()
    except ValueError:
        return None


def _is_weekday(d: date) -> bool:
    return d.weekday() < 5


def bdays_before(d: date, n: int) -> date:
    """Return the date n weekdays before d (d itself not counted)."""
    cur = d
    left = n
    while left > 0:
        cur -= timedelta(days=1)
        if _is_weekday(cur):
            left -= 1
    return cur


def roll_date_for_fnd(fnd: date, n: int = ROLL_BDAYS_BEFORE_FND) -> date:
    """Roll date = n business days before the first notice day."""
    return bdays_before(fnd, n)


def load_calendar(path: Optional[Path] = None) -> dict:
    """Load the newest cme_calendar_*.json file."""
    if path is None:
        files = sorted(CALENDAR_DIR.glob("cme_calendar_*.json"))
        if not files:
            return {}
        path = files[-1]
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_roll_calendar(cal: Optional[dict] = None) -> list[dict]:
    """One row per contract with an FND: roll_date, fnd, last_trade."""
    cal = cal if cal is not None else load_calendar()
    rows = []
    for product, contracts in (cal or {}).items():
        if not isinstance(contracts, list):
            continue  # skip _meta
        for c in contracts or []:
            if not isinstance(c, dict):
                continue
            fnd = _parse_cme_date(c.get("first_notice", ""))
            if fnd is None:
                continue
            roll = roll_date_for_fnd(fnd)
            rows.append({
                "product": product,
                "code": c.get("code", ""),
                "contract_month": c.get("contract_month", ""),
                "first_notice": fnd.isoformat(),
                "roll_date": roll.isoformat(),
                "last_trade": (_parse_cme_date(c.get("last_trade", "")) or date.min).isoformat()
                if _parse_cme_date(c.get("last_trade", "")) else "",
            })
    rows.sort(key=lambda r: (r["product"], r["roll_date"], r["code"]))
    return rows


def next_roll(rows: list[dict], product: str, as_of: date) -> Optional[dict]:
    """Earliest roll for `product` on or after `as_of`."""
    cands = [r for r in rows if r["product"] == product and r["roll_date"] >= as_of.isoformat()]
    return cands[0] if cands else None


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the futures roll calendar")
    ap.add_argument("--date", default="", help="as-of date YYYY-MM-DD")
    ap.add_argument("--out", default="", help="write JSON here")
    args = ap.parse_args()
    rows = build_roll_calendar()
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"source": "CME product calendars (browser, keyless)",
                       "rule": "roll_date = FND - 5 business days",
                       "contracts": rows}, f, indent=1)
    as_of = datetime.strptime(args.date, "%Y-%m-%d").date() if args.date else date.today()
    for product in sorted({r["product"] for r in rows}):
        nr = next_roll(rows, product, as_of)
        print(product, "next roll:", nr["roll_date"] if nr else None, "code:", nr["code"] if nr else None)
    print("rows:", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
