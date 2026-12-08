# `safe_commit_push` treated a PR ref as a branch — reddening CI on every PR

**Date:** 2026-12-08
**Blocks:** `CI Tests` on **every** pull request

## What broke

```
tests/test_safe_commit_push.py::test_ref_lock_sha_retries_and_verifies_remote[401] FAILED
tests/test_safe_commit_push.py::test_ref_lock_sha_retries_and_verifies_remote[403] FAILED
E   fatal: couldn't find remote ref 1685/merge
E   Rebase failed or timed out, trying merge strategy...
```

Both helpers derive their target from the event environment:

```sh
TARGET_BRANCH="${SAFE_PUSH_BRANCH:-${GITHUB_REF_NAME:-main}}"
```

On a `pull_request` run `GITHUB_REF_NAME` is **`1685/merge`** (or `<n>/head`) — not a
branch. The helper then ran `git ls-remote origin refs/heads/1685/merge`, failed, burned
its retry budget (~360 s) and reported a push failure. It also explains why CI Tests was
red on PRs that changed nothing related.

## Fix

Both `safe_commit_push.sh` and `safe_push.sh` now detect a PR-shaped ref:

* on a `pull_request`/`pull_request_target` event → **skip the push with a notice**;
  a PR must never publish onto its base branch, and the scheduled/push callers (the ones
  that really publish) always see a branch name here;
* otherwise (e.g. a `workflow_dispatch` run started from a PR branch) → fall back to
  `GITHUB_BASE_REF`, then `main`, and say so in the log.

## Test hygiene

`tests/test_safe_commit_push.py` passed `os.environ` straight through, so the runner's
own `GITHUB_REF_NAME=<n>/merge` leaked into the subject process and made tests that are
about retry/verify logic fail for an unrelated reason. The fixture now clears the ref
environment, and a new test drives the PR-ref path explicitly:

`test_pr_ref_is_not_treated_as_a_branch` asserts exit 0, the notice, and that the remote
branch head does **not** move.

## Verification

```
bash -n .github/scripts/safe_commit_push.sh   # OK
bash -n .github/scripts/safe_push.sh          # OK
pytest tests/test_safe_commit_push.py::test_pr_ref_is_not_treated_as_a_branch   # passed
```

Measured in a Linux clone (`~/gha_review`, ext4): the new test passes, and the two
ref-lock tests fail **identically with the pre-change scripts**, so their residual
failure is that environment's git behaviour, not this change. CI is the arbiter for that
pair.
