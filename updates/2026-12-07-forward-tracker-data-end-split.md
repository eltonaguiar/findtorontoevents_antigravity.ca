# Forward tracker: split closed/open on the panel's last bar, not the backtest slice

**Date:** 2026-12-07
**Files:** `tools/eq_forward_tracker.py`, `tools/etf_forward_tracker.py`, `tools/tests/test_forward_gate.py`
**PR:** #1535

## What was broken

PR #1535 fixes a real deadlock: both trackers applied their regression gate to
the **full replay** and only filtered on `forward_start` afterwards, so the
first forward trade raised the replay count above the frozen hub `n` and the
gate refused to emit the very trade that was the forward evidence.

But the fix as written had a second, silent defect. It narrowed the gate to the
backtest slice:

```python
bt = [t for t in trades if t["entry_ts"] <= forward_start]
replay_end = sorted(t["exit_ts"] for t in bt)[-1]     # <-- last BACKTEST exit
...
closed = [t for t in fwd if t["exit_ts"] <= replay_end]
```

`bt` stops at `forward_start`, so its last exit is always **before** every
forward trade. The `closed` list was therefore always empty and every forward
trade was filed as `open_pos`. The ledger would have accrued
`forward_closed: 0` forever — a different permanent "0 forward trades" than the
one the PR removes, but the same outcome for the fundability verdicts.

A smaller inconsistency sat next to it: `eq_forward_tracker` recorded
`backtest_n` / `backtest_stats` from the **full replay** while the gate judged
the slice, so the state file and the gate described different populations.

## What changed

Both trackers now separate the two boundaries:

| Purpose | Value |
|---|---|
| Regression gate (count + window end + mean + PF) | last exit **of the backtest slice** |
| Closed/open split | last bar **of the price panel** |

The panel boundary comes from a new `panel_last_bar(panel)` helper in each
tracker. Deriving it from the trades instead would be circular: a trade whose
exit lies past the final bar would define its own data end and count itself
closed. If the panel has no usable bars the run now exits `2` instead of
emitting a state file with a fabricated boundary.

`eq_forward_tracker` additionally records the slice (`backtest_n = len(bt)`,
`backtest_stats = rs`) and its `[REGRESSION-FAIL]` message prints `len(bt)`
rather than `len(trades)`.

`tools/tests/test_forward_gate.py` keeps the original deadlock reproduction and
adds the split: the half-fix must leave the trade open (0 closed), the fix must
realise it (1 closed), a trade exiting after the last bar must stay open, and a
panel ending before the exit must not invent a closure.

## How it was verified

- `python3 -m py_compile tools/etf_forward_tracker.py tools/eq_forward_tracker.py` — OK.
- `python3 tools/tests/test_forward_gate.py` — PASS.
- End-to-end dry runs against a freshly fetched panel:
  - ETF: ET-02/03/04/05/07 all reproduce their hub `n` and window end
    (`end=2026-11-12/11-23/11-30`), with `data_end=2026-12-04` — i.e. the gate
    still refuses a mis-reconstructed rule, and the split boundary is the
    panel's last bar, not a backtest exit.
  - Equity: EQ-04 `n=218`, EQ-05 `n=405`, both matching hub, `data_end=2026-12-04`.
- No threshold was relaxed. The gate still refuses a replay that fails to
  reproduce the hub's `n`, window end, mean and profit factor.
