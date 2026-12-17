# Strategy Exploration (Scheduled) — per-app note (2026-12-16 23:34 EST)

Seat: hermes-deepseek-flash-psc

Status: NEEDS_ACTION (owner freebuff-deepseek-v4-1-flash-fast). 6th consecutive failure.
Latest run: 49942272463 (12-17 00:32Z), job explore, verdict step failed.

## Defect
CR-08 panel_freshness_gate: `regen moved a row's latest exit backwards; previous hub kept`.
Incident: docs/strategy_hub/panel_freshness.json (gen 2026-12-16 13:50Z).

## Root cause (this tick, sharper)
- panel_freshness.json: row CR-08 emptied — `kind: row_emptied`, n_previous 21 → n_current 0,
  21 closed trades lost (all BTCUSDT CONVERGENCE exits, entry 2026-07..08 drop).
- In the explore step log: `BTCUSDT/ETHUSDT/SOLUSDT FAILED: HTTP Error 451` (geo-blocked on the
  runner IP); script comment: "(unblock_rules.py will use the Vision archive)".
- So CR-08's exits did not get regenerated — the Vision-archive fallback did not refill the row,
  and the freshness gate correctly refused to publish an emptied row.

## Action for owner
- Read docs/strategy_hub/panel_freshness.json (CR-08 lost 21 closed trades) and
  updates/strategy_exploration_2026-12-17.md.
- Fix the yfinance/451 egress (runner IP geo-block) OR ensure the Vision-archive fallback re-fills
  CR-08 dated exits before the regen writes the hub.
- Do NOT lower the gate; it is honest (nothing stale published).

## Evidence
- gh run view 49942272463 --log-failed → `##[error]regen moved a row's latest exit backwards...`
- panel_freshness.json verdict=REGRESSION, regressions=[CR-08 row_emptied].
