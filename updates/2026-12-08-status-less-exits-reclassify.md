# Closing the last two status-less exits in reclassify_from_trades()

**Date:** 2026-12-08
**Branch:** `hub-status-exits-221`
**Files:** `tools/strategy_hub.py`, `tests/test_hub_status_exits.py`,
`tools/check_gate_bypass.py`, `tests/test_hub_degenerate_and_price_gates.py`

`reclassify_from_trades()` re-derives every row's status from its own trades, so
an exit that `continue`s **without** assigning `s["status"]` leaves whatever the
submitter shipped (usually `CANDIDATE`) and skips everything after it: the
price-reproduction gate (E0.4), the deflated-Sharpe demotion and the ladder. PR
#1565 fixed the ordering of the degenerate gate and gave *that* exit a status;
two other exits were still unclassified.

## The two exits

| line (pre-change) | guard | what it did |
|---|---|---|
| 2326 | `except MissingCostError` | wrote `COST_UNDECLARED` + `cost_undeclared_reason` into `ev` and continued |
| 2339 | `if not nets:` | continued with nothing set at all |

Both now assign a terminal status:

- **Undeclared cost -> `BLOCKED_ON_DATA`.** `COST_UNDECLARED` stays a *reason key*
  (`evidence.cost_undeclared_reason`); it is not added to `STATUSES`. A missing
  declaration is data the hub does not have, which is exactly what
  `BLOCKED_ON_DATA` means on this board, so no third name was invented.
  `status_source` is `"cost basis undeclared"` and the note names the missing
  field.
- **Trades with no numeric `net_pct` -> `BLOCKED_ON_DATA`**, `status_source`
  `"trades carry no numeric net_pct"`: there is no n/mean/t/PF, no price check
  and no DSR to compute, so nothing may be published from the row.

### A withdrawal still outranks a gate

The exits leave before the status ladder and therefore before the block at the
end of the function that restores `status_submitted` for a withdrawn row. A new
`_withdrawn_status()` helper returns the row's own `ELIMINATED`/`RETIRED` from
either `status_submitted` (a later pass) or `status` (ingest), and **all three**
early exits - degenerate ledger, undeclared cost, no numeric net_pct - keep that
word instead of stamping `BLOCKED_ON_DATA`. The degenerate exit previously only
recognised `RETIRED`, so an `ELIMINATED` row that hit it was re-described as
data-blocked; no row on today's board does (0 rows hit any of the three exits).

### The reason never reached the row

`ev` is a **copy** of `s["evidence"]`, and both exits skip the later
`s["evidence"] = ev`. The `except` branch wrote `cost_undeclared_reason` into the
copy and threw it away, so even a row that hit the exit would not have carried
the explanation. Both exits now attach `ev` before leaving.

## The structural test

`tests/test_hub_status_exits.py` walks the AST of the real
`tools/strategy_hub.py`: for every `ast.Continue` inside
`reclassify_from_trades()` it looks at the statement list that *contains* it and
requires an earlier `s["status"] = ...` assignment **in that same list**. Nested
and sibling branches do not count, so the check cannot be satisfied by a status
assignment 60 lines up in a different branch (the indentation-blind lookback that
produced a false "classified" verdict before).

Proof the guard works, both ways:

- against `origin/main` before this change the walker reports the three exits at
  lines **2311, 2326, 2339**;
- adding a fresh `continue` with no status to the working file made the test
  fail with `status-less exit(s) ... at line(s) [2253]`, and reverting it made the
  suite pass again.

Behavioural tests cover the two paths directly: an undeclared cost and a
no-numeric-`net_pct` ledger must both come out `BLOCKED_ON_DATA` with the reason
on the published evidence; a `RETIRED` and an `ELIMINATED` row must keep their
withdrawal (including when only `status_submitted` carries it); and a dense
40-trade row must still reach the ladder.

One existing test needed a fixture correction:
`test_hub_degenerate_and_price_gates.py::test_reclassify_does_not_block_a_dense_row`
built a row with **no** `cost_bps_rt`, and asserted only `status != BLOCKED_ON_DATA`.
It passed because the row skipped the ladder entirely - i.e. on the bypass this
change closes. The fixture now declares a cost (20 bps), which is what the test
needs to reach the ladder and mean what it says.

## tools/check_gate_bypass.py

Artifact-level half of the same check, run against
`docs/strategy_hub/strategies_hub.json`:

1. every row's `status` is present and in `STATUSES`;
2. a row with trades reached the cost step (`cost_status` or
   `cost_undeclared_reason`) unless the degenerate gate blocked it before that
   step by design;
3. `cost_undeclared_reason` only on a `BLOCKED_ON_DATA`/`RETIRED` row with the
   matching `status_source`, and never next to a `cost_status`/`cost_basis`;
4. `status_source == "cost basis undeclared"` requires the reason;
5. trades with no numeric `net_pct` imply `BLOCKED_ON_DATA` with the matching
   source, and that source implies the trades really are non-numeric.

`--json` prints the split (rows, statuses, cost-undeclared vs not_restatable) next
to the verdict. Exit 0 on the rebuilt board; exit 1 on a crafted bad fixture that
carries a reason on a ranked row, non-numeric trades on a ranked row, and an
empty status.

## Live hub after the change

Rebuilt with `python tools/strategy_hub.py` on this branch (296 rows):

```
check_gate_bypass.py -> exit 0
296 row(s) | 233 with trades | 0 empty status | 0 cost undeclared | 54 not_restatable | 0 no numeric net_pct
statuses: ACCUMULATING 55, BLOCKED_ON_DATA 39, CANDIDATE 21, ELIMINATED 97,
          GATE 4, OBSERVE 70, QUARANTINED 4, RETIRED 6
```

The published artifact currently reads `55 not_restatable`; the one-row move is
**PC-01 only**, and it is #1565's doing, not this change: the degenerate gate now
runs before the cost restatement, so PC-01 no longer carries a `cost_status` at
all (`BLOCKED_ON_DATA` / `degenerate ledger` either way). `FX-07`
(ACCUMULATING -> ELIMINATED) also moves in a fresh render, on an `auto` falsifier
trigger - a data-drift effect of re-running the build, not of this diff.

To isolate this diff, both versions of the module were loaded into one process
and `reclassify_from_trades()` was run over the same 296 published rows (two deep
copies): **0 differences** in status, `status_source`, `status_before_*` keys,
evidence keys and `cost_status`, and **296/296 byte-identical evidence dicts**.
Both exits are dormant on today's board (0 rows hit either), which is why the
split does not move.

Render-to-render, `evidence.price_reproduction` values do change in this
checkout because the local panel cache holds 10 symbol CSVs (of the ~58 the gate
can resolve), so whether a symbol is priceable depends on the cache, not on this
diff; the in-process A/B above removes that noise and still shows identical
output.

## Out of scope, filed separately

`recompute_status_from_ledger()` (same module) has the same two status-less
`return`s; it re-ladders rows that gain a measured ledger after ingest. It is a
separate function with a separate caller and is left for its own change.
