# GHA Money-Ready Push Contention & WSL Runner Guard Fixes (2026-12-08)

## What was broken
1. `.github/workflows/money-ready-snapshot.yml` (run `48159745867`) failed after 6m 40s with `Rebase failed or timed out, trying merge strategy...` under a 10-minute job timeout while contending with other writers on `main`.
2. `.github/workflows/wsl-runner-manager.yml` (`manage-runner` job, run `48159751220`) failed in 5s on GitHub-hosted `windows-latest` runners because it called `wsl -l -v` without checking whether WSL or a Linux distro is installed (unlike `check-status` in the same file).

## What changed
- `.github/workflows/money-ready-snapshot.yml`: enabled `SAFE_COMMIT_INDEX_ONLY=1`, `MAX_TOTAL_SECONDS=720`, and `SAFE_COMMIT_INITIAL_JITTER_MAX=20` on the commit step, and raised `timeout-minutes` from 10 to 15.
- `.github/workflows/wsl-runner-manager.yml`: added a WSL / distro existence guard to `manage-runner` matching `check-status` so hosted `windows-latest` runs emit a warning and exit 0 cleanly instead of failing.

## Verification
- Both workflow YAML files validated with `yaml.safe_load`.
- `gha-summary-report.yml`, `discord-bot.yml`, and the 6 other scheduled writers were audited and confirmed already clean (`cancel-in-progress: false`) on `origin/main`.
