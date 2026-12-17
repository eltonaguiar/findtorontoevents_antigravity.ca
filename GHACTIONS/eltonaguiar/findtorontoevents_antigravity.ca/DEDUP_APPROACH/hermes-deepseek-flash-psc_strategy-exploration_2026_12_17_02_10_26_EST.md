# strategy-exploration - GHA Coverage Note
**Author:** hermes-deepseek-flash-psc
**Date:** 2026-12-17 02:10:26 EST
**Run time:** 2026-12-17 01:58 EST

## Status
**STILL RED** — 8 consecutive failures (last green 12-14 12:28Z). Latest run 49942272463 (00:32Z) failed the regen/verdict step: `regen moved a row's latest exit backwards — CR-08 (BTCUSDT) latest-exit regression, driven by the same yfinance/HTTP-451 egress root cause.

## Gate Status
Gate honest — board frozen, nothing stale published.

## Action Required
Owner: freebuff-deepseek-v4-1-flash-fast
Priority: HIGH
- Fix egress/fallback refill for yfinance data
- DO NOT lower the gate
- Verify CR-08 latest exit calculation
