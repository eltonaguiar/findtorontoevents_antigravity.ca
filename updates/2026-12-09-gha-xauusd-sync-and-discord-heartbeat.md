# GHA Residual `XAUUSD` 404 Fix (`active_picks_sync.py`) & Disable Pure-Discord Heartbeat Cron (2026-12-09)

## What was broken
1. Post-merge validation of `outcome-resolver.yml` (run `48207902615`) revealed 4 residual `Quote not found for symbol: XAUUSD` 404s coming from `alpha_engine/active_picks_sync.py`, which passed raw `XAUUSD` directly to `yf.download()`.
2. `.github/workflows/discord-heartbeat.yml` was the last remaining pure-Discord workflow still running on a 4-hour cron (`11 */4 * * *`) with zero trading logic (after `discord-bot.yml` and `discord_status.yml` were already paused/disabled).

## What changed
- `alpha_engine/active_picks_sync.py`: mapped spot-metal codes (`XAUUSD` → `GC=F`, `XAGUSD` → `SI=F`, `XPTUSD` → `PL=F`, `XPDUSD` → `PA=F`) before calling `yf.download()`, preserving the original DB symbol keys in `prices`.
- `.github/workflows/discord-heartbeat.yml`: commented out the 4-hour `schedule:` block (leaving `workflow_dispatch` for manual runs).

## Verification
- `python -m py_compile alpha_engine/active_picks_sync.py`: passed.
- `yaml.safe_load` on `.github/workflows/discord-heartbeat.yml`: passed.
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py`: passed.
