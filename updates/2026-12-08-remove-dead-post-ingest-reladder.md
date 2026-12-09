# Removing the dead post-ingest re-ladder: `recompute_status_from_ledger()` had 0 candidates on every build

**Date:** 2026-12-08
**Branch:** `hub-status-ledger-remove-dead` (stacked on `hub-status-ledger-exits`, PR #1573)
**Files:** `tools/strategy_hub.py`, `tests/test_hub_status_exits.py`,
`tools/check_gate_bypass.py` (docstring only)

## Decision: remove it

`recompute_status_from_ledger(r)` was called from one place, a post-ingest loop in
`main()`:

```python
for _r in rows:
    if _r.get("status_source") is None and ((_r.get("evidence") or {}).get("trades")):
        recompute_status_from_ledger(_r)
        _reladdered += 1
if _reladdered:
    print("reladdered %d row(s) whose ledger arrived after ingest" % _reladdered)
```

No build ever printed that line. Re-probed on this branch (2026-12-08) rather
than trusting the parent handoff:

```
ingest() -> 298 rows
pin_data_snapshots() -> ok
apply_measured_ledgers() -> "attached measured trades to 16 row(s) that reported n=0"
rows with trades: 233
rows with status_source is None AND trades: 0
```

The guard cannot be satisfied by the wired pipeline:

- `ingest()` ladders and stamps every row it produces.
- `apply_measured_ledgers()` attaches the measured ledger to rows that shipped
  n=0, calls `reclassify_from_trades(attached, default_tier="BACKTEST")` on those
  same rows, then stamps `status_source` on them.
- `main()` then calls `reclassify_from_trades(rows)` once over the **whole
  board**, after every merge, before hygiene/falsifiers. That pass is a strict
  superset of the removed function: duplicate-fill removal, fill-price coverage,
  bracket accounting, the degenerate-ledger gate (E0.3), cost restatement,
  clustered/overlap t, PF/win rate, DSR, the price-reproduction gate (E0.4), the
  family-proxy cap, the withdrawal precedence, and the ladder itself. It also
  assigns `status_source` on every path, gate paths included.

So even if the old guard had fired, the board-wide pass would have recomputed the
same verdict from the same ledger moments later. Keeping the utility as
unit-tested dead code would preserve a second definition of the ladder that a
future edit could silently drift; the parent task had just spent a full change
classifying its exits, which would have been maintenance spent on unreachable
code.

## Code removed

- `recompute_status_from_ledger()` (~88 lines) and its only call site (the
  post-ingest loop + `reladdered` print).
- The comment above the final board-wide pass now states that it is the **only**
  post-merge ladder, and that a new ledger source must attach its trades before
  that pass instead of adding a per-row ladder.
- `tools/check_gate_bypass.py`'s docstring no longer claims two producers; the
  artifact check is unchanged, because there is now exactly one classifier.

PR #1573's two exit fixes in that function are consequently moot: this branch
stacks on it and deletes the function those exits belonged to. The AST guard and
the status-exit behaviour tests for `reclassify_from_trades` from #1567/#1573
remain and still bind.

## Tests: the decision is now locked in

`tests/test_hub_status_exits.py` (21 passed):

- `POLICED` is now `{reclassify_from_trades: "s"}`; the walker still requires an
  in-block `s["status"] = ...` before every `continue`/`return`, and the
  guard-the-guard test still requires it to find at least three `continue`s.
- The six behaviour tests for the deleted function are gone with it.
- Four new tests pin the removal decision:
  - `test_the_post_ingest_re_ladder_utility_is_gone` - the name has no
    `FunctionDef` and no `Name`/`Attribute` reference in the module.
  - `test_apply_measured_ledgers_reclassifies_the_rows_it_attaches` - that merge
    calls `reclassify_from_trades(attached, default_tier="BACKTEST")`.
  - `test_main_has_exactly_one_ladder_and_it_runs_after_the_measured_ledger_merge`
    - one `reclassify_from_trades` call in `main()`, after
    `apply_measured_ledgers()`.
  - `test_a_measured_ledger_attached_at_n0_is_laddered_without_the_removed_utility`
    - end-to-end with a tmp theory-lab ledger: a row that shipped n=0 gains 40
    trades, is classified, and the later board-wide pass overwrites the
    attachment stamp from that same evidence.

Related suites (same 14 files as the parent change: hub, strategy_hub, cost):
257 passed.

## A/B build: provably no published change

Two full `python tools/strategy_hub.py` runs on the same clean checkout data:

| build | code | rows | status split | `reladdered` |
|---|---|---|---|---|
| A | HEAD (function + loop still present) | 296 | ELIMINATED 97, ACCUMULATING 55, BLOCKED_ON_DATA 39, OBSERVE 70, CANDIDATE 21, GATE 4, QUARANTINED 4, RETIRED 6 | not printed (0 candidates) |
| B | this branch (function + loop removed) | 296 | identical | line does not exist |

Comparing the two rebuilt hubs row by row: **0 status diffs, 0 status_source
diffs**; the only difference anywhere is the wall-clock `at` stamp in PC-01's
`evidence.dsr_remint`. The removal is therefore provably behaviour-preserving on
today's board, while deleting the dormant second ladder.

`tools/check_gate_bypass.py` on the rebuilt hub: **exit 0**

```
296 row(s) | 233 with trades | 0 empty status | 0 cost undeclared | 54 not_restatable | 0 no numeric net_pct
statuses: ACCUMULATING 55, BLOCKED_ON_DATA 39, CANDIDATE 21, ELIMINATED 97,
          GATE 4, OBSERVE 70, QUARANTINED 4, RETIRED 6
OK: every row ends with a published status and its reasons agree
```

The generated hub/CSV/HTML artifacts are not committed on this branch (same as
#1567/#1573); the counts above come from fresh builds, and the committed artifact
at HEAD still exits 0.
