# Data crons were deleting files merged minutes earlier (stale-index replay)

## What was broken

Merged work was disappearing from `main` while the PR that added it was still
green. Three examples from a single hour on 2026-12-05:

| Commit | Author workflow | What it silently removed |
|---|---|---|
| `026bbdd934dc` | `polymarket-signals` | `reports/gha_workflow_census.json`, `updates/2026-12-05-gha-ml-zero-models-census-noop-and-tracker-cache.md`, and it reverted the `gha-workflow-census.yml` guard |
| `2663a0be475e` | `Scanner data update` | `updates/2026-12-04-archive-clear-channel-command.md`, `updates/2026-12-05-panel-filename-guard-oos-archive-exemption.md` |

Eight minutes after PR #1474 merged, `_finite_or` was gone from
`feature_engine.py`, the census guard was back to `git diff --quiet`, and two
`updates/` docs no longer existed — while `git log` showed the merge commit as
normal.

### Mechanism

`.github/scripts/safe_push.sh` has a last-resort path for shallow clones that
share no ancestor with `origin/main` (the normal state of a job that checked out
an hour ago on a hot branch). It does:

```bash
git fetch --depth=1 --no-tags origin "$TARGET_BRANCH"
git reset --soft FETCH_HEAD
git commit --allow-empty -m "$_MSG"
```

`reset --soft` moves `HEAD` but **keeps the index**, and that index is the job's
stale checkout tree. Committing it therefore records `main`'s newer tree as a
patch: every path added since the job's checkout becomes a `D`, and every path
whose content changed since checkout is reverted to the stale version. The
worker keeps its own generated files and quietly undoes everyone else's.

The existing mass-delete guard only trips above `SAFE_PUSH_MAX_DELETIONS` (15),
so the two or three files a data cron wipes sail through. That threshold exists
for the 807-file disaster of 2026-11-26; it was never a correctness check for
small reverts.

## What changed

1. In the replay path, before committing, restore every path the remote has and
   the stale index lacks:

   ```bash
   while IFS= read -r _p; do
       git checkout FETCH_HEAD -- "$_p"
   done < <(git diff --cached --name-only --diff-filter=D)
   ```

   A data job never intends to delete; anything it cannot restore raises a
   `::warning::` naming the path instead of vanishing.

2. The under-limit branch of the deletion guard now **prints the deleted paths**
   (`    D <path>`), so a silent revert is visible in the run log even when the
   push is allowed.

## How it was verified

Reproduced and fixed in a synthetic repo (`/tmp/sptest2`) with the exact
sequence: job clone → job commits its own file → remote gains
`reports/gha_workflow_census.json` and `updates/fix.md` → job fetches the tip and
runs `reset --soft`.

```
--- deletions the stale index would record (pre-fix) ---
reports/gha_workflow_census.json
updates/fix.md
restored=2 leftover=none
--- post-fix commit ---
A	job_output.json
--- final tree ---
job_output.json
reports/gha_workflow_census.json
updates/fix.md
x.txt
```

Before the guard the same sequence produced `A job_output.json` **plus**
`D reports/gha_workflow_census.json`. After it, the commit contains only the
job's own file and the remote's files survive.

`bash -n .github/scripts/safe_push.sh` → syntax OK.

## Follow-up worth doing

`safe_commit_push.sh` (lines ~182 and ~246) still uses
`git pull --no-rebase -X ours` as its fallback. That keeps remote-only files
(a merge never deletes paths it did not delete itself), so it is a different and
smaller risk, but the two helpers should converge on one review-commented
integration path.

## Second fix: the guard also has to run *after* integration

The mass-delete guard sits at the top of the script, so it only sees what the job
staged **before** any pull. The integration step itself stages deletions when a
stale checkout is merged/replayed onto a newer tip, which is why
`genome-daily-pipeline` ("Update DNA picks", `ddce9195`, 2026-12-05) could push
16 deletions green: 16 is over the 15-path limit, but the guard had already run
and passed on an empty index.

`safe_push.sh` now repeats the check immediately before the push attempt:

```bash
git diff --name-only --diff-filter=D "origin/$TARGET_BRANCH..HEAD"
# restore each from origin/$TARGET_BRANCH, then: git commit --amend --no-edit
```

Verified in the same synthetic repo: a commit that deletes
`reports/gha_workflow_census.json` leaves one `D` against `origin/main`; after the
guard, the diff is empty and the file is back on disk.

## Why the fix has to be re-landed, not just written

A workflow runs the copy of `safe_push.sh` from **its own checkout**. A job that
started before the fix landed therefore keeps reverting main while it runs — which
is exactly what happened: the fix merged at 15:28, was reverted at 15:28:05 by a
job started at 15:23, re-landed at 15:35, and reverted again at 15:48 by a job
started at ~15:40. Stability requires the in-flight window to drain, then a final
land.
