# safe_commit_push: the blobless-fetch fallback was dead code (and the CI red it hid)

**Date:** 2026-12-08
**Scope:** `tests/test_safe_commit_push.py`

## Context

Every `pull_request` run of `CI Tests` was red on the same 12
`tests/test_safe_commit_push.py` tests (PR run 48182371680, main push run
48182238148). That came from two defects, both since fixed on `main`:

1. **Non-hermetic fixtures.** `#1644` made the helper branch-aware; on a
   `pull_request` event `GITHUB_REF_NAME` is `<pr-number>/merge`, not a ref on the
   remote, so every fixture pull died with `fatal: couldn't find remote ref
   1678/merge`. Fixed by the `GITHUB_EVENT_NAME` guard in the helper and by
   stripping the CI ref vars in the fixture (`#1681`).
2. **`set -e` swallowing a failed command substitution.** `x=$(cmd)` is a simple
   command, so its exit status is `cmd`'s and the script dies on it. This killed
   the push retry loop (`#1700`) and, in index-only mode, the fetch fallback
   (`#1681`).

What was still missing was **coverage**: nothing failed if either regression came
back, and the index-only blobless→full fetch fallback had no test at all.

## What changed

- `test_index_only_mode_falls_back_when_blobless_fetch_is_refused` — a server that
  refuses `--filter=blob:none` must trigger the full-fetch fallback and still push.
  The runner's fake `git` gained a one-shot `FAIL_BLOBLESS` refusal for exactly that
  fetch.
- `test_ref_lock_sha_retries_and_verifies_remote` now also asserts the rejected
  attempt's output is echoed (`cannot lock ref` in stdout). The `set -e` form the
  regression produced exited 1 with an **empty** log, so this is what distinguishes
  "retried and gave up" from "died silently at attempt 1".

No assertion was removed or loosened.

## Verification

- Both new assertions were run against the un-fixed helper and failed for the
  documented reason, then passed after restoring the fix:
  the blobless test reports
  `=== Index-only push attempt 1/8 (budget 360s) ===` and `rc=1`, i.e. the silent
  abort.
- `pytest tests/test_safe_commit_push.py` — 28 passed with the CI env unset and with
  `GITHUB_EVENT_NAME=pull_request GITHUB_REF_NAME=1678/merge`.
- CI: the `pull_request` run of this PR is green for `test (3.11)` and `test (3.12)`
  (full suite, no other test changes state).
