# 2026-12-08 — Protected Path Guard now diffs from the merge-base

## What was broken

`Protected Path Guard` judged `pull_request.base.sha .. pull_request.head.sha`.
`base.sha` is the **tip of the base branch**, not the point the PR forked from,
and it keeps moving while the PR is open. So a branch that forked an hour ago is
diffed against a `main` that has since gained files, and every file `main` gained
looks **deleted by the branch**.

Live evidence: run `47881516576` (PR #1549) reported **13 phantom deletions** on a
branch that had deleted nothing; every path was one `main` had added after the
fork.

The previous mitigation was after-the-fact: `deletion_happened_in_range()` asked
whether any commit *inside* the range actually deleted the path, and reported the
rest as "missing from head but deleted by no commit in the range". That stops the
false failure, but the range is still wrong: the trailer scan
(`git log base..head`) also includes main's commits, and the run still prints a
list of paths that were never the branch's business.

## What changed

**`tools/protected_path_guard.py`**

* `evaluate()` re-anchors the range on the **merge-base of `--base` and `--head`**
  whenever `--base` is not an ancestor of `--head`. Diffed from the fork point the
  phantom path is not in the range at all, and `git log base..head` sees only the
  branch's own commits.
* New helpers with an explicit three-valued answer, so "cannot tell" is never
  collapsed into "not an ancestor":
  * `is_ancestor()` → `True` / `False` / `None`, mapping
    `git merge-base --is-ancestor` exit 0 / 1 / 128;
  * `resolve_merge_base()` → the fork point, or `None` when the history is too
    shallow to answer;
  * `git_soft()` → a `git()` whose failure is an answer rather than an exception.
* `evaluate()` now returns `(violations, used, skipped, unattributed, anchored)`
  and `main()` prints which anchor produced the verdict, every run:
  `base <sha> is not an ancestor of head, so the range is anchored at its merge-base <sha>`.
* `--no-merge-base` disables the re-anchor, for diagnosing what the un-anchored
  diff reports. A depth-1 checkout with no ancestry keeps the range as given and
  falls back to per-commit attribution, exactly as before.

**`.github/workflows/protected-path-guard.yml`**

A depth-1 checkout has no ancestry, so the tool cannot compute a merge-base in
CI unless the step makes it possible. The range step now:

1. fetches `pull_request.head.sha` at depth 1 — it was not fetched at all before,
   so a PR run could skip with "head commit is not in this checkout";
2. tries `git merge-base "$event_base" "$head"` locally;
3. falls back to the compare API (`/compare/{base}...{head}` → `.merge_base_commit.sha`),
   which is exact and costs one call instead of a deep clone on a 371k-commit repo;
4. warns and passes the base tip through when neither works, where the tool's
   per-commit attribution still prevents a false failure.

## Verification

```
python3 tests/test_protected_path_guard.py    # 21 tests, OK
```

New/updated cases in `UnattributedDeletionTests`:

* `test_stale_branch_diffs_from_the_fork_point` — the stale-branch case is clean,
  says `anchored at its merge-base`, and **does not mention** the phantom path at
  all (previously it was listed as "deleted by no commit in the range");
* `test_no_merge_base_flag_reproduces_the_un_anchored_diff` — `--no-merge-base`
  restores the old output, so the difference is visible and testable;
* `test_strict_without_merge_base_restores_the_old_failure` — the old strict
  behaviour still exists behind the flag;
* `test_re_anchoring_is_not_amnesty_for_the_branch_own_deletion` — a file present
  at the fork point that the branch then deletes is **still** rc 1, and `main`'s
  later addition is not reported. Re-anchoring must not buy amnesty.

One test premise was wrong and was corrected rather than the code: a file the
branch both adds and deletes *inside* the range is a net no-op in `base..head` and
is correctly clean. The regression test now creates the file at the fork point
first.
