# 20 FTP deploys had no socket timeout — bound every one

**Date:** 2026-12-10

## Context

Three separate FTP deploys failed inside three hours on 2026-12-10:

| run | workflow | failure |
|---|---|---|
| 48491941320 (07:00Z) | incubator-pipeline | `TimeoutError: [Errno 110] Connection timed out` |
| — (05:10Z) | deploy-battleground-ftp | `timed out` ×3 then recovered on retry |
| — (04:23Z) | audit-dashboard | stalled, 98-minute job, payload retry failed |

`incubator-pipeline` got a timeout + retry (PR #1923). A sweep of the rest of the fleet found
**23 `ftplib.FTP(host)` call sites with no `timeout=`** across 9 workflow files.

## Why it matters

`ftplib.FTP(host)` without `timeout` falls back to the OS default, so a stalled shared host blocks the
step until the runner's own limit — the audit-dashboard job burned 98 minutes that way. `fix-ghost-cards.yml`
was worse: six bare connects each wrapped in `except Exception: print(...)`, so a stall produced neither a
fast failure nor a useful error.

## Change

Added `timeout=30` to every bare connect in the eight **active** files (20 sites). Deliberately minimal —
the parameter bounds the hang without touching control flow or retry semantics:

| file | sites |
|---|---|
| backtest-and-deploy.yml | 2 |
| deploy-fc-api-hotfix.yml | 2 |
| deploy-fc-frontend.yml | 2 |
| deploy-friendtracker.yml | 4 |
| deploy-fte-index.yml | 1 |
| deploy-movieshows3-hotfix.yml | 2 |
| fix-ghost-cards.yml | 6 |
| send-accountability-reminders.yml | 1 |

`.github/workflows/disabled/torontoevent-backtest-and-deploy-ROOCODE.yml.disabled` (3 sites) is left
alone — it is not loaded by Actions.

## Verification

- All 8 files parse as YAML.
- Every embedded Python body compiles: 12 `<<'PYEOF'`-style heredocs, plus 8 `python3 -c "…"` inline
  bodies (deploy-movieshows3-hotfix 2, fix-ghost-cards 6), plus deploy-fte-index's 3 `<<'PY'` heredocs.
- Re-grep for `ftplib.FTP(` with no `timeout` across these files: **zero remaining**.

Retry-with-backoff, as added to incubator-pipeline in #1923, remains the better long-term shape; this
change removes the unbounded-hang failure mode everywhere in one pass.
