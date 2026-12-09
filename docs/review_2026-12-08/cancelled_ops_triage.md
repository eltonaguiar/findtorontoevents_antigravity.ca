# Cancelled / failed loop + ops workflows — triage (2026-12-08)

Scope: the 5 `cancelled` runs and 4 `failed` runs in the 20:50Z tracker snapshot.
Evidence is the runs/jobs API plus each run's job log; no conclusions are inferred
from the conclusion field alone.

## Summary

| workflow | run | conclusion | cause | starves the schedule? | action |
|---|---|---|---|---|---|
| signal-recorder.yml | 48144022597 | cancelled | uncapped `git pull --rebase origin main` in the "Commit data" step hung 27.9 min (19:38:40 -> 20:06:33) until `timeout-minutes: 30` killed the job; commit never pushed | **yes** — 3 of the last 20 hourly runs | remove the redundant pull; bound the helper |
| backfill.yml | 48132615132 | cancelled | same uncapped inline pull; step 6 "Commit any updated tracking files" ran 18:40:34 -> 19:13:27 (32.9 min) with no output | **yes** — 3 of the last 20 runs | same |
| money-ready-snapshot.yml | 48006222230 | cancelled | `safe_commit_push.sh` rebase pull hit `GIT_PULL_TIMEOUT` (75 s), then the merge fallback hung — job killed 158 s later at `timeout-minutes: 10` (orphan `git-remote-https` still alive) | no (1 of 20 daily runs), but the same hang class | bound the pipeline in the helper |
| mutation-lab.yml (job `promote`) | 48132240019 | cancelled | same helper hang: 195 s gap after "Rebase failed or timed out", killed at the 10-min job cap; all 10 mutate jobs had already succeeded | no (2 of 20) | same |
| queue-reaper-selftest.yml | 47993546618 | cancelled | 0 jobs — the run was still *pending* in the `queue-reaper-selftest` group when the next dispatch replaced it. That is the behaviour the harness exists to demonstrate | no (dispatch-only, deliberate) | none |
| clear-channel-command.yml | 48072975550 | failure | Discord 403: bot lacks **MANAGE_MESSAGES** on #freshpicks (1476311595977150779), 0/100 deleted. Documented honest-red in the workflow header | no | no code change — needs the Discord permission (external) |
| wsl-runner-manager.yml | 48072872087 | failure | `Checkout` failed: `Filename too long` on the Windows runner (52,891 files). The job only prints `wsl -l -v`; it never reads the repo | no (dispatch-only) | drop the pointless checkout |
| ops-laptop-ssh-setup.yml | 45780533385 | failure | historical run (2026-11-26) of a workflow **no longer present in main** (`git show origin/main:.github/workflows/ops-laptop-ssh-setup.yml` -> not found) | no | retired already; only the run record survives |
| ops-laptop-ssh-tunnel.yml | 45781436167 | failure | same — file absent from main since 2026-11-26 | no | retired already |

## Root cause of the four cancels

All four died inside a git network call in the commit/push step, and all four were
reported `cancelled` because the **job** `timeout-minutes` fired — not because a
newer run won a `concurrency` slot. `cancel-in-progress: false` is set on every one
of these workflows, so concurrency is not the culprit.

Two distinct shapes, one shared cause:

1. **Uncapped inline pull (signal-recorder, backfill).** The step ran
   `git pull --rebase origin main || true` before `safe_push.sh`. With no `timeout`
   at all, a stalled fetch there consumes the whole job budget. The pull is
   redundant: `safe_push.sh` already pulls with `GIT_NET_TIMEOUT` and retries with
   backoff.
2. **Capped call that still hangs (money-ready, mutation-lab, and any caller of the
   helpers).** `timeout 75 git pull ... 2>&1 | sed` looks bounded but is not: when
   `timeout` kills `git`, the `git-remote-https` child it spawned keeps the pipe's
   write end open, so the shell waits for EOF on it and the step keeps running
   until the job timeout cancels everything. The cancelled runs' cleanup lines name
   the orphan: `Terminate orphan process: pid (...) (git-remote-https)`.

## Fix in this PR

- `.github/scripts/safe_push.sh`, `.github/scripts/safe_commit_push.sh`: add
  `_run_capped()`, which runs git with `timeout -k 10` and **redirects to a file**
  instead of a pipe before sanitizing it. The shell then waits only for `timeout`,
  which exits as soon as the git it started is dead. Applied to every pull, merge,
  fetch, ls-remote-adjacent push path and push in both helpers.
- `signal-recorder.yml`, `backfill.yml`: drop the redundant uncapped pull; run the
  helper under `timeout -k 10 "${SAFE_PUSH_STEP_SECONDS:-240}"` so a future stall
  fails the step in ~4 min (red, visible) instead of eating the job budget.
- `wsl-runner-manager.yml`: remove the `Checkout` step from `manage-runner`; the
  job only shells out to `wsl -l -v`.
- `safe_commit_push.sh` also pushed a hardcoded `main`. Dispatch it from a branch
  and it rebases onto main and then tries `git push origin main` — rejected, so the
  retry loop burns its whole budget and exits 1. The branch-scoped verification run
  48159745867 did exactly that (6m40s = the full 360 s budget, exit 1). It now
  honours `${SAFE_PUSH_BRANCH:-${GITHUB_REF_NAME:-main}}`, the same rule
  `safe_push.sh` already used; on main nothing changes.

## Not fixed here

- `clear-channel-command.yml` stays red until someone grants the bot
  **Manage Messages** on #freshpicks. The repo cannot grant a Discord permission,
  and soft-greening it would hide a real outage.
- 67 other workflow steps still run an uncapped `git pull` (same class as #1).
  Tracked as a follow-up card; it is a mechanical sweep, not part of this triage.
- Runs of deleted workflows (`ops-laptop-ssh-*`) still surface as findings. The
  audit tool should skip a run whose workflow file no longer exists in the default
  branch.

## Verification runs (dispatched on the PR branch)

| workflow | run | before | after |
|---|---|---|---|
| signal-recorder.yml | 48159734387 | cancelled at 30 min (48144022597) | **success**, 3m33s |
| backfill.yml | 48159740736 | cancelled at 35 min (48132615132) | **success**, 2m24s |
| money-ready-snapshot.yml | 48168237110 | cancelled at 10 min (48006222230) | **success** |
| mutation-lab.yml | 48169575440 | `promote` cancelled at 10 min (48132240019) | **success**, `promote` 95 s |
| wsl-runner-manager.yml | 48168243155 | `Checkout` failed, `Filename too long` (48072872087) | **success**, `manage-runner` green |
| queue-reaper-selftest.yml | 47993546618 | cancelled with 0 jobs — the harness working as designed | no change needed |
| clear-channel-command.yml | 48072975550 | Discord 403, bot lacks MANAGE_MESSAGES | no change — external permission |
| ops-laptop-ssh-setup/-tunnel.yml | 45780533385 / 45781436167 | failed 2026-11-26 | files already deleted from main — retired |

Intermediate evidence worth keeping: the first branch run of money-ready
(48159745867) failed after exactly 6m40s — the helper's 360 s budget — instead of
being cancelled at the job cap, which is the change working; it exposed that
`safe_commit_push.sh` pushed a hardcoded `main` from a branch, now fixed.
The first wsl-runner run after dropping the checkout (48159751220) reached the WSL
step in 5 s but still exited 1 on a bare `wsl -l -v`; the exit-code capture fixed it.
