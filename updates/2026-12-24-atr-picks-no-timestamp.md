# ATR-gate picks reached active_picks.json with no timestamp, so they could never resolve

**Status:** fix + tests. Paper only — no live order, no strategy change, no verdict moved.

## What was wrong

`backfill_direction_and_timestamp()` is the emit path's only source of a pick timestamp:

```python
def backfill_direction_and_timestamp(picks):
    now = _now_iso()
    for pick in picks:
        ...
        if not pick.get("timestamp"):
            pick["timestamp"] = pick.get("created_at") or now
```

It is called **once**, at `production_scanner.py:4163`. Every strategy block that appends to
`active` after that line skips it completely. The ATR Percentile Gate is wired at
`3b-ATR-GATE` and appends at **line 4326**, 163 lines later:

```
4163:  active = backfill_direction_and_timestamp(active)
4326:  active.extend(_atr_new)          <- 3b-ATR-GATE, never backfilled
6733:  save_active_picks(active)        <- the write
```

`proven_edge_strategies.py:1019` builds the pick with no `created_at` either — it relies
entirely on the scanner:

```python
signals.append({"symbol": …, "direction": …, "confidence": …, "entry_price": …,
                "take_profit": …, "stop_loss": …,
                "strategy": "atr_percentile_gate_scanner",
                "source_system": "proven_edge", "rationale": …})
```

## Why it mattered

`forward_trade_executor_v2` reads a pick's own timestamp as `signal_ts` and refuses to resolve
without one (`check_signal_resolution`):

```
WARNING - Signal … has no known signal timestamp - not resolvable, leaving it open
```

The 72h expiry is keyed on `created_at`, so such a pick sits open and is then closed as
**EXPIRED — never a win, never a loss.** Its P/L never reaches the closed book, so the strategy's
forward record cannot improve or worsen: it is simply not measured.

Reproduced with the shipped executor, one pick in the real ATR shape, TP 12.0 breached by a quote
of 13.0 at the next hourly run. Same pick both times; only the timestamp differs:

| pick | `signal_ts` | run N | run N+1 (quote 13.0 > TP 12.0) |
| --- | --- | --- | --- |
| as emitted today | `None` | `open` — "not resolvable" | **`open`, forever** |
| with the backfill | `2026-12-24T19:19:27+00:00` | `open` (the same-minute floor, correct) | **`tp_hit`** |

The `open` at run N is the resolve floor working as designed — a quote taken in the same minute as
the signal may predate it. The point is run N+1: the untimestamped pick can never get there, and it
is eventually booked EXPIRED by the 72h window keyed on `created_at`. EXPIRED is not a win and not a
loss, so its P/L never reaches the closed book and the strategy is simply not measured.

## Measured on live data (2026-12-24)

`alpha_engine/data/active_picks.json` at 19:10Z held 57 rows. The only rows with no timestamp
were exactly these three, and they are re-emitted every 3-hourly scan — present in 5 of the last
10 commits touching the file:

| symbol | source_system | strategy |
| --- | --- | --- |
| UNIUSDT | proven_edge | atr_percentile_gate_scanner |
| SEIUSDT | proven_edge | atr_percentile_gate_scanner |
| PENDLEUSDT | proven_edge | atr_percentile_gate_scanner |

Every other post-4163 append is env-gated off in production (`PEAD_EQUITY_ENABLED` defaults to
`"0"`, inverse-loser mutations, inverse-earnings-drift sidecar), which is why these three were the
only leak.

## The fix

Call the same function again immediately before the write, so it covers every pick that reached
`active` after the first call. It is idempotent — an existing timestamp is never moved.

## Tests

`tests/test_every_emitted_pick_has_a_timestamp.py`:

- `test_backfill_stamps_a_pick_that_carries_no_timestamp` — the shipped function, compiled from the
  file's own source, must attach a parseable **UTC** timestamp to an ATR-shaped pick.
- `test_backfill_prefers_the_picks_own_created_at_over_now` — a real producer timestamp wins over
  the scanner clock (otherwise the resolve floor compares a pick against a later clock).
- `test_backfill_is_idempotent` — the second call must not move an existing value.
- `test_backfill_runs_after_the_last_strategy_append_and_before_the_write` — **fails on main**:
  `active.append/extend` at lines 4229, 4250, 4272, 4299, 4326, 4419, 4464, 4509 all run after the
  only backfill. This is the ordering guard so a future strategy cannot silently reopen the hole.

The behavioural tests compile the function out of `production_scanner.py` rather than importing the
module, because the module pulls pandas/numpy/requests at import time — a guard that skips on an
import error is not a guard.

Verified both directions in a clean checkout of main: **1 failed, 3 passed** before the patch,
**4 passed** after.
