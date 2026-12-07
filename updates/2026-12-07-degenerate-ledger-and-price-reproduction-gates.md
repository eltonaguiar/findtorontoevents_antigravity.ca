# E0.3 degenerate-ledger + E0.4 price-reproduction gates

**Date:** 2026-12-07
**Branch:** `buffy/hub-gates-20261207` (PR #1540)
**Files:** `tools/strategy_hub.py`, `tests/test_hub_degenerate_and_price_gates.py`

Two peer-requested data-integrity gates on the strategy hub. Both are
**report-only**: they never promote a row and never kill one. They move a row to
`BLOCKED_ON_DATA` when the ledger cannot support *any* verdict, and record why.

## What was broken

The hub ranks rows on `n`, mean, `t`, PF and the deflated Sharpe, all computed
from each row's own `trades` list. Nothing checked that those trades were a
*measurement*. Two failure shapes slipped through:

1. **A degenerate ledger.** PC-01 carried 43 trades but only **6 distinct**
   `net_pct` values, one of them (`-5.284573`) repeated 20 times across
   different tickers and dates. Its t, PF and status are arithmetic on a number
   that was printed repeatedly, not on 43 independent observations.
2. **An unreproducible entry price.** A trade can state an `entry_px` that no
   price on its own entry date supports — a contradiction, not a rounding
   difference.

## What changed

### E0.3 `_degenerate_ledger(nets, ev)`

Flags a ledger when **both**:
- `distinct < DEGENERATE_MIN_DISTINCT` (20), **and**
- `distinct / n < DEGENERATE_MAX_DISTINCT_SHARE` (0.35).

Both conjuncts are required on purpose. A legitimate fixed-stop ledger *does*
repeat one value — a stop exit books the same loss every time. HNB4-PENNY-DIPBUY
books `-7.6` on 140 trades and still shows **199 distinct** returns; HERMES-N07
shows **311 of 407**. Both clear the distinct floor, so they are never blocked.
The exemption path (a *declared* `stop_pct`/`sl_pct` that matches the modal
repeated value) is explicit and named in the output; on the current board it
fires **0** times — the floor does the work, the exemption guards against
tightening the floor later.

Too few trades (`n < 10`) returns `None`: not evaluable, never a fail.

### E0.4 `_price_reproduction(trades)` + `_panel_series(symbol)`

For each trade, look up the symbol's daily bar for the entry date and compare
`entry_px` against **every documented OHLC series** — Adj Close, Close,
Adj Open, Open — taking the closest. A trade is a mismatch only if *all four*
differ by more than `PRICE_REPRO_TOL` (1%). A row is blocked only when more than
`PRICE_REPRO_MAX_MISMATCH_SHARE` (20%) of its priceable trades mismatch.

**The convention trap.** Testing a single column produced a false alarm: against
raw close alone 33% of the board "failed", then 43% on a different run. The
cause was a mix of price conventions, not fabrication:
- TLT entry `37.65` (2002-10-30) matches **Adj Close** `37.6532`, not raw close `86.34`.
- DOGE-USD entry `0.001819` (2017-11-23) matches the **Open**.

Testing all four series drops the board mismatch to **124 / 84,111 = 0.15%**.
A symbol with no panel bars is `NOT_EVALUABLE`, never a fail — that is a property
of the local 58-symbol cache, not of the row.

Panel files are resolved through `panel_paths.panel_file()` (never by building
the filename): the panel holds two spellings of one instrument
(`EURUSD=X_1d.csv` 5,971 rows from 2003 vs `EURUSD_X_1d.csv` 1,300 from 2021),
so a hand-built name can silently test a gate against a short series. A
fallback direct spelling is used only when the resolver itself is unavailable
and is marked `# panel-filename-ok`.

### Wiring

Both gates run inside `reclassify_from_trades()` right after the DSR block and
before `s["evidence"] = ev`. A local `_gate` flag stops the generic
`status_source = "computed from ledger"` attribution (and the family-proxy
`OBSERVE` downgrade) from erasing the gate's reason for blocking a row.

### Page disclosure

The TL;DR now prints, alongside the other gates:

> **Data-integrity gates (report-only, never a pass).** *Degenerate ledger:* 1
> row(s) print fewer than 20 distinct net returns at below 35% density (PC-01) …
> *Price reproduction:* 159 of 237 row(s) with trades have panel bars for their
> symbols; 83,987 of 84,111 priceable trade(s) reproduce a documented OHLC
> series on their entry date within 1%, so 124 (0.15%) contradict it and 0
> row(s) are blocked. 78 row(s) are NOT_EVALUABLE …

N/A never reads as pass and is never scored as a fail.

## Verification

- `python3 -m pytest tests/test_hub_degenerate_and_price_gates.py -q` → **26 passed**
  (two-way: PC-01 blocks; HNB4-PENNY-DIPBUY and HERMES-N07 do not; boundary at
  exactly 20 distinct; fixed-stop exemption both with and without a declared
  stop; single-column vs four-series price cases; unevaluable ≠ fail).
- Full hub suite (7 files incl. ledger export, all-trades, registry coverage,
  strict JSON, flaw-audit, pick-audit) → **128 passed**.
- `python3 tools/check_panel_filename_resolution.py` → **OK**, no unlisted
  sanitised filenames (the new fallback is explicitly marked).
- `python3 tools/strategy_hub.py` → exit 0, statuses
  `{ELIMINATED 100, ACCUMULATING 57, BLOCKED_ON_DATA 35, OBSERVE 65, GATE 4,
  CANDIDATE 27, RETIRED 8}` (unchanged by the gates: PC-01 was already blocked
  by the ladder; the gates add the *reason* and the disclosure, not new blocks).
- Board measurement: 1 degenerate row (PC-01, 6 distinct / 43), 0 exempt,
  159 of 237 trade rows price-evaluable, 84,111 priced trades, 124 mismatches
  (0.147%), 0 price-blocked rows.

## Not done / out of scope

- PBO/CSCV still cannot be computed: no variant × period returns matrix exists
  in any payload (28.6 MB hub JSON, zero hits). That emitter is a separate task.
- The gates are not armed in `--check`; they remain report-only.
