# `main` was red: two tests pinned a retry count that #1400 changed

## What was broken

`CI Tests` has been failing **on `main`** since 04:28Z (runs `47266876690`, `47267244627`), and every open PR inherited the same red gating check.

```
FAILED tests/test_safe_commit_push.py::test_retry_exhaustion_is_failure - assert 0 != 0
FAILED tests/test_safe_commit_push.py::test_successful_repush_must_reach_remote - assert 8 == 5
= 2 failed, 8781 passed, 67 skipped, 87 deselected, 2 xfailed in 280.55s =
```

Cause: #1400 changed `safe_commit_push.sh`'s default from 5 push attempts to 8 (`MAX_RETRIES=${SAFE_COMMIT_MAX_RETRIES:-8}`) and added jitter/backoff. Two tests still assumed 5:

- `test_retry_exhaustion_is_failure` rejected only 5 pushes (`rejects=5`) and asserted exhaustion. With 8 attempts, push 6 **succeeded**, so the helper correctly exited 0 and the test's `assert result.returncode != 0` failed.
- `test_successful_repush_must_reach_remote` asserted `pushes == 5`; the helper made 8 attempts.

The helper behaved correctly in both cases. The tests encoded a constant instead of the behaviour they exist to protect.

## What changed

`tests/test_safe_commit_push.py` only — no production code touched.

- New `default_max_retries()` reads `MAX_RETRIES=${SAFE_COMMIT_MAX_RETRIES:-N}` out of the script, so the tests follow the script's default instead of hard-coding it.
- `test_retry_exhaustion_is_failure` now rejects **every** attempt (`rejects=limit`) so it tests exhaustion rather than "rejects fewer than the limit" — the distinction that let this rot.
- `test_successful_repush_must_reach_remote` asserts `pushes == limit` and documents why a false-success push must be retried to the limit.

## Verification

```
$ python3 -m pytest tests/test_safe_commit_push.py -q
20 passed
```

(was `2 failed, 18 passed` before the change, reproduced locally against `origin/main`)

The full gating suite is `test (3.11)` / `test (3.12)` on this PR — that is the check that was red on `main`, so a green run here is the direct proof.

## Note

This is why the two bump PRs (#1404, #1405) had red `test (3.11)/(3.12)`: they did not cause it. Worth knowing for the #1389 audit — a red gating check on `main` is the state that pushes people toward `[skip ci]`, which AGENTS.md explicitly restricts.
