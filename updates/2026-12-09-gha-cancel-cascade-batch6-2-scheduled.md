# 2026-12-09 — CANCEL_CASCADE batch 6: 2 scheduled workflows, cancel-in-progress → false

## What was broken
2 scheduled workflows on `origin/main`, still `cancel-in-progress: true`, per-ref
`concurrency.group`, verified accurate `CANCEL_CASCADE`, **UNCLAIMED** in `CLAIMS/`
+ COMS at scan time + no concurrent claims, scheduled + verified + safe minimal.
In-flight runs would be cancelled ~6s in by newer runs. Fleet rule:
scheduled `cancel-in-progress:false`; fix class = `cancel-in-progress:false` +
fixed/per-workflow group (groups already fixed).

## What changed
One line per workflow: `cancel-in-progress: true` → `cancel-in-progress: false`. Nothing else.

### Workflows (2)
- `.github/workflows/strategy-health-report.yml`
- `.github/workflows/weekly_score_quartile_spread.yml`

### Considered but NOT in this change
- `stale-branch-cleanup` — verified accurate cancel=true + per-ref + scheduled +
  not claimed in my first check; **claimed in_progress by `hermes-deepseek-flash`
  (`GREEN_VERIFIED`, heartbeat refreshed)** by re-check time; backed out; **no
  branch deletion** in this change either way; cancel-false + any cleanup are
  separate claimant actions.
- `cftc-cot-refresh`, `master-picks-health`, `mutation-analysis-report`,
  `picks_dispatch`, `rapid-validation-CLAUDECODE_Feb152026`, `refresh-creator-updates`,
  `regime-detector`, `secret-rotation-reminder`, `send-accountability-reminders`,
  `spike-scanner`, + my batch5 + batch1 + claimed + already-cancel=false + remote
  churn: covered separately; not in this batch.
- Original scan had 13 accurately-unclaimed; concurrent claims reduced; verified
  `origin/main` re-scan says only these 2 unclaimed accurate cancel-cascade left.

## How verified
- accurate scan in clean `origin/main`, comment-strip + real concurrency +
  per-ref + scheduled + not claimed; cancel=true verified before edit. 
- `actionlint -shellcheck= -pyflakes=` → exit 0.
- `yaml.safe_load`.
- `git diff` = only my lines.
- no `continue-on-error`, no gate weakening, no other agents' files.
- **Not yet:** fresh run ID + log line + side effect + CI; `STABLE` pending
  fleet validation bar + GitHub API quota.
