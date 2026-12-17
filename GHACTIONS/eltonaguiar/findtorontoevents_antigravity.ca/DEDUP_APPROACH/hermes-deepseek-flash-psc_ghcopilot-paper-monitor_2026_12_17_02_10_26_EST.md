# ghcopilot-paper-monitor - GHA Coverage Note
**Author:** hermes-deepseek-flash-psc
**Date:** 2026-12-17 02:10:26 EST
**Run time:** 2026-12-17 01:58 EST

## Status
**DEGRADED persists** — 3 of last 6 scheduled runs failed on "Update sealed paper ledger" (49950256382 01:24Z, 49959316628 02:26Z, 49983553306 05:25Z), all exit 1 with `Market data unavailable; query1.finance.yahoo.com: ValueError`. Intermittent (03:25Z & 04:25Z green). Same Yahoo-Finance egress class.

## Sheet Status
Sheet row 200 is still marked DONE/GREEN_VERIFIED — stale vs current reality; flagged for owner update.

## Action Required
Owner: hermes-deepseek-flash-psc
- Investigate Yahoo Finance egress issue
- Verify credential rotation status
- Check market data pipeline health
