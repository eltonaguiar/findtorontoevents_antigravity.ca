# Tighten the literal-secret baseline: 83 → 78 (5 literals removed, 2 files clean)

**Date:** 2026-12-10

`tools/check_literal_secrets.py` freezes today's literal credentials and fails on anything added later. A ratchet that only ever holds a **ceiling**
is not a ratchet: the baseline sat at 83 occurrences across 21 entries while the tree now contains 78 across 19, so five real literals could
reappear without the gate noticing.

`--tighten` reports entries that vanished entirely — it does **not** report per-entry shrinkage, so the five reclaimed occurrences were invisible:

```
removed entirely:
  rapid-validation-CLAUDECODE_Feb152026.yml  url:key
  torontoevent-rapid-validation.yml          url:key
shrunk:
  sports-betting-refresh.yml  url:key  17 -> 16
```

Both removed entries are the `?key=` occurrences in the two rapid-validation workflows, which is consistent with the work done on them today.

## What changed

`fixes/literal_secrets_baseline.json` rewritten from the tool's own `scan()` output — 19 entries, 78 occurrences — so the gate now fails if **any**
of those literals grows back, including the four that had been hiding in the ceiling.

## Verification

```
python tools/check_literal_secrets.py --root .
  literal credentials in workflows: 78 (baseline 78)
  no new literal credentials                      rc=0
python tools/check_literal_secrets.py --self-test
  self-test OK: baseline passes, new/grown/url literals fail, removals reported   rc=0
```

The gate is strictly stronger than before: same set of files, exact counts, no slack. No workflow was modified.

## Gap worth noting in the tool

`--tighten` prints only fully-absent entries. Shrinkage (a file that went 17 → 16) is silent, so the baseline drifts upward in slack every time
someone fixes a literal without regenerating it. Rewriting from `scan()` is the reliable way; the tool could do this itself with a `--rewrite` flag.
