# PR #1341: re-pin the artifact inventory and the `*_same_window` inventory

**Date:** 2026-12-04
**Branch:** `buffy/hourly-edge-lab-20261202` (PR #1341)
**Commit:** re-pin only — no production code changed.

## What was broken

`test (3.11)` and `test (3.12)` went red on PR #1341 with four failures, all from
two repo tripwires that count committed artifacts:

```
AssertionError: 386 committed `reports/*.json` artifacts (source: git ls-files), pinned 385.
AssertionError: PARSED_ARTIFACT_COUNT (385) does not equal the committed inventory size (386).
AssertionError: The set of `*_same_window` labels in reports/*.json changed.
  benchmark_l... : 2 vs 1   (hypothesis_registry.json: {'no_artifact_window': 2} vs 1)
```

Both tripwires did their job. Neither indicates a defect in the branch's logic —
each is an inventory that moved because something legitimate landed on this
branch, and the pin is there to force a human to say so out loud.

### Cause 1 — one new committed artifact (`385 -> 386`)

`reports/cross_book_compare_2026-12-02.json` is the hourly edge lab's cross-book
comparison output. Comparing committed top-level `reports/*.json` names on
`origin/main` against this branch's tip returns exactly that one file and
nothing removed:

| tree | top-level committed `reports/*.json` |
|---|---|
| `origin/main` | 385 |
| `origin/buffy/hourly-edge-lab-20261202` | 386 |

Main had itself already moved this pin `383 -> 385` in `c6822e408a9d`
("ci: re-pin artifact inventory to 385; inject deterministic clock in peer-sweep
test"). 386 is that pin plus the single artifact only this branch carries.

### Cause 2 — one new `*_same_window` label (`76 -> 77`)

The registry union merge on this branch (documented in
`updates/2026-12-04-pr1341-registry-union-merge.md`) brought in H-201's
`result.MEGA_10_same_window` alongside the pre-existing H-230 defect descriptor
string, so `reports/hypothesis_registry.json` now holds two keys containing
`same_window` instead of one.

The new key is a bare float copied from the h236 artifact and carries no window
field of its own, so it classifies as `no_artifact_window` — the same bucket the
80 other unverifiable labels sit in (72 ledger labels + 1 memecoin baseline +
H-230's descriptor + this one). It was **not** moved into a checkable bucket,
and `PINNED_VIOLATIONS` is untouched: the fx_carry mismatch is still the only
pinned violation.

## What changed

`tests/test_reports_json_parseable.py`
- `PARSED_ARTIFACT_COUNT = 385 -> 386`, with the reason and the main-side history
  recorded in the comment above it.

`tests/test_same_window_labels.py`
- `SAME_WINDOW_INVENTORY["hypothesis_registry.json"] = 1 -> 2`.
- `LABEL_CHECKABILITY["hypothesis_registry.json"] = {NO_ARTIFACT_WINDOW: 1} -> 2`.
- The partition assertion `== 76 -> == 77`, and `outside_test_2 == 75 -> 76`.
- Docstring arithmetic updated (76 of 77 keys, 75 unverifiable, "adding a 78th").

No assertion was weakened, no test skipped, no artifact quarantined, and no
count was lowered. Every change raises a pin to the newly measured value and
names the artifact that moved it.

## How it was verified

```
cd /tmp/pin-fix   # clean worktree at origin/buffy/hourly-edge-lab-20261202
python3 -m pytest tests/test_reports_json_parseable.py tests/test_same_window_labels.py -q
...............                                                          [100%]
15 passed in 0.58s
```

The pre-fix run of the same command was `4 failed, 11 passed`, and the four
failures were exactly the two causes above. Both guards' own anti-vacuity
assertions still hold: test 2 still checks exactly 1 label (`checkable == 1`),
and the four checkability buckets still partition the 77-label inventory.
