# GHA Cache Hygiene: Fix `mirror-site.yml` `github.run_id` Cache Churn (2026-12-09)

## What was broken / wasteful
Live GitHub Actions cache inspection (`10.59 GB` across 39 entries — pinned at the 10 GB LRU eviction ceiling) revealed `.github/workflows/mirror-site.yml` still used `key: site-mirror-${{ github.run_id }}`, writing a brand-new **538.8 MB** cache entry on every 6-hourly run (~15 GB/week of guaranteed cache churn that evicted `main`'s real pip caches).

## What changed
- `.github/workflows/mirror-site.yml`: switched `site-mirror-${{ github.run_id }}` to an ISO-week bucket (`site-mirror-${{ steps.mirror-week.outputs.week }}`, keeping `restore-keys: site-mirror-`), reducing cache writes from 28/week to 1/week (~14.5 GB/week less cache churn).

## Verification
- `yaml.safe_load` on `.github/workflows/mirror-site.yml`: passed.
- `python tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json --verify`: passed.
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py`: passed.
