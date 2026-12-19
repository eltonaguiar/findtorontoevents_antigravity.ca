# Forward-only gate for the money-ready verdict (2026-12-19)

## What was broken

`at_pick_outcomes.forward_test_only` marks pick resolutions measured in the
forward lane (never sized). Two holes:

1. The resolver never persisted the flag (`outcome_resolver.py` UPSERT omitted
   it) - fixed in PR #2488.
2. Even after the flag existed in the table, **no gate consumed it**:
   `alpha_engine/money_ready_verdict.py` computed per-class verdicts from
   mixed rows with no notion of forward-only. A class could be labelled
   MONEY_READY on resolutions that were never forward-only.

## What changed

- `_forward_only_census(asset_class)`: counts clean `at_pick_outcomes` rows
  (WON/LOST, pnl present, `resolved_at` present, no `backfill_*` resolver
  label - the same quarantine predicate as the sleeve query) and how many are
  `forward_test_only`. Returns None on any DB error (fail-open).
- `_verdict(..., forward_only_ok=...)`: new monotone-conservative gate.
  Enforced by default (`MONEY_READY_FORWARD_ONLY_GATE=0` for shadow). Only an
  explicit False (census ran, `n_forward < MIN_N_CLASS`) downgrades
  MONEY_READY -> NOT_READY. None (CI mode / DB unavailable) never blocks.
- The verdict payload now stamps `forward_only_n`, `forward_only_clean_n`,
  `forward_only_ok`, `forward_only_gate`.

Measured 2026-12-19: `forward_test_only` is 0 on all 28,724 clean resolved
rows, so every class is correctly held at NOT_READY until forward rows exist.

## How it was verified

- `tests/test_money_ready_forward_only_gate.py`: 6 tests - enforced blocks
  MONEY_READY with forward_only_ok=False; shadow mode allows it; None fails
  open; True allows; census returns None when the DB is unavailable.
- `tests/test_money_ready_verdict.py`: existing suite still passes (the
  fixture holds the new gate in shadow alongside the FDR/single-source gates
  it already isolates).
