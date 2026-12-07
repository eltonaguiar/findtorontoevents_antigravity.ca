# `all_trades` grew from 6 to 13 columns; the test still asserted 6

**Date:** 2026-12-07
**File:** `tests/test_strategy_hub_all_trades.py`
**Symptom:** main red on the latest tip (`ca9b6e7bc`), both matrix legs:

```
FAILED tests/test_strategy_hub_all_trades.py::test_write_all_trades_normalizes_and_emits_strict_json
E  AssertionError: assert {'cost_bps_rt': None, ...} == {'entry_ts': ..., 'side': 'LONG', ...}
E    Left contains 7 more items:
E    {'cost_bps_rt': None, 'entry_px': None, 'exit_px': None, 'exit_reason': None, ...}
```

Main's last three `CI Tests` runs were all failures, so this is not a branch artifact.

## Cause

`write_all_trades()` deliberately widened the flat ledger in `febe37941d` —
*"ledger: carry exit_reason/fill prices/gross/cost/lev into all_trades"*:

> The flattener published six fields and dropped every diagnostic the submissions carry:
> exit_reason 94,818/106,779 (88.8%), entry_px/exit_px 99,536 (93.2%), gross_pct 99,461 (93.1%),
> cost_bps_rt 88,125 (82.5%), lev 4,412 (4.1%). Audits were reporting 'absent' for fields that are
> present upstream; the achievability test compared a leveraged return with an unlevered envelope
> because lev never reached the flat ledger.

`ALL_TRADES_COLS` is now:

```
strategy_id, symbol, side, entry_ts, exit_ts, net_pct, gross_pct, cost_bps_rt,
exit_reason, hold_days, entry_px, exit_px, lev
```

The test compared `data[0] ==` a six-key dict, so the intentional widening read as a regression.
**The writer is right and was not changed.**

## Fix

- `data[0]` now asserts the full 13-key shape, plus `set(data[0]) == set(H.ALL_TRADES_COLS)` so the
  JSON row and the CSV header cannot drift apart silently.
- New `test_write_all_trades_carries_the_diagnostic_fields` asserts the **values** survive the flatten,
  not just the keys — the exact thing `febe37941d` added, and what a keys-only assertion would miss.
- The module docstring no longer describes the retired six-field row.

## Verification

```bash
python3 -m pytest tests/test_strategy_hub_all_trades.py -q     # 3 passed (was 1 failed, 1 passed)
```

Emitted row, measured, for the record:

```json
{"strategy_id": "S-01", "symbol": "ETH", "side": "LONG", "entry_ts": "2026-01-01",
 "exit_ts": "2026-01-02", "net_pct": 1.2, "gross_pct": null, "cost_bps_rt": null,
 "exit_reason": null, "hold_days": null, "entry_px": null, "exit_px": null, "lev": null}
```

## Pattern

Third instance today of the same failure class — #1548 (`adaptive_tp_sl` cache), `t_min`
(`hub_prereg_forward` gate dialect), and this. In each case an intentional upstream change made a
test's *exact* assertion stale, and the cheapest wrong "fix" would have been to weaken the assertion
to `>=`/subset matching. Keeping exact equality and updating it deliberately is what makes these
assertions worth having.
