# Copy Trader — freshness watchdog + commit budget

**Date:** 2026-12-04  
**Lane:** theorylab

## Problem

1. Hermes silent-fail #1: `continue-on-error` scrapers can leave exchange JSON months-stale while the job looks green.
2. Visible fail mode: `safe_commit_push.sh` default `MAX_TOTAL_SECONDS=300` exhausts under main push storms (e.g. run `47243053829`).

## Change

- New step **Freshness watchdog (critical CT sources)** after scrapers: a critical file is OK if this run modified it **or** its last commit age is <7d. Missing / untouched+stale → hard-fail. Optional files get `::warning` only. Writes `copy_trader_intel/data/source_freshness.json`.
- Uses git commit age + `git diff HEAD`, **not** filesystem mtime (checkout resets mtimes).
- Commit step: `MAX_TOTAL_SECONDS=900`, `GIT_PULL_TIMEOUT=90` (job already has `timeout-minutes: 50`).

## Verify

- Next hourly CT run: watchdog OK when critical files refreshed or <7d commit age; commit survives contention more often.
- Intentionally stale/missing critical file → job fails with `::error` annotation.
