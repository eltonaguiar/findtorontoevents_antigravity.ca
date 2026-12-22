# push_with_cadence_backoff: refuse to merge unrelated histories

## What was broken
`git pull --allow-unrelated-histories -X ours` joined a stale checkout to main when the two
had no common ancestor. With no merge base, git cannot tell that only one side changed a file,
so `-X ours` kept the job's old copies for every file both sides held. Measured effect: seven
merged fixes were silently set back by merge `2e2d7bb9913` (2026-12-22 01:31Z).

## What changed
- `.github/scripts/push_with_cadence_backoff.sh`: before the pull, fetch the branch and check
  `git merge-base HEAD FETCH_HEAD`. If there is no common ancestor, refuse with
  `fatal: refusing to merge unrelated histories ...`, classify it as `unrelated-histories`,
  and fail fast (one attempt - a retry cannot create a merge base) instead of retrying.
- `tests/test_push_with_cadence_backoff.py`: new test reproduces the shape (unrelated
  worker lineage holding an old copy of a file that main has since updated) and asserts the
  refusal, one merge failure, the cause counter, and that main is not overwritten.

## How it was verified
- `bash -n .github/scripts/push_with_cadence_backoff.sh`
- The full `tests/test_push_with_cadence_backoff.py` suite (the new test plus the existing ones,
  including the merge-failure and promisor-recovery shapes).

## Review follow-ups (7740, 2026-12-22)
- `_shallow_merge_fallback` (depth-1 fetch + `merge -X ours`) now carries the same refusal -
  it was the one other merge with the same two settings.
- Residual: `git merge-base` also fails when the needed commit is absent locally (a very
  shallow checkout). That is reported as unrelated-histories and fails closed - a stopped
  push, never an overwrite - and the message now says history may be unavailable.

## Not covered
The state that produced the stale checkout (a runner workspace short of history) is a
separate issue; this change removes the damage such a checkout can do when it pushes.
