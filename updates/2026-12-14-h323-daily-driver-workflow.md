# 2026-12-14 H-323 daily driver workflow

## What was missing
The H-323 pre-registration (2026-12-13) froze a rule, built
`tools/equity_mr3d_forward.py`, and added 30 offline tests — but **no workflow
executed it**. The clock opened 2026-12-14 and nothing ran, so the refutation
test was silently not collecting entries.

## What changed
- New `.github/workflows/h323-equity-forward-driver.yml`: runs weekdays at
  21:30 UTC (16:30 EST, after close). Screens with `--fetch` using the
  `config/equity_universe.csv` universe (include=true), writes entries to
  `state/h323/entries_<as-of>.json`, runs the offline suite first, and commits
  via `safe_push.sh`. Manual `workflow_dispatch` with optional `as_of` and a
  `force` override.
- No strategy code touched; the frozen rule and kill boundary are unchanged.

## Verification
- `pytest -q tests/test_equity_mr3d_forward.py` → **30 passed** (offline).
- Workflow YAML parses.
- First decision date: the last completed session before the open
  (2026-12-11). The first scheduled run (2026-12-15, after the 12-14 close)
  will screen 2026-12-14 and emit `entries_2026-12-14.json`.

## Why this is safe
The harness has no PROMOTE path; `SURVIVE` is documented as not-a-promotion.
The workflow only records entries; the verdict remains gated on the ledger and
the kill rule in the harness.
