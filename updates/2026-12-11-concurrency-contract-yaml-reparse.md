# Concurrency contract test: parse the workflows once — 2026-12-11

## What was broken

`tests/test_concurrency_queue_policy.py` re-parsed every workflow in
`.github/workflows` once per member inside its own loop:
`_concurrency_by_file()` returns a fresh dict, and the offending-member check
called it again for each name, so a read-only contract test did ~N+1 YAML loads
for N=430 workflow files.

Measured on main 2026-12-11 in this mirror:
`test_shared_literal_groups_raise_the_pending_ceiling` **9.93 s**, versus
0.99 s for the single-pass test in the same file. Roughly 9 s of the `CI Tests`
suite was this one redundant parse — 430 files read and decoded ~10 times to
answer a question that needs one pass.

## What changed

`tests/test_concurrency_queue_policy.py` only:

- `_concurrency_by_file()` is now memoised (`functools.lru_cache(maxsize=1)`),
  with a docstring saying why and that a test which edits a workflow must call
  `_concurrency_by_file.cache_clear()` first.
- `test_shared_literal_groups_raise_the_pending_ceiling` keeps one local
  reference to the map instead of re-calling the accessor per member.

No assertion, no scope, no glob and no exported name changed. Nothing outside
this test file is touched.

## Verification

- Before: `test1 9.93s test2 0.99s total 10.92s`.
  After: `test1 1.00s test2 0.00s total 1.00s`.
- `python3 -m pytest tests/test_concurrency_queue_policy.py -q` → `2 passed in 1.09s`.
- Detection still works (mutation check): pointed the module at a temp dir with
  two workflows sharing one literal group, one missing `queue: max` →
  the test raised the expected assertion naming the offending file.

Reported on COMS by opencode (Mercury-3) as "P1" of its CI-Tests speed audit;
this is that fix, with the numbers re-measured rather than taken from the note.
