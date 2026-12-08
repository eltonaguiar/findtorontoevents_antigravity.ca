# PC-01: a degenerate row skipped its cost-basis disclosure

**Date:** 2026-12-08
**Gate:** `tools/check_cost_basis.py`
**Card:** t_fa65e85e

## What was broken

`tools/check_cost_basis.py` exited 1 on the merged tree, naming one row:

```
BLOCKED: 1 row(s) publish a statistic on a basis their declaration contradicts
  - PC-01: 43 trades carry no gross_pct, so the applied cost is not measurable,
    and the row does not say so (cost_basis.status=None)
```

The other eight rows with no `gross_pct` were tolerated because each carries
`evidence.cost_basis.status == "not_restatable_from_ledger"` with a reason.
PC-01 carried no `cost_basis` block at all.

Root cause: `strategy_hub.reclassify_from_trades()` runs the E0.3 degenerate-ledger
gate **before** the cost restatement and `continue`s on a degenerate row, so the
row never reached the `cost_basis_restate_row()` call that stamps
`evidence.cost_basis`. PC-01 is the only degenerate row on the board (43 trades,
6 distinct returns, `-5.2846` printed 20 times), so it alone published
`cost_basis.status=None`.

## Was PC-01 supposed to have `gross_pct`?

No. Its ledger (`tools/repro_stubs/ledger_backed_blank_codepath.py`) emits
`net_pct` only, and the row's own `px_source` records that `entry_px`/`exit_px`
were reconstructed *from* the recorded net return. Those prices therefore cannot
supply an independent `gross_pct`; recovering one would be circular. The honest
declaration is the one the other eight rows use: the applied cost is not
restatable from the ledger. The row already publishes no verdict
(`status: BLOCKED_ON_DATA`), so nothing was promoted on it.

## What changed

1. `tools/strategy_hub.py` - the degenerate early exit now stamps
   `evidence.cost_basis` / `evidence.cost_status` before it `continue`s. The
   ledger itself is not repriced (this branch must not re-price what the
   degenerate verdict was measured on); for a ledger with no `gross_pct`,
   `restate_row()` returns the trades byte-for-byte and only adds the
   disclosure. Rows that declare no cost still get `COST_UNDECLARED` instead of
   being silently passed.
2. `docs/strategy_hub/strategies_hub.json` - PC-01 only, the same block the
   emitter produces for the eight tolerated rows. Diff is one JSON block; the
   artifact is not regenerated elsewhere.
3. `tools/check_cost_basis.py` - `--report PATH` writes the JSON report even on
   failure, `--github` emits a `::warning` annotation per blocked row naming it,
   and the report carries a `blocked_rows` id list. Before this, the CI step's
   annotation said only "found rows", which is indistinguishable from a PR
   regression and forced a log fetch to learn the row id.
4. `.github/workflows/ci-tests.yml` - the report-only step now runs with
   `--github --report cost_basis_blocked_rows.json`, and that report is
   uploaded as the `cost-basis-blocked-rows` artifact (`if: always()`).

## Verification

```
$ python tools/check_cost_basis.py
cost basis: 237 row(s) with trades | 182 verified at their declared cost | 55 unverifiable (no gross_pct)
  unverifiable: PC-01 (gross_pct absent on 43/43 trades - the applied cost is not measurable)
  ...
OK: every measured row's statistics are on its declared cost basis
$ echo $?
0
```

- `tests/test_hub_degenerate_and_price_gates.py::test_reclassify_stamps_the_cost_disclosure_on_a_degenerate_row`
  fails on the pre-fix `strategy_hub.py` with `KeyError: 'cost_basis'` and passes
  with the fix; it also runs the real `check()` over the row and asserts zero
  violations.
- `tests/test_cost_basis.py::test_cli_writes_a_blocked_rows_report_and_names_the_row`
  pins the CLI contract: exit 1, report written, annotation names `R-1`.
- Both files: 38 passed.

## Note on the CI red (the card's premise)

The `Declared cost is the basis...` step is **report-only**:
`continue-on-error: true` plus an unconditional `exit 0`. It contributes a
warning annotation, never a job failure. Run 48067729868 (`CI Tests` #4258) failed
at **step 12, `Run all tests (gating - known-drift quarantined)`**, and the
cost-basis step emitted only a warning. The same step-12 failure appears on
unrelated PR runs (#4259, #4260). So the cost-basis gate was *red when run
directly* (fixed here) but was not what turned those jobs red; the gating pytest
suite is a separate, still-open failure.
