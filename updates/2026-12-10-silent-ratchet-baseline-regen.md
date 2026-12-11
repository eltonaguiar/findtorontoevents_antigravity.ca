# silent-step ratchet: regenerate the baseline (190 → 144 pins, 46 stale removed) — closes #2043

**Date:** 2026-12-10

## State when I picked this up

Issue #2043 reported two problems. Checking `main` first rather than trusting the report:

```
python3 tools/silent_continue_on_error.py --root .github/workflows     --baseline docs/silent_continue_on_error_baseline.json --verify
  silent-continue-on-error: 144 silent, 40 annotating (184 total), baseline 190
  [notice] baseline has 46 entries that no longer match a silent step
  exit 0
```

So **half of the issue was already fixed**: `silence_key()` keys on the step *name* now, not `enumerate()`'s index, and the gate exits 0 on `main`.
The half that remained is the one that burns the signal — 46 of the 190 pins point at steps that are no longer silent, so the baseline budgets
46 steps of debt that has since been repaid.

## What this changes

`docs/silent_continue_on_error_baseline.json` regenerated from the tool's own `scan()`: **144 pins, exactly the 144 silent steps that exist**.

## Verification, including the part that matters

| check | result |
|---|---|
| `--verify` on main with the new baseline | `144 silent, 40 annotating (184 total), baseline 144` — **rc 0**, **0 stale lines** |
| add a NEW silent step (fixture workflow, `continue-on-error: true`) | `145 silent …` — **rc 1**, the fixture file is named in the error |
| **insert** a harmless step above pinned ones in `ab_analysis.yml` | **rc 0, 0 errors** — no phantom "new" entries |

The third row is the acceptance test for the positional problem #2043 described: name-keying means an insertion no longer re-keys everything below it.
The second row is the counter-test that matters just as much — a tightening that stops the ratchet biting would be worthless, and it still bites.

## Why a baseline reset is right here

A ratchet that is permanently red has no signal left; the issue records that its failure was being ignored. Resetting to the true current count of
144 removes only pins for steps that are no longer silent, so the ceiling is strictly lower than before. Nothing that is silent today becomes
unbudgeted.
