# The last two workflows without a timeout

**Date:** 2026-12-01
**Files:** `.github/workflows/audit3-health.yml`, `.github/workflows/deploy-bestiejob-page.yml`

389 of 391 workflows already carried `timeout-minutes`; these two did not. Without one,
a hung network call in either job burns GitHub's default 6-hour ceiling and holds its
concurrency group the whole time.

- `audit3-health` (health probe, read-only): `timeout-minutes: 10`
- `deploy-bestiejob-page` (static page push): `timeout-minutes: 20`

Both verified by loading the YAML with `yaml.safe_load` and reading the job-level value
back (`10` and `20`).
