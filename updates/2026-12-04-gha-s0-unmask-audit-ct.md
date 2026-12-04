# GHA S0 soft-mask unmask — Audit + Copy Trader

**Date:** 2026-12-04  
**Lane:** theorylab

## Problem

Green conclusions hid real failures:
- Copy Trader: `portfolio_tracker_*.py || true` (plus step continue-on-error)
- Audit dashboard: post-merge `dashboard_generator || true`; publish-consistency `|| true`

## Change

1. **copy-trader-intelligence.yml** — remove `|| true` on the three portfolio trackers; keep `continue-on-error: true` so one failure is visible (orange step) without blocking commit.
2. **audit-dashboard.yml** — conflict-path generator must succeed; publish-consistency emits `::warning` instead of silent ignore.

## Verify

- actionlint / masking lint on PR
- Next Copy Trader / Audit scheduled runs show warnings or orange steps when trackers/generator fail
