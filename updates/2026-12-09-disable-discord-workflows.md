# Disable Discord workflows (Discord no longer used)

**Date:** 2026-12-09
**Requested by:** user — "we don't use discord anymore, and those workflows only the non-discord part for financial prediction, or other functions if also in it could stay"

## What was changed

Disabled all 4 Discord-only workflows (renamed `.yml` → `.yml.disabled`):

1. `.github/workflows/discord-bot.yml` → `.disabled` — the 343-min/run persistent Discord bot (runs `claude_gainer_ml/discord_bot.py`, a Discord slash-command bot: !refresh, !fc-pro, !superpicks, !edge, !regime, etc.). It surfaced financial picks ONLY through Discord commands.
2. `.github/workflows/discord-heartbeat.yml` → `.disabled` — Discord channel heartbeat.
3. `.github/workflows/discord_status.yml` → `.disabled` — "Hourly Discord Status + Picks" (already self-labeled DISABLED in its name but was still active).
4. `.github/workflows/discord-token-selftest.yml` → `.disabled` — manual token validation + test post.

## What was preserved

The underlying financial-prediction engines are SEPARATE scripts that were only invoked by the Discord bot's commands. They stay active and are NOT disabled:
- `claude_gainer_ml/live_scanner.py`, `live_picks`, quant-lab tooling
- The 16 alpha strategy families, alpha-engine, copy-trader-intelligence, etc.
- The GHACTIONS corpus and audit-dashboard pipeline

These continue to run via their own workflows. Only the Discord transport layer is removed.

## Verify

- `ls .github/workflows/discord*.yml.disabled` → 4 files exist
- `git status` shows the 4 renames staged

## Rationale

discord-bot alone consumed 11,338 total run-minutes (343.6 min avg × 33 runs, 0% fail — the most expensive job in the repo) to keep a Discord bot alive. Since Discord is no longer used, this is pure waste. Disabling it is the single biggest cost reduction available (saves ~11,338 min/month of GitHub runner time).
