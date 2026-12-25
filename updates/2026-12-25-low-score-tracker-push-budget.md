# low-score-tracker: commit step exhausted the default 360 s push budget (non-index flow)

Date: 2026-12-25
Run: 51791237877 (`Low-Score Winner Tracker`, schedule, main `81f5708e`, 13:18:49Z -> 13:27:56Z, failure)

## What happened

The scheduled run computed its snapshot fine (`Run low-score tracker` success 13:19:51Z), then
failed in `Commit tracking data` (step 7, 13:19:51Z -> 13:27:52Z, ~8 min):

```
##[warning]blobless fetch of origin/main failed after 120s (cap 120s): trying rebase pull
##[warning]rebase pull failed rc=124 after 75s (cap 75s): trying merge strategy
##[warning]merge pull failed rc=124 after 75s (cap 75s): no integrate strategy left
##[error]commit/push budget 360s is spent - not starting 'git'
##[error]Commit/push budget 360s exhausted before backoff; aborting
```

Same failure on the same workflow earlier:

* 2026-12-24 13:18:58Z run 51593260612 - archived log shows the identical sequence
  (`blobless fetch ... 120s`, `rebase pull ... 75s`, `merge pull ... 75s`,
  `Commit/push budget 360s exhausted before backoff; aborting`).
* 2026-12-22 10:19:46Z run 51032468048 - archived log shows `blobless fetch ... 120s`,
  `rebase pull ... 75s`, `merge pull ... 75s`, `budget 360s exhausted`.

In each case the hourly snapshot for that slot was not lost in the data file only because
no commit landed at all: the step aborted before any push.

## Root cause

`.github/workflows/low-score-tracker.yml` called `.github/scripts/safe_commit_push.sh` with no
overrides. That is the helper's default **non-index** flow: stash, blobless fetch, rebase pull,
merge fallback, stash pop, commit, push. On this repo main takes a commit every few seconds, so
on some runs all three integration strategies hit their per-op caps (120 + 75 + 75 = 270 s) and
the default `MAX_TOTAL_SECONDS=360` is gone before the first push. The job has
`timeout-minutes: 10` (raised from 5 in #2121 for exactly this helper's 360 s budget), so it
fails as a red step instead of a cancel, but the snapshot is still dropped.

The repo already has a bounded publish path for exactly this situation: `SAFE_COMMIT_INDEX_ONLY=1`
never rebases or merges the working tree - it fetches origin's tip blobless and builds the commit
whose parent is that tip and whose tree is origin's tree with only the listed files replaced.
A lost race costs one cheap fetch plus an index rewrite (seconds). The forward trackers and the
strategy-perf rebuild use it with a 3-minute step cap and `MAX_TOTAL_SECONDS: "120"`.

## What changed

`.github/workflows/low-score-tracker.yml`, `Commit tracking data`:

```yaml
      - name: Commit tracking data
        shell: bash
        timeout-minutes: 3
        env:
          SAFE_COMMIT_INDEX_ONLY: "1"
          SAFE_COMMIT_MAX_RETRIES: "4"
          SAFE_COMMIT_INITIAL_JITTER_MAX: "0"
          MAX_TOTAL_SECONDS: "120"
          GIT_NET_TIMEOUT: "45"
          GH_PAT: ${{ secrets.GH_PAT }}
        run: |
          set -euo pipefail
          bash .github/scripts/safe_commit_push.sh \
            "chore(low-score-tracker): hourly snapshot [skip ci]" \
            alpha_engine/data/low_score_tracking.json \
            docs/CHATWITHIT.md
```

The step now fails by name in <= 3 minutes if a push ever hangs, instead of burning the job budget,
and a lost push race retries on a fresh fetched tip instead of rebasing the whole tree.

## Tests

New `tests/test_low_score_tracker_commit_bounded.py`:

* workflow contract: `SAFE_COMMIT_INDEX_ONLY == "1"`, explicit `MAX_TOTAL_SECONDS <= 180`,
  `GIT_NET_TIMEOUT`, 4 retries, 0 jitter, step `timeout-minutes <= 5` and below the job cap,
  no direct `git pull|push|fetch|rebase|merge|stash` in the step, outputs still named;
* end-to-end: runs the real `Commit tracking data` step (its env + `run`) through the real
  `safe_commit_push.sh` against a disposable bare local remote after the remote moved ahead, and
  asserts the push landed on top of the newer remote commit with no `rebase`, `stash`, `reset`
  or `pull` call;
* non-vacuity: on pre-fix `origin/main` the file gives **3 failed, 5 passed**; with the fix
  **8 passed**. Related suites (`test_safe_commit_push.py`, `test_workflow_git_pull_timeout.py`,
  `test_forward_tracker_commit_bounded.py`, `test_pull_then_push_commit_bounded.py`,
  `test_workflow_lint_gate.py`): **81 passed**.

`actionlint .github/workflows/low-score-tracker.yml` -> exit 0.
