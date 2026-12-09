# 2026-12-08 — Protected Path Guard now diffs from the merge-base

## What was broken

`Protected Path Guard` judged `pull_request.base.sha .. pull_request.head.sha`.
`base.sha` is the **tip of the base branch**, not the point the PR forked from,
and it keeps moving while the PR is open. A branch that forked an hour ago is
therefore diffed against a `main` that has since gained files, and every file
`main` gained looks **deleted by the branch**.

Live evidence: run `47881516576` (PR #1549) reported **13 phantom deletions** on a
branch that had deleted nothing. Every path was one `main` had added after the
fork, so the guard was reporting main's own work as the branch's data loss.

## What changed

**`.github/workflows/protected-path-guard.yml`** — the range step resolves the
**merge-base** and passes that as the base:

1. `git merge-base "$event_base" "$head"` first;
2. fallback to the compare API (`/repos/{repo}/compare/{base}...{head}` →
   `.merge_base_commit.sha`), which is exact and needs neither ancestry nor a
   deep clone of a 371k-commit repo;
3. a `::warning::` and the base tip when neither answers, so an unresolvable fork
   point is visible rather than silent.

This chains with what main already does: the checkout pins
`ref: ${{ github.event.pull_request.head.sha }}`, so the head side is always in
the tree (see `HeadMissingError` below), and the range step now also makes the
*base* side correct.

**`tools/protected_path_guard.py`** — `evaluate()` re-anchors itself whenever
`--base` is not an ancestor of `--head`, so the fix is not limited to CI: a
hand-run `--base origin/main` or a stale local branch gets the same answer. New
helpers:

* `is_ancestor()` → `True` / `False` / **`None`** (unknown), mapping
  `git merge-base --is-ancestor` exit `0` / `1` / `128`. Collapsing "cannot tell"
  into "not an ancestor" is what would make a shallow checkout re-anchor on a
  base it cannot resolve;
* `resolve_merge_base()` → the fork point, or `None`;
* `git_soft()` → a `git()` whose failure is an answer rather than an exception.

`evaluate()` now returns `(violations, used, skipped, anchored)` and the anchor is
printed on every run:

```
PROTECTED PATH GUARD: base <sha> is not an ancestor of head, so the range is
anchored at its merge-base <sha>
```

`--no-merge-base` judges the range exactly as passed — it demonstrates the old
behaviour, which is how the regression test pins the bug.

## Preserved from main: `HeadMissingError`

Main fails closed (exit 2) when `head` is not in the checkout, because the first
version of the tool treated that as "undecidable" and exited 0 *having checked
nothing*. That behaviour is unchanged, and a test now protects it from this
change too.

## A stale-copy incident worth recording

The first version of this branch was built from a **working-tree** copy of the
file rather than from `origin/main`, and so silently **reverted** two upstream
fixes: `actions/checkout@v4` (main had moved to `v6`, the fleet floor enforced by
`tests/test_action_pin_baseline.py`) and the `HeadMissingError` contract above.
CI caught the pin revert; the diff against `origin/main` caught the behavioural
one. Both were restored from `origin/main` and this change was re-applied on top,
which is why the diff for these three files is now additive. Lesson: copy from
`origin/main`, never from a working tree that may lag — the repo's own
`feedback-silent-file-revert-pattern` note exists for this.

## Verification

```
python3 tests/test_protected_path_guard.py    # 26 tests, OK
```

New cases in `MergeBaseTests`:

* `test_stale_branch_is_clean_and_names_the_anchor` — the stale branch is clean,
  says `anchored at its merge-base`, and does not mention the phantom path at all;
* `test_without_merge_base_the_phantom_is_reported` — `--no-merge-base` reports
  `updates/late-arrival.md` as a deletion (rc 1), pinning the bug;
* `test_re_anchoring_is_not_amnesty_for_the_branch_own_deletion` — a file present
  at the fork point that the branch deletes is **still** rc 1, and main's later
  addition is not reported;
* `test_ancestor_base_is_not_re_anchored` — the ordinary case is unchanged and
  makes no anchor claim;
* `test_missing_head_still_fails_closed` — rc 2, `cannot check this range`.

In CI on this PR, `guard` (Protected Path Guard) passes.
