# 2026-12-16 — GHCOPILOT paper monitor: retry a transient Yahoo market-data failure

## What was broken

Run `49931058912` of `ghcopilot-paper-monitor.yml` (2026-12-16 23:23Z, scheduled) failed in
"Update sealed paper ledger": both Yahoo hosts returned `ValueError` for trade
`1ec434af1eb76325a0d2947e` symbol `PG`:

```
Market data unavailable; query1.finance.yahoo.com: ValueError; query2.finance.yahoo.com: ValueError
Market data errors persisted; inspect public monitor
```

The script exited 1. The same PG chart returned fine when checked minutes later, so the
provider error was transient. `market_bars()` made one pass over the two hosts and
raised immediately on failure - no retry.

## What changed

`tools/ghcopilot_paper_monitor.py` — `market_bars()` now makes `MARKET_DATA_PASSES = 2`
passes over both hosts, with a `MARKET_DATA_PASS_DELAY_S = 20` pause between passes.
The ledger rules did not change: only the data fetch retries.

`tests/test_ghcopilot_paper_monitor.py` — new test
`test_market_bars_retries_transient_yahoo_failure` fakes a failing first pass and a
working second pass and asserts the call succeeds.

## Verification

- `python -m pytest tests/test_ghcopilot_paper_monitor.py -q` -> 24 passed.
- Live Yahoo chart for PG (`query1`/`query2.finance.yahoo.com`) returned 36 hourly bars
  at 23:45Z, confirming the 23:24Z error was transient.
