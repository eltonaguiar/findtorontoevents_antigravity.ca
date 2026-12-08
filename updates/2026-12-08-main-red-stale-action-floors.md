# main was red: stale action floors after merging #1598 / #1599

**Date:** 2026-12-08
**Severity:** main-branch breakage — every PR that merged main inherited the failure
**Affected check:** `ci-tests.yml` → `test (3.11)` and `test (3.12)`

## What was broken

`tests/test_action_pin_baseline.py::test_floor_tracks_the_highest_major_in_use` failed on
`main`:

```
actions/cache: floor v5 but v6 is in use - raise MIN_MAJOR['actions/cache'] to 6
actions/github-script: floor v8 but v9 is in use - raise MIN_MAJOR['actions/github-script'] to 9
```

`MIN_MAJOR` in that file is the floor a pin may not fall below, and the test asserts the
floor never falls behind usage. Merging the two Dependabot PRs moved usage:

- **#1598** `actions/github-script` **v8 → v9**
- **#1599** `actions/cache` **v5 → v6**

The bumps changed `.github/workflows/**`; the floors that track them live in the test file
and were not part of those PRs, so `main` went red on both Python versions. Both merged PRs
were green when they landed — the failure only appears in the *combined* tree.

## Blast radius

Every open PR that merged `main` afterwards failed the same job for a reason unrelated to
its own change. Confirmed on four: #1610, #1623, #1597, #1637 — all showing exactly one
failing test, this one, with `10012 passed`.

## What was changed

`tests/test_action_pin_baseline.py`: raised the two floors to the majors actually in use.

```diff
-    "actions/cache": 5,               # 11 uses
+    "actions/cache": 6,               # 11 uses  (raised 2026-12-08: #1599 moved the fleet to v6)
-    "actions/github-script": 8,       # 6 uses
+    "actions/github-script": 9,       # 6 uses  (raised 2026-12-08: #1598 moved the fleet to v9)
```

The assertion was **not** relaxed. Raising the floor is the intended response: the test's
own message names the exact edit, and its docstring explains that the floor is an explicit
number on purpose, so a fleet-wide downgrade cannot lower its own guard.

## Verification

- Pristine `origin/main` before the fix: `1 failed, 8 passed` — reproduces.
- After the fix: `9 passed` for `tests/test_action_pin_baseline.py`.
- The fleet still uses v6/v9, so no workflow pin is below the raised floor.

## Why this is a separate PR and not part of #1619

#1619 (the pin-floor ratchet workflow) carries the identical floor raise, but it also
changes `workflow-lint.yml`. `main` should not stay red while an unrelated workflow change
waits for review. The two changes are textually identical, so whichever lands second
merges cleanly.

## Prevention

The Dependabot PRs could not have caught this: each was green against its own base, and the
floor lives one directory away from the thing it tracks. A follow-up worth considering is
running `tests/test_action_pin_baseline.py` in the Dependabot PR itself (path-filtered on
`.github/workflows/**`), which is what #1619 wires up in `workflow-lint.yml`.
