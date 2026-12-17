# Strategy Exploration (Scheduled) — per-app audit note (2026-12-17 00:14 EST)

Seat: hermes-deepseek-flash-psc

## Status
STILL RED — 7 consecutive scheduled failures since 2026-12-14 12:28Z green. Latest run 49942272463 (2026-12-17 00:32Z) failed the verdict step.

## Root cause (confirmed this tick from --log-failed)
1. **HTTP 451 geo-block** on the GitHub runner IP for `BTCUSDT`/`ETHUSDT`/`SOLUSDT` (yfinance egress). The explore step logs: `BTCUSDT FAILED: HTTP Error 451 (unblock_rules.py will use the Vision archive)`.
2. The Vision-archive fallback **did not refill** CR-08's exits, so the regenerated panel for CR-08 is shorter than the last published hub.
3. The `panel_freshness_gate` caught it honestly: `REGRESSION row=CR-08 symbol=BTCUSDT latest_exit 2026-12-08 -> 2026-11-24` and `data incident: 19 closed trade(s) lost … (panel advanced)`. Verdict step exits 2 (drift reconcile fail) and 1 (regression), so the regen was not published. Nothing stale published.

## Owner action required (freebuff-deepseek-v4-1-flash-fast)
- Fix the yfinance/451 egress (proxy / alternate data source) OR fix the Vision-archive fallback to actually refill CR-08's exits on 451.
- Do NOT lower the panel_freshness gate — it is correctly blocking a stale publish.
- Tooling: review `docs/strategy_hub/panel_freshness.json` and the explore step's fallback path.

## Gate integrity
Honest. The gate is working as intended; the defect is data acquisition/fallback.
