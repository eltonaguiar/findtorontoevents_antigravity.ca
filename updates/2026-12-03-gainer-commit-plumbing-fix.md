# 2026-12-03 — Gainer Commit plumbing: silent per-run output loss (claude-gainer-ml-live + claude-gainer-tracker)

## What was broken
Both workflows commit artifacts every run (joblib predictions, tracker JSONs,
perf history). Every single run since **2026-05-25/29** threw those writes away:
`git pull --rebase origin main` failed with *"cannot pull with rebase: You have
unstaged changes"* (files modified between checkout and pull), the error was
swallowed by `|| true`, and `safe_push.sh` then silently no-op'd. Job status
stayed SUCCESS — the transition matrix reads healthy while
`claude_gainer_ml/tracker/*`, `antigravity_ml_performance.json`,
`antigravity_ml_pick_history.json` were frozen 6+ months.

Verified live: run `47128034179` (ml-live, success 2026-12-03) produced the exact
broken line; `git log -1 origin/main -- <path>` verified freeze dates.

Consumers still reading the dead feed: `alpha_engine/outcome_resolver.py`,
`audit_trail/backfill.py`, `backfill_missing_sources.py`,
`alpha_engine/feed_health_monitor.py`, `audit_systems.py` → audit pipeline
has been missing this pick source for 6 months, unpaged.

## What changed
`git pull --rebase origin main || true` →
`git pull --rebase --autostash origin main || { echo '::error::...'; exit 1; }`
in both files (3 total sites: 1 in ml-live, 2 in tracker).

- `--autostash`: no-op when tree is clean, stash-restore when dirty — the
  observed unstaged-changes failure mode can no longer abort the pull.
- The `|| exit 1` fallback replaces silent swallowing: if the pull still
  fails the JOB RETURNS RED. A red job page-able by the existing
  guardian/audit-drift machinery beats a green workflow that saves nothing.

## What changed about safety
safe_push.sh is untouched; same behavior on success path.

## Scope
- `.github/workflows/claude-gainer-ml-live.yml` (1 site)
- `.github/workflows/claude-gainer-tracker.yml` (2 sites)
- this doc

## Verification
*(local before push)*
- yaml.safe_load on both files: OK (grep + parser check inline)
- semantic check: every `git pull --rebase` in the two files now carries
  --autostash and the failing branch does not `|| true` swallow.
- post-push: CI lint workflows yamllint will confirm remote side applies.
- if the reviewer wants live verification: re-run claude-gainer-tracker
  on dispatch and confirm `git log -1 origin/main -- claude_gainer_ml/`
  moves past 2026-05-25 (currently may only change when retrain actually
  outputs models — two defect layers; this PR fixes the landing layer,
  #1329-style model regeneration is a separate pre-existing issue NOT
  introduced by this PR and tracked at notes/deepai-mimo-gainer-feed-dark-2026-12-03).
