# Registry id collisions H-243..H-247 resolved (2026-12-04)

Status: **fixed, verified, PAPER ONLY**. No strategy verdict changes. No published id renumbered.

## What was broken

`reports/hypothesis_registry.json` carried five ids twice. A lookup by id returns
whichever entry comes first, so the later entry's measurement and verdict vanish from
every reader that resolves by id, while the JSON still looks complete.

The two sides of each collision:

| id | 2026-11-23 entry (kept) | 2026-12-04 entry (renamed) |
|----|------------------------|---------------------------|
| H-243 | `funding_carry`, PENDING | `funding_rate_arb`, PRE_REGISTERED, `_merged_from: investment_hub_bridge` |
| H-244 | `pairs_trading`, PENDING | `pairs_trading`, PRE_REGISTERED (bridge) |
| H-245 | `value_quality`, PENDING | `betting_against_beta`, PRE_REGISTERED (bridge) |
| H-246 | `value_quality`, PENDING | `quality_minus_junk`, PRE_REGISTERED (bridge) |
| H-247 | `mean_reversion`, PENDING | `flash_crash_reversal`, PRE_REGISTERED (bridge) |

Root cause: the Investment Hub bridge minted sequential `H-nnn` ids without checking
which ids already existed. Both sides describe the same five Investment Hub claims, so
this was a duplicate *registration*, not two distinct hypotheses fighting for a number.

The earlier `tests/test_hypothesis_registry_ids.py` could not fix this: renumbering a
published id would break the reports that cite it, so it froze the five as
`KNOWN_COLLISIONS` and only stopped the set from growing.

## What changed

1. **The 2026-12-04 bridge copies renamed to `IH-01`..`IH-05`** — the handles the
   Strategy Hub **already publishes** for exactly these five strategies
   (`docs/strategy_hub/submissions/buffy.json`: `IH-01 funding_rate_arb`,
   `IH-02 pairs_trading`, `IH-03 betting_against_beta`, `IH-04 quality_minus_junk`,
   `IH-05 flash_crash_reversal`). Each record keeps `renumbered_from`, `renumbered_at`
   and a `renumber_note` explaining the move, so the old handle is still discoverable.
   No new `H-nnn` number is invented and no id cited by a report changes: the
   2026-11-23 pre-registration keeps `H-243`..`H-247`, which is what
   `reports/prereg_H243_H247_2026-11-23.json`, `reports/dsr_conformance_2026-11-23.{md,json}`
   and `reports/N_4987_RECONCILIATION_2026-11-23.md` cite.
2. **`KNOWN_COLLISIONS` is now empty.** The gate fails on *any* duplicate id, and
   `test_known_collisions_still_exist` now guarantees the allowlist cannot rot back in.

## Second fix in the same commit: a crashed measurement rule must not vanish

`tools/registry_measure.py` runs ~44 registry rules and catches per-rule exceptions so
one broken rule cannot kill the batch - but the handler only printed the error and did
`continue`. The rule then appeared in neither `rules` nor `blocked`, so:

* its hub row silently kept the hand-written `evidence: {n: 0, "not yet measured"}`, and
* a **crashed** rule was indistinguishable from a rule that legitimately produced
  **no trades** (e.g. `CR-04`, whose 2-ATR daily gap never fires on 24/7 crypto).

The handler now records `{asset_class, name, error}` under a new `errors` block in the
ledger and prints a `WARN: N rule(s) raised ...` line naming them, so a missing row is
diagnosable from the artefact instead of invisible.

## How it was verified

```
python3 -m py_compile tools/registry_measure.py /tmp/c/test_ids.py        # OK
HYPOTHESIS_REGISTRY=<patched registry> python3 -m pytest tests/test_hypothesis_registry_ids.py -q
4 passed
```

Registry invariants checked on the patched file: **217 entries, zero duplicate ids**
(was 217 entries / 5 duplicates). `diff` against `origin/main` is 37 lines and touches
only the five records - the file is re-serialised with the same `indent=4,
ensure_ascii=True` settings it already used, so no unrelated reflow.

## Not fixed / still open

* `H-304`/`H-305` numbering is unaffected; the next free `H-nnn` is still `H-306`.
* The bridge that minted the colliding ids is **not in this repo** (no `.py` contains
  `_merged_from: investment_hub_bridge`), so the allocator itself could not be patched.
  Any re-run of that bridge must check existing ids first - the guard test now fails CI
  if it does not.
* The five `IH-*` handles are pre-registered, not measured; `IH-01`/`IH-03`/`IH-04` need
  funding / cross-sectional beta / fundamentals feeds that the daily panel does not carry.
