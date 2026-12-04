# Hub ladder ran before the evidence existed — ledger rows were stuck on OBSERVE

**Date:** 2026-12-04
**Files:** `tools/strategy_hub.py`

## What was broken

`strategy_hub.ingest()` rebuilds `n / mean / t / pf` from a row's own trades and derives
its status from the ladder. `apply_measured_ledgers()` then attaches measured ledger
trades to rows that shipped `n=0` — **after** ingest has already classified them.

Result: a row with no evidence gets `OBSERVE` from ingest, receives 933 measured trades,
and keeps `OBSERVE` forever. `FX-05` (`cot_extreme_fade`) rendered `n=933, mean −0.047%,
pf=0.98` — a measured, losing rule — under a neutral status, because the ladder never
saw the trades. The page was quietly contradicting its own numbers.

## What changed

The classification block was extracted verbatim into `reclassify_from_trades(rows,
default_tier=None)` and is now called twice:

1. from `ingest()`, exactly as before (no behaviour change for submitted rows);
2. from `apply_measured_ledgers()`, on only the rows whose evidence was just attached.

`default_tier="BACKTEST"` is passed on the second call. A measured ledger is a bar
replay: without a stamped tier the ladder could award `FORWARD`/`PROVEN`, which are
reserved for validation ahead of the data. The existing BACKTEST cap (`CANDIDATE` max)
therefore binds on ledger-attached rows, as it already did on submitted backtests.

`status_source` for these rows reads `computed from measured ledger (attached at n=0)`.

## Result on the 16 attached rows

| Row | Before | After | Evidence |
|-----|--------|-------|----------|
| FX-03 | OBSERVE | ELIMINATED | n=111, t=−0.47, pf=0.81 |
| FX-05 | OBSERVE | ELIMINATED | n=933, mean −0.047%, pf=0.98 |
| FX-11 | OBSERVE | ELIMINATED | n=478, t=−0.97, pf=0.89 |
| CM-02 | OBSERVE | ELIMINATED | measured ledger |
| OP-10 | OBSERVE | ELIMINATED | measured ledger |
| CR-01 | OBSERVE | ELIMINATED | measured ledger |
| CR-05, EQ-07, EQ-09 | OBSERVE | CANDIDATE | n≥30, mean>0, t≥2 (backtest-capped) |
| 7 rows | OBSERVE | ACCUMULATING | measured but not yet significant |

No row was promoted to FORWARD or PROVEN — the BACKTEST cap holds.

Side effect worth recording: the ladder reads the **entry-date clustered** t, not the
trade-level t, so a book with unequal trades per day can flip the sign of t against the
trade-level mean (FX-05: mean −0.047%, clustered t +0.20, trade-level t −0.18). The mean
rule (`mean ≤ 0 at n ≥ 100`) decides FX-05, not the t.

## Verified

- `python3 -m py_compile tools/strategy_hub.py`
- `python3 tools/strategy_hub.py` → 177 rows, `ELIMINATED 33 / ACCUMULATING 38 /
  BLOCKED_ON_DATA 50 / CANDIDATE 29 / OBSERVE 20 / GATE 4 / RETIRED 3`
- Rendered `docs/strategy_hub/strategies.html` and served it on :8099 — FX-05 renders
  ELIMINATED with `OOS_FAILS`, not OBSERVE.
- Non-ledger rows are untouched: the 48 `BLOCKED_ON_DATA` / 4 `GATE` retags come from
  `apply_code_links()`'s registry BLOCKED table and predate this change (they show up in
  the same diff only because the pre-change comparison snapshot was taken after ingest).

Generating the page in place was for the :8099 review; the generated artefacts are not
committed (hourly cron owns them). The durable fix is the library change.

## Follow-up: opposite-signed t is now explained on the row

Logical consistency is not enough if the rendered row reads as a contradiction. When the
entry-clustered t and the trade-level mean disagree in sign (unequal trades per day), the
row now carries a `status_note` naming which number decided the status and why the other
differs. This is display-only — the ladder's decision is unchanged.

## Follow-up: stale "no feed in this repo" note cleared on attach

The blocked-on-data pass runs before the attach, so `OP-10` (OPTIONS/FUTURES are the
BLOCKED classes) was stamped "no feed in this repo" and then given 518 measured trades:
status ELIMINATED, note "no feed". A row that receives a measured ledger demonstrably has
a feed, so the attach drops that stale note. The drop happens *before* classification -
clearing it afterwards also wiped the note the ladder sets for an opposite-signed
clustered t (caught by re-running the build: FX-05 came back note-less). Status decision
unchanged.
