# CME futures roll/termination calendar audit - #2395

Date: 2026-12-16. Paper/research only, no capital, no keys.

- Rule-derived calendar: `tools/futures_roll_calendar.py`
- CME snapshot: `data/cme_calendar/cme_calendar_2026-12-16.json`
- Audit test: `tests/test_cme_calendar_holiday_audit.py`

## Contracts checked

153 snapshot contracts across the four roots the rule module implements:
CL 92, GC 35, ES 22, ZN 4. The snapshot also carries NG 92 and ZC 18, which
have no rule implementation yet, so they are out of scope here. ZN rows use
CME clearing-style codes in the snapshot (`21Z26`); the test maps them to
Globex (`ZNZ26`). ES is cash-settled (no first notice), so only its last
trade is checked.

## Mismatches found (rule vs CME, before the fix)

32 date fields on 20 of the 153 contracts did not match the CME snapshot:

| Root | Contracts | Fields | Example |
|---|---|---|---|
| CL | 11 | 22 | CLZ27 last trade rule 2027-11-22 vs CME 2027-11-19 |
| GC | 4 | 4 | GCK28 last trade rule 2028-05-29 vs CME 2028-05-26 |
| ES | 1 | 1 | ESM27 last trade rule 2027-06-18 vs CME 2027-06-17 |
| ZN | 4 | 5 | ZNH27 last trade rule 2027-03-23 vs CME 2027-03-19 |

CLF27 was already correct and is now pinned: since 2026-12-25 is Christmas,
the rule anchors on 2026-12-24 and counts 3 business days back to
2026-12-21. The naive count from the 25th is 2026-12-22; the audit asserts
both so the holiday logic cannot silently regress.

## Root causes

1. `CME_HOLIDAYS` was a static 2015-2026 list while the snapshot runs to 2034.
   Missing observed holidays after 2026 (Thanksgiving, Christmas, Memorial,
   New Year) explain the CL/GC drift.
2. ES/NQ used the third Friday blindly. When that Friday is an exchange
   holiday (Juneteenth observed on 2027-06-18), CME moves last trade to the
   prior business day.
3. ZN/ZB counted the last business day as one of the seven (7th-last)
   instead of seven business days before it (8th-last), and CBOT rate
   futures also close on Good Friday (2027-03-26), which is not a federal
   holiday.

## Fix (minimal, in `tools/futures_roll_calendar.py`)

- `us_federal_holidays(year)` computes CME-observed federal holidays beyond
  the static list (New Year is not shifted into the prior year, matching the
  static list); `is_business_day` now checks both.
- `es_nq_row` steps back to the prior business day when the third Friday is
  a holiday.
- `zn_zb_row` uses the 8th-last business day and excludes Good Friday via
  `good_friday(year)`.
- `tests/test_futures_roll_calendar_cme.py`: the ZNH27 expectation moves from
  the stale 2027-03-23 to the CME value 2027-03-19.

After the fix all 153 contracts match on last trade and (where published)
first notice. Generated roll artifacts under `data/cme_calendar` were not
regenerated in this change.

## Gates

Gate 1 (contract-level roll calendar) is now pinned to the CME snapshot for
every contract the rule module supports. This does not unblock Gates 2-4:
they need per-contract price history for overlap bars, back-adjustment and
continuous-series completeness, and per-contract 2015-2026 settlement prices
remain a separate data blocker with no keyless source.

## Dependencies

`pandas_market_calendars` and `exchange_calendars` are not repo dependencies
(not in requirements*.txt, not installed), so none were added; the holiday
logic uses the standard library only.

## Verification

`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_cme_calendar_holiday_audit.py -q`

-> 421 passed, 44 skipped (the 22 ES contracts have no first notice, skipped
in the first-notice and roll checks). Plugin autoload is disabled because the
local seleniumbase pytest plugin conflicts with another plugin on `--browser`
(pre-existing environment issue, unrelated to this change).
