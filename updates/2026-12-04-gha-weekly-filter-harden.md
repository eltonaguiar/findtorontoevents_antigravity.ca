# GHA weekly-filter harden — commit contention + soft masks

**Date:** 2026-12-04  
**Lane:** theorylab  
**Depends on:** #1389 / #1400 (`safe_commit_push` jitter+budget), #1390 (ETF → `safe_commit_push`)

## Problem

`.github/workflows/weekly-filter.yml` was still on the at-risk path listed in
`updates/2026-12-04-gha-commit-contention-core.md` (#10):

| Soft mask / risk | Effect |
|---|---|
| `continue-on-error: true` on filter run | Filter crash → green job |
| `git stash` / `pull --rebase` / `stash pop` with `\|\| true` | Rebase failures swallowed |
| `stefanzweifel/git-auto-commit-action` + `push_options: --force-with-lease` | No shared jitter/budget; force-lease on hot main |
| `concurrency.cancel-in-progress: true` | Late dispatch could kill an in-flight push |

## Change

Minimal edit to `weekly-filter.yml` only:

1. **Unmask** the filter step — remove `continue-on-error: true`.
2. **Drop** the soft stash/pull/pop step entirely (`safe_commit_push` pulls with `--autostash`).
3. **Replace** `git-auto-commit-action` with `.github/scripts/safe_commit_push.sh` (same pattern as ETF month-end), `MAX_TOTAL_SECONDS=480`, `TOKEN_FOR_PUSH` from `GH_PAT \|\| github.token`.
4. **Concurrency** → `auto-commit-main-${{ github.workflow }}` with `cancel-in-progress: false`.
5. **`permissions: contents: write`** for push auth.

## Verify

```bash
python3 -c "import yaml; yaml.safe_load(open('.github/workflows/weekly-filter.yml'))"
# After merge: workflow_dispatch Weekly Real-Money Filter; confirm commit step
# uses safe_commit_push and filter failures turn the job red.
```
