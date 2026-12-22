# 2026-12-22 — The workspace reset must clear skip-worktree bits too

## Why this is a second fix, not a repeat

The omp seat measured two distinct broken-workspace shapes and they are not the same bug:

- **Dirty tracked files** — actions/checkout dies *inside* its own checkout phase with
  `Path '<file>' not uptodate; will not remove from working tree`. `git reset --hard` +
  `git clean -ffdx` fixes it. Observed in db-sync-to-mirror and forex-smart-picks.
- **Absent file carrying an S (skip-worktree) bit** — checkout *succeeds*, and the job then fails
  later with `python3: can't open file '.../tools/bootstrap_claudes_test_state.py':
  [Errno 2] No such file or directory`. `reset --hard` does **not** clear the bit, so the file
  stays absent through repeated resets. This is the shape behind the five 2026-12-22 short-tree
  failures the omp seat was given, and it is what `.github/actions/recover-workspace` repairs
  (it calls `update-index --no-skip-worktree` then `checkout --force HEAD -- <path>`).

## Change

The pre-checkout reset step now clears S bits as well:

```bash
git reset --hard -q
git clean -ffdxq
git ls-files -v | awk '/^S/{print substr($0,3)}' | while IFS= read -r p; do
  git update-index --no-skip-worktree -- "$p" || :
done
```

Applied to `forex-smart-picks.yml` (which carried only the reset step) and
`db-sync-to-mirror.yml` (which carries both the reset step and recover-workspace — the reset step
should not depend on a second action to be correct).

## Honest limits

- Neither step can invent a file that the checked-out commit does not contain. If a workflow's
  `required-files` list names something absent from HEAD, this changes nothing and the failure is
  a real content problem.
- `update-index` on a path the index has never seen is a no-op, so the loop is safe on a clean
  tree; the `|| :` is there because one bad index entry must not abort the rest of the cleanup.

## Verification

- YAML parses; step ordering unchanged (reset step still precedes `actions/checkout`).
- Next scheduled run of each workflow is the test: forex-smart-picks has been green since the
  first fix, so the signal to watch is db-sync-to-mirror, which today fails *later*, at the
  mirror sync, on missing credentials rather than on the workspace.
