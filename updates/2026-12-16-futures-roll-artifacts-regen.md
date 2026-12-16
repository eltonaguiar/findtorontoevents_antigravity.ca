# 2026-12-16 - Regenerate futures roll-calendar artifacts after #2424

## What was out of date
CME-aligned FND/expiry rules landed in #2424, but the committed roll-calendar
CSV/JSON artifacts still carried the pre-correction rules. The reviewer on #2395
also asked to (a) verify 2027-expiry contracts rolling during 2026 and
(b) normalize the ZN/ZB exchange contract codes.

## What was done
`python tools/futures_roll_calendar.py --start-year 2026 --end-year 2027`
regenerated 88 rows across all 7 roots (ES, NQ, CL, GC, ZN, 6E, ZB):
`data/cme_calendar/futures_roll_calendar_2026_2027.csv` / `.json`.

- 2027 expiries: every root now lists both its 2026 and 2027 contracts
  (e.g. ES: ESH26 ESM26 ESU26 ESZ26 + ESH27 ESM27 ESU27 ESZ27), so a contract
  expiring in 2027 that rolls during 2026 is included.
- Roll rules stay per-product: delivered contracts roll 5 business days before
  FND; the FND itself follows CME's calendar (last business day of the month
  before delivery for ZN/ZB/GC, etc.); cash-settled ES/NQ have no FND and roll
  before last trade.
- ZN/ZB contract codes: the calendar uses **Globex** product codes (`ZN`, `ZB`),
  which are what market-data vendors and the repo's continuous proxies use.
  CME clearing codes are `TY` (10-Year T-Note) and `US` (30-Year T-Bond); the
  mapping is `ZN = TY`, `ZB = US`. The tool emits Globex codes only; a consumer
  that keys on clearing codes must map them.

## Tests
`python -m pytest tests/test_futures_roll_calendar.py tests/test_futures_roll_calendar_cme.py -q`
-> 16 passed.

## Still owner-blocked (unchanged)
Per-contract historical OHLCV/settlement/open-interest has no keyless source;
the 2015-2026 study needs a paid feed (Databento GLBX.MDP3, CME DataMine,
Polygon-Massive) or a narrowed window with older observations marked
`DATA_UNAVAILABLE`.
