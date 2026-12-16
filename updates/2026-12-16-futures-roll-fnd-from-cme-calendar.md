# 2026-12-16 — futures roll calendar: FND/expiry rules aligned to CME calendar (#2395)

## What was broken

PR #2418 merged the rule-derived roll calendar, but its FND/expiry rules did not
match the CME product-calendar extract (`data/cme_calendar/cme_calendar_2026-12-16.json`):

- CL: FND was `last_trade + 1 BD`; CME says `last_trade + 2 BD` (CLF27: last trade
  2026-12-21, first notice 2026-12-23). CL last trade also ignored the holiday
  rule when the 25th is a non-business day.
- GC: FND was the first BD of the delivery month; CME says the last BD of the
  month before delivery (GCZ26: 2026-11-30; GCF27: 2026-12-31). Last trade was
  `last BD - 2 BD`; CME says the 3rd-last BD (GCZ26: 2026-12-29).
- ZN/ZB: FND was the first BD of the delivery month; CME says the last BD of the
  month before delivery (21H27: 2027-02-26).
- Default `--end-year` was 2026, so 2027 contracts that roll in 2026 (CLF27,
  GCF27) were missing.

## What changed

`tools/futures_roll_calendar.py`

- `cl_row`: last trade = 3 BD before the 25th of the prior month (if the 25th is
  not a business day, 3 BD before the last BD before the 25th); FND = last trade
  + 2 BD; roll = FND - 5 BD.
- `gc_row`: FND = last BD of the prior month; last trade = 3rd-last BD of the
  delivery month; roll = FND - 5 BD.
- `zn_zb_row`: FND = last BD of the prior month; last trade = 7 BD before the
  last BD of the delivery month; roll = FND - 5 BD.
- Default `--end-year` is 2028 (covers 2027/2028 contracts that roll in 2026/2027).
- Added `prev_month`, `kth_last_business_day`, `cl_last_trade`.

`tests/test_futures_roll_calendar.py`: GC FND assertion updated to the prior-month
last BD.

`tests/test_futures_roll_calendar_cme.py` (new): pins CLF27/CLG27, GCZ26/GCF27,
ZNH27/ZNZ26 and ESZ26 to the CME extract values.

## How it was verified

- `python -m py_compile tools/futures_roll_calendar.py` — OK.
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_futures_roll_calendar.py tests/test_futures_roll_calendar_cme.py -q` — 16 passed.
- Checked generated rows against the CME extract: CLF27 (LT 2026-12-21, FND
  2026-12-23), CLG27 (2027-01-20 / 2027-01-22), GCZ26 (2026-12-29 / 2026-11-30),
  GCF27 (2027-01-27 / 2026-12-31), ZNH27 (2027-03-19 / 2027-02-26), ZNZ26
  (2026-12-21 / 2026-11-30), ESZ26 (2026-12-18, no FND).
- Not regenerated: `data/futures/roll_calendar_rule_derived.csv/json` (528 rows,
  2015-2026) is a generated file; run
  `python tools/futures_roll_calendar.py --end-year 2028` to refresh it.
- Not verified against CME for 6E/NQ/ZB (not in the extract); those rules are
  unchanged.
