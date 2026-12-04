# Picks NOW Refresh — commit contention harden

**Date:** 2026-12-04  
**Lane:** theorylab

## Problem

`picks-now-refresh.yml` was still on a hand-rolled plumbing commit loop (5 retries, no jitter / wall budget) plus `cancel-in-progress: true`. Under main push storms that pattern silently lost races while helper steps used bare `|| echo` (S0 soft-green masks). Context: `safe_commit_push.sh` now has jitter + 8 retries + 360s default (#1400); CT raised commit budget to 900s (#1394).

## Change

- Concurrency: `auto-commit-main-${{ github.workflow }}` with `cancel-in-progress: false` (writers must finish).
- Commit step: route through `.github/scripts/safe_commit_push.sh` for `picks_now.json` (+ model file when present); `MAX_TOTAL_SECONDS=480`.
- Keep `if: always()` + `continue-on-error: true` so FTP still ships when push loses; annotate push miss with `::warning`.
- Soft helper fails (`sym_dir` / `genome_sync` / `ohlcv` / `resolve`) → `::warning` instead of bare echo.
- `permissions.contents: write` unchanged (already correct).

## Verify

- Next scheduled/manual Picks NOW Refresh: commit step uses safe_commit_push annotations; no cancel mid-retry from an overlapping dispatch.
- Push exhaustion → yellow `::warning` annotation (not silent green), FTP still deploys.
