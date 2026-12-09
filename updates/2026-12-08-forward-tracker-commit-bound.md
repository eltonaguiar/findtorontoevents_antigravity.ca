# eq/etf forward-tracker: the commit step hung in `git pull`, not `git push`

Date: 2026-12-08. Follow-up from run 48168566690 (PR #1635 verification dispatch),
card t_4b9cf0ae.

## What the job log actually shows

Job `track` (id 147840023876) of `.github/workflows/eq-forward-tracker.yml`, branch
`fix/gha-scheduled-failures-20261208`, run 48168566690:

```
21:45:15.936Z  chore(forward): EQ paper tracker refresh [skip ci]   <- git commit succeeded
               ... 24 minutes of no output at all ...
22:09:35.986Z  ##[error]The operation was canceled.                  <- job timeout-minutes: 25
```

The replay gate had already passed (`EQ-04 218/218 OK`, `EQ-05 405/405 OK`). The commit
was created. The very next command in the step is
`git pull --rebase --autostash origin main || true`, and nothing after it ever printed —
not even the `From <url>` line that `git fetch` writes when it finishes negotiating. So
the step blocked in the **pull**, before any push ran.

That correction matters: the card's premise was "sat in `git push` for 24 minutes". It
did not. `git push` never got a turn.

## Why the pull blocks for 24 minutes

`actions/checkout` here is `fetch-depth: 1`, i.e. a **shallow** clone holding exactly one
commit (the checked-out branch tip). `git pull --rebase origin main` then has to find a
merge base between that isolated tip and the current `origin/main` tip. Git does that by
deepening the shallow clone — fetching history back to the common ancestor, blobs
included.

Measured on this repo (2026-12-08): 53,028 files, 5.94 GiB pack, **2,471 commits on main
in the last 24 h** (~1.7/min), and main rewrites multi-MB hub snapshots on many of them.
Deepening through hours of that is a multi-GB download with **no timeout anywhere in the
step** — so it runs until the job's `timeout-minutes: 25` kills the run.

Reproduced on a synthetic mirror of the same shape (200 commits on main each rewriting a
200 KB file, depth-1 clone of a diverged branch):

```
shallow clone:   is-shallow=true, commits=1,  in-pack=4
git pull --rebase --autostash origin main
after:           commits=201,             in-pack=606      <- every blob pulled
```

The pull is not "a rebase that got slow". It is a full unshallowing fetch.

## Why the daily cron was not hanging

Scheduled runs on `main` complete in ~60 s:

| run | when | result |
|---|---|---|
| 47997149507 | 2026-12-08 05:52Z | failure (the replay-gate defect fixed in #1635), 62 s |
| 47759128411 | 2026-12-07 05:49Z | success, 57 s |

On the cron the checkout **is** `main`, so the pull is a small shallow fast-forward. The
hang needs `HEAD` to be a non-main branch whose parent is far behind `main`: i.e. a
`workflow_dispatch` on a PR/fix branch, which is exactly how #1635 was verified. The
exposure is therefore "every PR-branch dispatch of this tracker", not "every day".

`etf-forward-tracker.yml` had the sibling shape — `git commit` then a **bare `git push`**,
no pull, no retry, no cap. Its dispatch run (48168581966) finished in 57 s only because
nothing else had pushed to that branch in between; a moved branch is an unbounded hard
failure there instead of a hang.

## Fix

Both commit steps now go through `.github/scripts/safe_commit_push.sh` with
`SAFE_COMMIT_INDEX_ONLY=1`, plus a step-level cap:

* **index-only mode** never rebases or merges the working tree. It fetches origin's tip
  blobless (commits + trees; ~2 MB on this repo vs >420 s for a full fetch), rebuilds the
  tree in a private index with only the caller's two files replaced, commits with the
  fetched tip as parent, and pushes. A lost race costs one cheap fetch, not a deepening.
* **every git call is capped**: `timeout -k 10 $GIT_NET_TIMEOUT` (45 s) per fetch/push,
  `MAX_TOTAL_SECONDS=120` for the whole step, `SAFE_COMMIT_MAX_RETRIES=4`.
* **the step itself is capped**: `timeout-minutes: 3`. A network hang now fails the step
  named, in ~2 minutes, instead of eating the 25-minute job budget and being recorded as
  `cancelled`.
* the push target comes from the helper, which resolves `SAFE_PUSH_BRANCH`, else
  `GITHUB_HEAD_REF`, else `GITHUB_REF_NAME`, else `main` (the `SAFE_PUSH_BRANCH` /
  `GITHUB_REF_NAME` resolution landed separately in `48c479da`; the `GITHUB_HEAD_REF`
  step is fixed here, see below). A branch dispatch therefore commits to the branch it
  checked out; only the cron run (`ref_name=main`) writes to main. No new knob was needed
  in the workflows.

`etf-forward-tracker.yml`'s old step was the worse of the two: `git commit` then a bare
`git push` - no pull, no retry, no cap at all.

### Second and third defects in the helper, found while rebasing onto main

`48c479da` (a same-day peer change to the same helper) introduced `_run_capped()` to keep
an orphaned `git-remote-https` from holding a step open, and rewrote the call sites as

```bash
push_output=$( _run_capped "${GIT_NET_TIMEOUT}" git push ... ); push_rc=$?
```

Under the script's `set -e`, a failing command substitution in a bare assignment **aborts
the script**. Every rejected push therefore exited 1 immediately: no ref-lock retry, no
auth classification, no exhaustion path. Measured on `main` that day:
`tests/test_safe_commit_push.py` -> **21 failed, 5 passed**, and a hand-run against a local
bare remote printed only the commit line before exiting 1.

Same-day PR #1700 (`4275197c529`) fixed the two **push** sites. This branch fixes the two
**fetch** sites, which that PR left in the fatal form - so the blobless->full fallback and
the "lost the race, retry from a fresh tip" path would still have died on the first failed
fetch (`x=$( _run_capped ... ) && rc=0 || rc=$?`).

`48c479da` also derived the target branch from `GITHUB_REF_NAME`, which on a
`pull_request` run is `<n>/merge`, not a branch that exists:

```
[warning]fetch of origin/1681/merge failed rc=128 after 1s (full (blobless refused), GIT_NET_TIMEOUT=120s) on index-only attempt 7
ERROR: All 8 index-only push attempts failed
```

#1700 fixed that too (only a `workflow_dispatch` run inherits its branch; everything else
targets main unless `SAFE_PUSH_BRANCH` is set, and the fixtures drop the runner's
`GITHUB_*` ref vars). This branch keeps a test pinning that contract plus the helper's
status messages, which still said `origin/main` while the commands targeted
`$TARGET_BRANCH` - now they name the branch actually used.

### Verification

* `tests/test_safe_commit_push.py`: 26 passed (24 pre-existing, of which 21 fail on
  `main`'s helper today; 2 new - a branch-targeted run leaves `main` untouched, on the
  index-only and the legacy path). Run under WSL/Linux: the suite execs a shell wrapper
  that Windows cannot `CreateProcess`, so a native Windows run errors out in the fixture.
* `tests/test_forward_tracker_commit_bounded.py`: 4 passed, and fails against the pre-fix
  workflows (checked by running it over `origin/main`'s copies: 4 failed).
* `validate_workflows.py`: `RESULT: PASS` over 420 files, 0 broken.
* Post-fix `workflow_dispatch` of both workflows on the fix branch: see the PR thread -
  the commit step goes from 24 minutes (cancelled) to 2-3 s, the fetch is blobless, and
  the commit lands on the branch, with `main` untouched.

## Census: same exposure elsewhere (not fixed here)

80 of the 420 workflows contain at least one `git pull` / `git push` / `git fetch` line
with no `timeout` on it. Nine have the *identical* shape — an uncapped
`git pull --rebase origin main`, then an uncapped push, in a loop with a ~15 s sleep:

| workflow | line | shape |
|---|---|---|
| `eq-forward-tracker.yml` | 95-96 | pull --rebase --autostash, bare `git push` (fixed here) |
| `etf-forward-tracker.yml` | 89 | bare `git push`, no retry (fixed here) |
| `ai-tournament-price-tracker.yml` | 98 | `git pull --rebase origin main && git push` in a loop |
| `strategy-perf-by-class-rebuild.yml` | 54 | `for i in 1 2 3; ... pull --rebase && git push ... sleep 5` |
| `macd-rsi-m048-shadow-daily.yml` | 60 | `git pull --rebase origin main && git push origin main && break` |
| `audit3-evidence.yml` | 81-82 | `pull --rebase ... || true`, `if git push origin HEAD:main` |
| `audit3-ledger.yml` | 276 | bare `git push origin HEAD:main` in a retry loop |
| `forward-observations-ingest.yml` | 180-181 | `pull --rebase ... || true`, `if git push origin HEAD:main` |
| `peer-claim-verification.yml` | 145-146 | `pull --rebase ... || true`, `if git push origin HEAD:main` |
| `gha-health-audit.yml` | 61-63 | `push || (pull --rebase; push)` |
| `pick-flow-snapshot-fast.yml` | 52,58 | `if git push origin main`, then `pull --rebase` |

All of them are safe-ish on the daily main schedule (the pull is a small fast-forward) and
all of them are exposed on a PR-branch dispatch.

**Update, same day:** `fa3afddccbe` ("cap or drop every uncapped git pull in commit steps")
wrapped ~60 of the 80 in `timeout -k 10 "${GIT_PULL_TIMEOUT:-75}" git pull ...`. That
removes the *unbounded* hang - the step now dies at 75 s instead of at the job's
`timeout-minutes` - but not the cause: on a diverged depth-1 clone the 75 s cap kills the
unshallowing fetch, the `|| true` in these loops swallows that, the retry then pushes a
stale HEAD and gets `fetch first`, and the step fails after three attempts instead of
committing. It also does not touch `etf-forward-tracker.yml`'s bare `git push`. The forward
trackers keep index-only mode (blobless fetch 0-2 s, commit rebuilt on the tip) as the
shape that actually commits. A 68-file sweep also cannot verify each workflow's step
semantics; the remaining conversions are tracked by kanban card
`Bound the remaining 9 uncapped pull-then-push commit steps`. Converting them is a mechanical follow-up
(`SAFE_COMMIT_INDEX_ONLY=1` + the same env block); it was not done here because each one
needs its own verification dispatch and this card's scope was the two forward trackers.
