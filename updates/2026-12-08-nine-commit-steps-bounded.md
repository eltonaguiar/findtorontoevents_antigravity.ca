# Bounding the nine remaining pull-then-push commit steps (2026-12-08)

Follow-up to `updates/2026-12-08-forward-tracker-commit-bound.md` (PR #1681,
t_4b9cf0ae). That fix established the shape: run 48168566690 blocked for 24
minutes inside `git pull --rebase --autostash origin main`, then the job's
`timeout-minutes: 25` fired and the run was recorded `cancelled` even though the
replay gate had already gone green. With `fetch-depth: 1`, pulling main into a
diverged PR branch makes git deepen the shallow clone through main's blob
history (5.94 GiB pack, ~2,500 commits/day) before it can find a merge base.

Nine other workflows carried the same loop. On the daily `main` schedule the pull
is a small fast-forward on a clone that *is* main (57-62 s runs), so the defect is
invisible there; on a PR-branch dispatch the clone is one commit of a diverged
branch and the only bound is the job budget. None of the nine capped the push at
all, and the pull cap a peer sweep added (`timeout -k 10 "${GIT_PULL_TIMEOUT:-75}"`)
stops the unbounded hang but not the failed unshallow.

## Converted

Each commit step now calls `.github/scripts/safe_commit_push.sh` in index-only
mode with `GIT_NET_TIMEOUT=45`, `MAX_TOTAL_SECONDS=120`, 4 retries and a
step-level `timeout-minutes: 3`:

| workflow | commit step | previous shape |
|---|---|---|
| `ai-tournament-price-tracker.yml` | Commit results | `pull --rebase origin main && git push` in a 5x loop, warn+exit 0 |
| `strategy-perf-by-class-rebuild.yml` | Commit dashboard JSON | `pull --rebase && git push origin main` in a 3x loop |
| `macd-rsi-m048-shadow-daily.yml` | Commit shadow log + state | `pull --rebase && git push origin main` in a 3x loop |
| `audit3-evidence.yml` | Commit registry (data only) | `pull ... \|\| true` then `if git push origin HEAD:main`, 3x |
| `audit3-ledger.yml` | Commit ledger (data only) | bare `git -c rebase.autoStash=true pull` + `git push origin HEAD:main`, 5x |
| `forward-observations-ingest.yml` | Commit ledger (data only) | `pull ... \|\| true` then `git push origin HEAD:main`, 3x |
| `peer-claim-verification.yml` | Commit report + JSON | `pull ... \|\| true` then `git push origin HEAD:main`, 3x |
| `gha-health-audit.yml` | Commit report (only when content changed) | `push origin HEAD:main \|\| (pull --rebase; push)` |
| `pick-flow-snapshot-fast.yml` | Commit and push snapshot | `git push origin main` then `pull --rebase`, 5x |

Index-only mode never rebases or merges the working tree: it fetches origin's tip
blobless (~2 MB here, vs >420 s for a full fetch of this repo), builds a commit
whose parent is that tip and whose tree is origin's tree with only the caller's
paths replaced, and pushes. A lost race costs one cheap fetch, and the mode never
needs to unshallow. The target branch is the helper's: `SAFE_PUSH_BRANCH`, else
`GITHUB_REF_NAME` on a `workflow_dispatch` (so a branch dispatch commits to that
branch), else `main`.

"Only commit when something changed" is preserved without the old
`git diff --cached --quiet` guards: the helper compares the assembled tree with
origin's and exits 0 without pushing when the contents already match. A path that
does not exist is left at origin's version rather than aborting the commit, which
matches the previous `2>/dev/null || true` staging behaviour.

Failure semantics are unchanged where they were deliberate:
`ai-tournament-price-tracker` keeps its non-fatal warning (the data is already in
the DB) while the other eight keep failing the step - now named in ~2 minutes by
the step cap instead of `cancelled` at the job budget.

## Verification

Branch dispatch of `gha-health-audit.yml` on `wt/t_d437db40`
(run 48192322326), which is the `push || (pull; push)` shape:

```
00:03:48.243  === Index-only push attempt 1/4 (budget 120s) ===
00:03:48.393  fetched origin/wt/t_d437db40 in 0s (blobless)
00:03:50.164  Pushed 23137a10 on index-only attempt 1
```

The commit step took 1.9 s. `23137a10` (`chore(gha): gha health report [skip ci]`,
`GHACTIONS_LIVE/gha_health.json` + `gha_health_summary.md`) landed on
`wt/t_d437db40`; `main` was `f74fb782` before and after the run, untouched. The
run itself was `success`.

Local gates:

* `tests/test_pull_then_push_commit_bounded.py` - new guard: each of the nine
  commit steps must be index-only, carry `GIT_NET_TIMEOUT`/`MAX_TOTAL_SECONDS`,
  cap the step at <=5 minutes, call the helper and contain no direct
  `git pull|push|fetch|rebase|merge` line.
* `tests/test_safe_commit_push.py` - 27 passed (helper unchanged).
* `tests/test_forward_tracker_commit_bounded.py`, `tests/test_workflow_git_pull_timeout.py`,
  `tests/test_workflow_lint_gate.py`, the new file - 42 passed.
* Workflow lint gate (`.github/workflows/workflow-lint.yml`, actionlint 1.7.7
  with `.github/actionlint.yaml`, `-shellcheck=`): 420/420 workflow files clean.

Note: the acceptance text named `tools/validate_workflows.py --summary`; that
script does not exist in this repository (no path in `origin/main`, no history
entry), so the lint verdict above is the repo's real gate. A YAML parse of all
420 workflow files is also asserted by `tests/test_workflow_git_pull_timeout.py`.

No converted step pushes anywhere other than the resolved branch (no
`HEAD:gh-pages`-style targets among the nine), so no `_run_capped`-only fallback
was needed.
