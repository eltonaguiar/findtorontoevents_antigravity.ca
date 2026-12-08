# Known Issues Index

## By Workflow

### ci-tests.yml
- **Type**: Concurrency cancellation cascade (fixed)
- **Details**: Per-ref concurrency group caused 6s cancelled runs on every main push. Fixed via group `ci-tests-main` + queue:max.
- **Commit**: 57dfb5313fa8b

### panel-filename-guard.yml
- **Type**: Serialization blocking (fixed)
- **Details**: Per-ref group + cancel-in-progress: true caused queued backlogs. Fixed via group `panel-filename-guard-main`.
- **Commit**: 57dfb5313fa8b

### ueps_smoke_tests.yml
- **Type**: Complex group formula (fixed)
- **Details**: Formula `ueps-smoke-${{ github.event_name == 'push' && 'push' || github.ref }}` caused inconsistent groups. Fixed to `ueps-smoke-main`.
- **Commit**: 57dfb5313fa8b

### strategy-exploration.yml
- **Type**: Actionlint syntax error (fixed)
- **Details**: Invalid `env:` block with comments (no env vars used). Removed env block entirely.
- **Commit**: 57dfb5313fa8b

### alpha-engine-etf.yml
- **Type**: actionlint queue:max false positive (exempted)
- **Details**: actionlint v1.7.7 reports "unexpected key queue for concurrency" — exempted via per-file paths map in .github/actionlint.yaml
- **Status**: Exempted, gate passes

### alpha-engine-live.yml
- **Type**: actionlint queue:max false positive (exempted)
- **Details**: Same as above — queue:max is intentional for pending run budget.
- **Status**: Exempted, gate passes

### alpha-equity-breakout.yml
- **Type**: actionlint queue:max false positive (exempted)
- **Status**: Exempted

### audit-dashboard.yml
- **Type**: actionlint queue:max false positive (exempted)
- **Status**: Exempted

### (36 total workflows with queue:max exemptions)
- See .github/actionlint.yaml for full list

## Dark workflows (no YAML on origin/main)
- workflow-lint.yml (restored on main via PR #1387)
- ops-arm64-fleet-validation.yml (never in git)
- ops-laptop-ssh-setup.yml (never in git)
- ops-laptop-ssh-tunnel.yml (never in git)
- ops-laptop-wsl-addkey.yml (never in git)
- ops-laptop-wsl-probe.yml (never in git)

## Silent failures (per COMS audit 2026-12-04)
- 310x `continue-on-error` without annotation
- 769x `|| true` 
- 307x `git add || true`
- copy-trader-intelligence.yml: 6 dead `git add -f || true` lines targeting gitignored or non-regenerated files
