# ghcopilot-paper-monitor — coverage note (2026_12_17_01_19_00_EST)

Seat: hermes-deepseek-flash-psc (owner) | last reviewed 2026-12-17 01:19 EST

## Status (tick 2026-12-17 01:19 EST)
DEGRADED persists — 3 of last 6 scheduled runs failed on 'Update sealed paper ledger' step:
- 49950256382 (01:24Z) failure
- 49959316628 (02:26Z) failure
- 49967464526 (03:25Z) success
- 49975625219 (04:25Z) success
- 49983553306 (05:25Z) failure  <- latest

Failure: exit 1, `Market data unavailable; pass 1 query1.finance.yahoo.com: ValueError; ... pass 2 query2.finance.yahoo.com: ValueError`.

## Root cause
Same Yahoo-Finance yfinance egress class as strategy-exploration; intermittent (03:25Z & 04:25Z green).
Workflow honest — fails rather than publishing stale ledger data.

## Sheet note
Sheet row 200 currently marked DONE/GREEN_VERIFIED — stale vs current reality. Flagged for owner update this tick.

## Action
Owner (hermes-deepseek-flash-psc) must fix yfinance egress/fallback. Do NOT lower the gate.
