# The same two status-less exits, one level down in recompute_status_from_ledger()

**Date:** 2026-12-08
**Branch:** `hub-status-ledger-exits` (stacked on `hub-status-exits-221`, PR #1567)
**Files:** `tools/strategy_hub.py`, `tests/test_hub_status_exits.py`,
`tools/check_gate_bypass.py` (docstring only)

`recompute_status_from_ledger(r)` is the post-ingest re-ladder: it re-derives a
row's status after `apply_measured_ledgers()` has replaced its evidence with a
measured ledger. It had the same two guards as `reclassify_from_trades()` and,
like that function before PR #1567, both left the row holding the status ingest
gave it - a verdict on evidence that no longer existed - while skipping the cost
step, the clustered-t, the PF and the ladder:

| line (pre-change) | guard | what it did |
|---|---|---|
| 7988 | `except MissingCostError` | wrote `COST_UNDECLARED` + `cost_undeclared_reason`, then `return` |
| 7991 | `if not nets:` | `return` with nothing set at all |

Both are now classified the same way as their siblings in
`reclassify_from_trades`:

- **Undeclared cost -> `BLOCKED_ON_DATA`**, `status_source`
  `"cost basis undeclared"`, `status_before_cost_undeclared` carrying the word it
  replaced, and a `status_note` that names the missing field.
- **Trades with no numeric `net_pct` -> `BLOCKED_ON_DATA`**, `status_source`
  `"trades carry no numeric net_pct"`, `status_before_no_net_pct`, and a note
  giving the trade count: no n/mean/t/PF, no price check and no ladder verdict
  can be computed from them.

`COST_UNDECLARED` stays a **reason key** (`evidence.cost_undeclared_reason`); it
is not a status and `STATUSES` is untouched. `_withdrawn_status(r)` gives
`ELIMINATED`/`RETIRED` (from `status_submitted` or `status`) precedence over both
exits, so a withdrawn row is not re-described as data-blocked.

## The reason already reached the row - verified before changing anything

Here `ev = r.get("evidence") or {}` is the row's **own** dict, not the copy that
`reclassify_from_trades` makes (`ev = dict(s.get("evidence") or {})`). Verified
against the pre-change code: after the `except` branch ran,

```
identity before: True      # r["evidence"] is ev
status after undeclared cost: CANDIDATE | status_source: None     <-- the defect
same dict object still? True
reason on row evidence: strategies_hub.json: T1 has null cost_bps_rt; explicit
                        class-appropriate cost is required
```

So the reason did reach the row by reference; only the status did not. But the
second half of that expression matters: when the row shipped **no** evidence (or
an empty dict), `ev` is a **fresh dict** and the mutation goes nowhere - the row
we probed with no `evidence` key came out with no `evidence` key. Both exits
therefore attach `r["evidence"] = ev` before returning, which is a no-op in the
reference case and the only way the reason reaches the row in the fresh-dict case.

## The walker now polices `return`, not just `continue`

`tests/test_hub_status_exits.py` previously walked only `ast.Continue` inside
`reclassify_from_trades`. A bare `return` skips exactly as much, and the two
exits above are `return`s, so the walker now:

- runs over **both** functions, from a `POLICED = {function: row-variable}` map
  (`reclassify_from_trades` assigns through `s`, `recompute_status_from_ledger`
  through `r`), so an assignment to the wrong dict cannot vouch for an exit;
- treats `ast.Continue` and `ast.Return` alike: the exit must have an
  `<row>["status"] = ...` earlier in **its own statement list** - no line
  windows, no sibling branches, no nested `if` bodies.

Proof the rule is not vacuous, against the parent branch
(`hub-status-exits-221`, i.e. pre-change):

```
reclassify_from_trades        []
recompute_status_from_ledger  [(7988, 'except', 'return'), (7991, 'body', 'return')]
```

and after this change both lists are empty. Shape tests cover a good
`continue`, a bare `continue`, a sibling-branch `continue`, a good `return` pair,
a bare `return` in an `except` handler, and a `return` whose only assignment is
to the wrong dict. Behaviour tests drive all six paths through the real
functions: each exit blocks, the reason lands on the row (including the
no-evidence shape), `RETIRED`/`ELIMINATED` and `status_submitted` withdrawals are
preserved, and a 40-trade row still reaches the ladder.

## Live hub after the change

Rebuilt with `python tools/strategy_hub.py` on this branch (296 rows):

```
check_gate_bypass.py -> exit 0
296 row(s) | 233 with trades | 0 empty status | 0 cost undeclared | 54 not_restatable | 0 no numeric net_pct
statuses: ACCUMULATING 55, BLOCKED_ON_DATA 39, CANDIDATE 21, ELIMINATED 97,
          GATE 4, OBSERVE 70, QUARANTINED 4, RETIRED 6
```

That split is **identical to the pre-change build** of the same checkout, and
for a reason worth recording: the re-ladder pass in `main()` only calls this
function for rows whose `status_source` is still `None` **and** that carry
trades, and `apply_measured_ledgers()` stamps `status_source` on every row it
attaches a ledger to (16 rows this build). So on today's board the pass has
**0 candidates** - the function is dormant, and both exits were unreachable in
the wired pipeline. The change closes a latent bypass rather than reclassifying
a live row; the synthetic replay through the same function shows what it now
does instead of leaving `CANDIDATE`:

```
synthetic undeclared cost      old code left 'CANDIDATE'/None -> now 'BLOCKED_ON_DATA' source='cost basis undeclared'
synthetic no numeric net_pct   old code left 'CANDIDATE'/None -> now 'BLOCKED_ON_DATA' source='trades carry no numeric net_pct'
```

The artifact **committed at HEAD** was minted by an older build and reads
`56 ACCUMULATING / 96 ELIMINATED / 55 not_restatable`; `check_gate_bypass.py`
exits 0 on it too. The one-row move in a fresh render is FX-07
(ACCUMULATING -> ELIMINATED) on an `auto` falsifier trigger - data drift, not
this change: pre-change and post-change code render the same split on the same
checkout.

No generated artifact is committed: `docs/strategy_hub/*` from the verification
build was restored (`trade_log.csv` and friends are re-emitted in a different
row order on every build, so including them would bury the change).

## tools/check_gate_bypass.py

No logic change - the artifact fingerprints it looks for are the same whichever
function produced them (a `cost_undeclared_reason` on a ranked row, non-numeric
trades on a ranked row, an empty status), and it exits 0 on the rebuilt board
above. Its docstring now says so instead of naming only
`reclassify_from_trades`.

## Tests

```
python -m pytest tests/test_hub_status_exits.py -q          -> 26 passed
python -m pytest tests/test_hub_*.py tests/test_strategy_hub_*.py \
    tests/test_cost_basis.py tests/test_cost_readers_fail_loud.py \
    tests/test_audit3_cost_basis.py tests/test_per_class_cost_gate.py \
    tests/test_cost_gate_validation.py tests/test_transaction_cost_model.py \
    tests/test_hc_after_cost_gate.py -q                     -> 322 passed
```
