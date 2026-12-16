# Futures roll data: 2015-2027 calendar + contract metadata - #2395 (2026-12-16)  
 
Extends the rule-derived roll calendar to the coverage window the issue asks for (2015-01-01 through 2026-12-31, with 2027 expiries that roll during 2026) and records the static contract metadata. 
 
## Artifacts 
 
- data/cme_calendar/futures_roll_calendar_2015_2027.csv / .json - 572 rows, 7 roots (ES, NQ, CL, GC, ZN, 6E, ZB), columns root,contract_symbol,expiry,fnd,roll_date,rule,source. 
- data/cme_calendar/contract_metadata.json - multiplier, tick size/value, exchange, Globex vs clearing code (ZN=TY, ZB=US), settlement type per root. 
 
Regenerate: `python tools/futures_roll_calendar.py --start-year 2015 --end-year 2027 --out-csv data/cme_calendar/futures_roll_calendar_2015_2027.csv --out-json data/cme_calendar/futures_roll_calendar_2015_2027.json` 
 
## Still blocked (owner decision) 
 
Per-contract historical OHLCV/settlement/open-interest has no keyless source. It needs a paid feed (Databento GLBX.MDP3, CME DataMine, Polygon-Massive) or a narrowed window where older observations are explicitly marked DATA_UNAVAILABLE. The calendar rows here are rule-derived and must be verified against official CME calendars before production use. 
