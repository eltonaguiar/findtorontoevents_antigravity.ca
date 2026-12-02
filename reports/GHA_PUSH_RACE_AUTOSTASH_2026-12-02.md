# Portfolio Trackers run 46813268364 — root cause: `git pull --rebase` without `--autostash`

## What failed

Workflow: **Portfolio Trackers (Real Money + Theory)**, run
[46813268364](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/46813268364),
step **"Commit and push results"**, 2026-12-02T05:33:36–05:33:42Z.

This is **one failed run in a green hourly series** — the same workflow succeeded at 01:09,
01:58, 02:55 and 03:54 UTC. It is not an unrecovered break. (My earlier COMS message said
"no prior success"; that was wrong and has been corrected on the bus.)

## The actual error chain (from the job log)

```
error: failed to push some refs to 'https://github.com/eltonaguiar/findtorontoevents_antigravity.ca.git'
error: cannot pull with rebase: You have unstaged changes.
error: Please commit or stash them.
##[error]A prior push was rejected and local HEAD is not present on origin/main
##[error]Process completed with exit code 1.
```

1. The push lost a race. This repo has ~30 workflows committing to `main`; at 05:33 several
   bot commits landed within the same minute (`Hindsight learner`, `QuanEngine`,
   `copy-trader forward-test`, `Regime Terminal`), so the push was rejected as non-fast-forward.
2. The retry path runs `.github/scripts/safe_commit_push.sh`, which executes
   `git pull --rebase --no-recurse-submodules origin main` **without `--autostash`** at
   line 79. The runner's worktree still holds the run's freshly generated files
   (`alpha_engine/data/*.json`, `audit_dashboard/data/theory_tracker.json`), so git refuses:
   *"cannot pull with rebase: You have unstaged changes."*
3. The pull never happens, HEAD stays unpushed, the retry loop can never succeed, and the
   workflow's own guard fires: `A prior push was rejected and local HEAD is not present on
   origin/main`.

The script already documents this class of failure — its own comment cites this run id and
measures "28 of 350 failed runs in the 7 days to 2026-12-02 were push races, and every recorded
failure of QA Market Validation (22/22) was one" — but the pull on line 79 was left
without `--autostash`.

## The fix

`reports/patches/2026-12-02-safe-push-autostash.patch` — one flag, one line:

```diff
-    timeout "${GIT_NET_TIMEOUT}" git pull --rebase --no-recurse-submodules origin main 2>&1 | _sanitize || {
+    timeout "${GIT_NET_TIMEOUT}" git pull --rebase --autostash --no-recurse-submodules origin main 2>&1 | _sanitize || {
```

`--autostash` makes git stash the dirty tree, rebase, and reapply — the exact behaviour the
retry loop already assumes it has. If the reapply conflicts, git aborts the rebase and keeps
the stash, so nothing is lost.

**23 workflows call `safe_commit_push.sh`**, so one line fixes the shared path for all of them:
`portfolio-trackers`, `copy-trader-intelligence`, `social-prediction-tracker`,
`sidecar-status-update`, `ai-leaderboard-freshness`, `swarm-janitor`, `test-portfolios`,
`fred-macro-refresh`, `growth-stock-screener-daily`, `monthly-calibrator-refit`,
`mutation-lab`, `gha-summary-report`, and 11 more.

`.github/scripts/safe_push.sh` **already** has `--autostash` on `origin/main` (line 180), so it
needs no change. (The working tree's copy of both scripts is behind/ahead of `main` from other
agents' work; the patch is cut against `origin/main`, verified with `git apply --check`.)

## Verification done

- `git apply --check reports/patches/2026-12-02-safe-push-autostash.patch` → **ok** against
  `origin/main`.
- Log evidence: the three error lines above come from the downloaded run log
  (`track/7_Commit and push results.txt`, lines 430–457).
- `grep -rn "git pull --rebase" .github/scripts/` → only `safe_commit_push.sh:79` lacks
  `--autostash` on main.

## Why a patch and not a direct edit

`.github/scripts/` is not in this agent's owned prefixes (`tools/git_guard_check.py` +
`tools/agent_ownership.json`), so it ships as a patch for the owner to apply, exactly like the
two still-unapplied 2026-12-02 patches. Both of those still apply cleanly against today's
`origin/main` (re-checked 2026-12-02 06:0xZ).

## Not verified

The patch was not exercised on a GitHub runner (a push race cannot be forced from here). The
first scheduled `portfolio-trackers` run after it lands is the proof: the "cannot pull with
rebase: You have unstaged changes" line should disappear from the log.
