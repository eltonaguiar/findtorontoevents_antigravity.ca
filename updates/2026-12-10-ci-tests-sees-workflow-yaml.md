# CI Tests could not see workflow YAML — so workflow invariants only failed after merge

**Date:** 2026-12-10

## Why this exists

PR #1853 changed only `.github/workflows/**`. It got **0 runs and 0 checks**, so I merged it on
static analysis. The regression it introduced (`fetch-depth: 1` where
`tests/test_ueps_workflow_yaml.py` requires `0`) surfaced minutes later as `CI Tests` failing on
main.

The cause is in `ci-tests.yml`'s path filters. Both `push` and `pull_request` list Python dirs,
`tests/**`, `tools/**/*.py`, dashboard pages and `.github/scripts/**` — but the only workflow file
matched is `'.github/workflows/ci-tests.yml'` itself. A change to **any other** workflow YAML
triggers nothing, even though this suite contains tests that police workflow files
(`test_ueps_workflow_yaml.py`, the `gha_quality_framework` tests, the action-pin floor, …).

## Change

Add to the **`pull_request`** paths only:

```yaml
      - '.github/workflows/**'
```

**Why PR-only.** The path filters exist because this is a storm-commit repo: a dir-wide glob once
re-triggered this 747-test suite every few minutes and ~18/19 runs were cancelled. Bots push to
main directly, on a schedule, all day. Pull requests into main are comparatively rare and
human/agent-initiated, so widening the PR filter cannot recreate that storm — while a regression
in workflow YAML now fails on the PR instead of on main.

## Verification

- `yaml.safe_load` → `pull_request` paths = 22 entries including `.github/workflows/**`;
  `push` paths unchanged (still excludes it)
- This PR's own diff touches only workflow YAML — so `CI Tests` should now run on it, which is the
  live check that the filter works
