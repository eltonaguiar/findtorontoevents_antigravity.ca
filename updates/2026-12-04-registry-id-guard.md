# Registry id collisions now fail CI instead of silently dropping entries

**Date:** 2026-12-04
**Files:** `tests/test_hypothesis_registry_ids.py`, `.github/workflows/hypothesis-registry-guard.yml`

## What was broken

A hypothesis id is the handle every report, ledger row and verdict points at. When two
entries share one, a lookup by id returns whichever comes first: the second entry's
measurement and verdict disappear from every downstream reader while the JSON still
looks complete.

This is not hypothetical. On 2026-12-04 an FX hypothesis was written as `H-303` — an id
already owned by another agent's equity entry — and the FX pre-registration effectively
never landed. The collision was only noticed by hand, when the merge produced an entry
that no longer matched its own measurement.

The registry also carries five older collisions: `H-243` … `H-247` each appear twice.

## What changed

`tests/test_hypothesis_registry_ids.py` — four checks:

- `test_no_new_duplicate_ids` — fails on any duplicated id that is not in
  `KNOWN_COLLISIONS`.
- `test_known_collisions_still_exist` — fails if an allowlisted id stops being duplicated,
  so the freeze list cannot silently rot into decoration.
- `test_ids_are_well_formed` — ids must be non-empty and whitespace-free.
- `test_registry_exists`.

`H-243`…`H-247` are **frozen, not blessed**: renumbering published ids would break the
reports that cite them, so fixing those five is a separate deliberate task. The gate's
job is to stop the set from growing.

`.github/workflows/hypothesis-registry-guard.yml` runs the test on any change to the
registry (push, PR, or manual dispatch), installing `pytest` explicitly — the runner image
has none, and without it the job fails on `No module named pytest` instead of on the
registry (the same trap that broke the first panel-filename-guard runs).

The registry path is overridable with `HYPOTHESIS_REGISTRY` so the gate can be pointed at
a specific blob.

## Verified

- `HYPOTHESIS_REGISTRY=/tmp/regtest/reports/hypothesis_registry.json python3 -m pytest
  tests/test_hypothesis_registry_ids.py -q` → **4 passed** against main's registry
  (216 entries + H-305).
- The first cut rejected ids longer than 32 characters and flagged 27 legitimate
  `H-20260612-<family>_v2` handles — that run is red and is superseded by commit
  `d2e5b214cb79`; `hypothesis-registry-guard` run `47350175399` is **success**.
