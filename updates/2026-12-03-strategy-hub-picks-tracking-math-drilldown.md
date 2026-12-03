# Strategy hub: picks tracking (open/closed, UTC+ET), per-symbol math, JS fix

Date: 2026-12-03
Branch: `feature/strategy-hub-on-main` (commits `9b5df9254e66` and the follow-up)
Files: `tools/strategy_hub.py`, `docs/strategy_hub/{strategies.html,strategies_hub.json,trade_log.csv,submissions/buffy.json}`

## What was broken

1. **The drilldown script did not run at all.** The trades footnote was built with
   `the row\'s closed trades` inside a single-quoted JS string. Python's non-raw literal
   collapsed the escape, so the generated HTML contained `row's` and the browser reported
   `Uncaught SyntaxError: Unexpected identifier 's'` at the drilldown block. Every click
   on a row was dead, which is why the page could not be audited interactively.
2. **No clock, and no open/closed view.** Closed trades existed only as an ISO string in
   the JSON; the page showed no entry/exit time, no ET conversion, no distinction between
   an open pick and a closed one, and no export a reviewer could open in a spreadsheet.
3. **Duplicate rows.** `seed_self()` starts from the previous `submissions/buffy.json`
   when the theory registry is absent, then appends `lab_rows()` again. `LAB-EQUITY-SPY200`
   and `LAB-BOND-TLT200` had accumulated 8 copies each in the payload (164 rows, 150 unique).

## What changed

- `_stamp()` renders any timestamp as UTC **and** `America/New_York` with the zone
  abbreviation (`04:00 UTC` prints as `23:00 EST` the previous day), so the clock is
  unambiguous for audit.
- `_trade_row()` / `trade_records()` normalise every closed trade with `trade_id`
  (`agent:row:index`), symbol, side, entry/exit UTC+ET, hold days, gross/net %, cost,
  exit reason, tier and TP/SL when the source recorded them.
- The page now has an **OPEN picks** table (symbol, side, entry px, entry UTC/ET, TP, SL,
  expiry, agent/row — 0 rows today, stated as fact) above a **LATEST CLOSED** table
  (newest exit first, entry and exit in both clocks, hold, net %, agent/row) and a link
  to `trade_log.csv` (6,608 rows, same columns).
- The drilldown shows the last five trades with both clocks plus a per-symbol breakdown
  (n, mean %, t, win %, median hold, L/S, first/last date) and a plain-language
  "what the % is" line: net % per closed trade, not hourly, not annualised.
- A glossary line above the table defines n, mean, t, PF, window.
- `seed_self()` and `ingest()` dedupe by id; ingest keeps the copy with the most trades
  and records the repair in `dedupe_notes` (a note, not a validation error).
- Inline favicon added so the page stops 404-ing on `/favicon.ico`.

## Verification

- `python3 -c "import py_compile; py_compile.compile('tools/strategy_hub.py', doraise=True)"` — OK
- `node --check` on the extracted `<script>` — **JS OK** (this is the check that would
  have caught the apostrophe)
- `python3 tools/strategy_hub.py --check` — `150 strategies, 5 agents, 0 errors`
- Payload: `open_picks: 0`, `closed_trade_count: 6608`, duplicate ids `{}`
- `trade_log.csv` — 6,599 data rows + header, e.g.
  `buffy:LAB-MEMECOIN-oversold_rsi:0,...,2026-12-03 16:47,2026-12-03 11:47 EST,...`
- Page over HTTP: 537 KB, contains the OPEN/LATEST CLOSED tables, the metric glossary and
  the drilldown ET columns.

## Known limits

- Daily-bar sources only carry a date, so they print `00:00 UTC`; the page counts these
  (most of the book) instead of implying intraday precision. Per-minute tracking needs
  intraday sources.
- 1,065 closed trades exited by bracket (645 TARGET / 420 STOP) with no level recorded;
  TP/SL can only be collected forward, not reconstructed.
- `+39.1% compounded / +34.9% annualised` on HERMES-02 treats each trade as sequential
  full-capital; positions in different pairs overlap, so it is not a portfolio return.
