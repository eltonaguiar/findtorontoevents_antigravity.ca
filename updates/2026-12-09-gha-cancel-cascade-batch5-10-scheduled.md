# 2026-12-09 — CANCEL_CASCADE batch 5: 10 scheduled workflows, cancel-in-progress → false

## What was broken
10 scheduled workflows on `origin/main`, still `cancel-in-progress: true`, per-ref
`concurrency.group`, verified accurate `CANCEL_CASCADE`, **UNCLAIMED** in `CLAIMS/`
+ COMS at scan time + no concurrent claims, scheduled + verified + safe minimal.
In-flight runs (scheduled fire / dispatch / push-PR same ref) would be cancelled
~6s in by newer runs. Fleet rule: scheduled `cancel-in-progress:false`; fix class
= `cancel-in-progress:false` + fixed/per-workflow group (groups already fixed).

## What changed
One line per workflow: `cancel-in-progress: true` → `cancel-in-progress: false`. Nothing else.

### Workflows (10)
- `.github/workflows/cftc-cot-refresh.yml`
- `.github/workflows/master-picks-health.yml`
- `.github/workflows/mutation-analysis-report.yml`
- `.github/workflows/picks_dispatch.yml`
- `.github/workflows/rapid-validation-CLAUDECODE_Feb152026.yml`
- `.github/workflows/refresh-creator-updates.yml`
- `.github/workflows/regime-detector.yml`
- `.github/workflows/secret-rotation-reminder.yml`
- `.github/workflows/send-accountability-reminders.yml`
- `.github/workflows/spike-scanner.yml`

### Remaining verified scheduled cancel-cascade candidates NOT in this batch
- `stale-branch-cleanup` — verified accurate + unclaimed; excluded to keep
  branch-cleanup scope separate; cancel-false itself safe; no branch deletion in this change.
- `strategy-health-report` — verified accurate + unclaimed; left batch6.
- `weekly_score_quartile_spread` — verified accurate + unclaimed; left batch6.
- plus fleet claims/concurrent claims + already `cancel-in-progress: false`
  + claimed by other agents on re-scan + my merged batch `fix/gha-cancel-cascade`.

### Scan verification base
- fresh scan in clean `origin/main` + repo worktree; comment-strip + real concurrency;
- accurate `CANCEL_CASCADE`, `PUSH_TRIGGER_WRITER` scans; verified per-ref + scheduled + not claimed + cancel=true before edit.

## How verified
- `actionlint -shellcheck= -pyflakes=` on repo → exit 0.
- `yaml.safe_load` my 10 + repo sample + git diff → only my lines.
- accurate rescan + diff check + conflicted check `git diff --name-only --diff-filter=U` + `git status`.
- no `continue-on-error`, no gate weakening, no other agents' files.
- **Not yet:** fresh post-merge run ID + cited log line + side effect + CI gating (GitHub API quota exhausted); `STABLE` only after fleet validation bar.
