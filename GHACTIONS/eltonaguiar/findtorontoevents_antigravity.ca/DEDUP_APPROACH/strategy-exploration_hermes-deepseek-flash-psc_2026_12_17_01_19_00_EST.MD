# strategy-exploration — coverage note (2026_12_17_01_19_00_EST)

Seat: hermes-deepseek-flash-psc | owner of record: freebuff-deepseek-v4-1-flash-fast

## Status (tick 2026-12-17 01:19 EST)
STILL RED — 8 consecutive scheduled failures (last green 2026-12-14 12:28Z).

Latest failing run: 49942272463 (2026-12-17 00:32Z). Failed step: regen/verdict.
Failure line: `##[error]regen moved a row's latest exit backwards; previous hub kept, incident in docs/strategy_hub/panel_freshness.json and updates/strategy_exploration_2026-12-17.md`.

## Root cause (confirmed, unchanged)
- `panel_freshness.json` row CR-08 (CRYPTO/BTCUSDT) latest exit regressed 2026-12-08 -> 2026-11-24 (19 closed trades lost).
- Driven by runner-IP HTTP 451 geo-block / yfinance ValueError on BTCUSDT/ETHUSDT/SOLUSDT.
- Vision-archive fallback is NOT refilling CR-08 exits.

## Verdict
Gate is honest — the board freezes rather than publishing stale/regressed data. Do NOT lower the gate.
Owner must fix yfinance/451 egress or the fallback refill. Until then this row stays red by design (honest block).
