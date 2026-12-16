# #2395 — CME contract calendar for ES + ZC, roll calendar builder (2026-12-16)

Paper only, no capital. No key used.

## What was added

- `data/cme_calendar/cme_calendar_2026-12-16.json`: CME product-calendar rows
  extracted in-browser (keyless) from the public CME calendar pages.
  Products now: CL 92, NG 92, GC 35, ZN 4 (earlier round) + **ES 22 and ZC 18**
  (this round, pages reopened with the correct URLs after the earlier
  rate-limit block). ES rows are cash-settled: `first_notice` is empty (`--` on
  the page). The 22 ES rows still give `last_trade` / `settlement`.
- `data/cme_calendar/extract_browser.py`: the in-browser page reader used to
  pull the table text.
- `tools/futures_roll_calendar.py`: builds one row per contract with an FND:
  `product, code, contract_month, first_notice, roll_date, last_trade`.
  Rule (Gate 1): `roll_date = FND - 5 business days` (Sat/Sun skipped; no CME
  holiday calendar in the source). CLI prints the next roll per product.
- `tests/test_futures_roll_calendar.py`: 4 offline tests, incl. the assertion
  `roll_date == bdays_before(FND, 5)` for every row of the repo calendar file.

## Verified

- `python -m pytest tests/test_futures_roll_calendar.py` (plugin autoload off):
  **4 passed**.
- `python tools/futures_roll_calendar.py --date 2026-12-16`: 241 rows across
  CL, NG, GC, ZN, ZC. Next rolls: CL 2026-12-16 (CLF27), NG 2026-12-23 (NGF27),
  GC 2026-12-24 (GCF27), ZC 2027-02-19 (CH27), ZN 2027-02-19 (21H27).
  ES has no FND (cash-settled), so it has no roll row; its last-trade dates are
  in the JSON.

## Still open for #2395

- 6E and ZB calendars not extracted yet.
- Multi-year contract history (Polygon `futures/v1/contracts` starts
  2024-12-17; `futures/v1/aggs/<CONTRACT>` gives bars for single contracts).
- Per-contract open interest bulk.
- CME holiday calendar: a roll date that lands on a US holiday is not adjusted.
