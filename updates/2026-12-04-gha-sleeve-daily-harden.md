# GHA sleeve-daily harden — commit contention + soft-mask honesty

**Date:** 2026-12-04  
**Lane:** theorylab  
**Related:** #1389 (commit contention), `updates/2026-12-04-gha-commit-contention-core.md` (lists `sleeve-daily.yml` as top-10 raw-push risk)

## Problem

1. **Commit contention.** `sleeve-daily.yml` used a hand-rolled 3-try `git pull --rebase` + `git push` loop with short sleeps. On a main that sees ~2410 commits/day, that loses to racing writers (same class of failure as weekly-scorecard run `45740861437`).
2. **Soft-mask.** The loop did `git pull --rebase … || true`, so rebase failures were silent; the step only failed after three push rejects with no annotation that pull never integrated.
3. **Regression source.** PR #1151/#1156 had already routed this workflow through `safe_push.sh` with an honest `if ! …; then ::error; exit 1; fi` guard. Commit `d0d5c78` (Meme Scanner Bot, 2026-12-04) rewrote the workflow from a stale checkout and restored the raw loop.

## Change

Workflow-only edit to `.github/workflows/sleeve-daily.yml`:

1. Replace the raw push loop with `safe_commit_push.sh` (jittered backoff, deepen/rebase, budget cap — same helper as ETF month-end / CT).
2. Pass `TOKEN_FOR_PUSH: ${{ secrets.GH_PAT || github.token }}` so auth is explicit.
3. Keep `::error` on helper failure (no soft-green after a lost push).
4. Mark step: `set -euo pipefail` after the known-empty-secret `::warning` + `exit 0` path so a real mark/summary failure is not swallowed.

Unchanged: schedule (`17 22 * * *`), concurrency group `sleeve-daily` with `cancel-in-progress: false`, `[skip ci]` commit subject, data paths.

## Verify

```bash
python3 -c "import yaml; yaml.safe_load(open('.github/workflows/sleeve-daily.yml'))"
bash -n .github/scripts/safe_commit_push.sh
# After merge: workflow_dispatch sleeve daily marks, or wait for 22:17 UTC cron
```
