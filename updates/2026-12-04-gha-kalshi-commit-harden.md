# GHA — Kalshi snapshot commit harden (2026-12-04)

**Lane:** theorylab · **Branch:** `theorylab/gha-kalshi-commit-harden`  
**Related:** #1389 commit contention · #1390 ETF → `safe_commit_push` · prior bound-only fix #1348

## RCA — run [47175552892](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47175552892)

Cached log (`0_snapshot.txt` from `gh run download`):

| Time (UTC) | Event |
|---|---|
| 19:26:50 | Local commit succeeded: `data/kalshi_snapshots/20261203T192649Z.json` (+10675 lines) |
| 19:26:50 → 19:38:02 | No further step output — hung inside bare `git pull --rebase --autostash origin main` / `git push` |
| 19:38:02 | `##[error]The action 'Commit snapshot (only when changed)' has timed out after 11 minutes` |
| cleanup | `Terminate orphan process: … (git)` ×3 — confirms stuck git children |

Root cause: the 2026-12-02 harden only added `timeout-minutes: 11` around a **bare** commit/pull/push path. That turns an unbounded hang into a red step, but does not retry or bound the pull itself. Under ~2400 commits/day on a ~6 GB tree, a single `git pull --rebase` can stall past the step budget with zero progress logging.

Latest scheduled run was SUCCESS (snapshot path fine when main is quiet); this PR closes the remaining failure mode from the theorylab board.

## Change

`.github/workflows/kalshi-snapshot.yml`:

1. Keep `concurrency: group: kalshi-snapshot` / `cancel-in-progress: false` (per-workflow queue; no global writer serialize).
2. `permissions: contents: write` unchanged; checkout uses `GH_PAT \|\| github.token`.
3. Replace bare `git commit` + `git pull --rebase` + `git push` with `.github/scripts/safe_commit_push.sh`.
4. `MAX_TOTAL_SECONDS=480`, `GIT_PULL_TIMEOUT=90`, `TOKEN_FOR_PUSH` (ETF month-end parity).
5. Step timeout 11→12 (fits 480s budget + jitter); job timeout 20→25.

## Verify

```bash
python3 -c "import yaml; yaml.safe_load(open('.github/workflows/kalshi-snapshot.yml'))"
bash -n .github/scripts/safe_commit_push.sh
# After merge: workflow_dispatch Kalshi snapshot; confirm commit step uses
# safe_commit_push attempt logs (not bare git push) and exits within budget.
```
