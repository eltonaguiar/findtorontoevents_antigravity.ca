# lb21 breadth pre-registered, acquisitions priced, fill checkpointed

Date: 2026-12-08 (UTC) · paper only · branch `fix/consult-multi-key-repair`

Three asks, one of which turned out to rest on a false premise.

## 1. Pre-registered the k=10 breadth mechanism as H-323

`reports/hypothesis_registry.json` gains **H-323**
`equity_pit_membership_xs_momentum_lb21_top10_h63`, status
`PREREGISTERED_FORWARD`, filed by the new idempotent tool
`tools/preregister_pit_breadth.py` (keyed on `evaluation_key =
lb21_top10_h63_forward`, so re-running cannot mint a second id).

What is frozen: monthly entry at the last bar of each month, rank the S&P 500
members in force at that month-end by 21-bar return, LONG the top **10** at the
next bar's open, exit at the close **63** bars later, 10 bps round trip, no stop
or target. Gate: forward mean net > 0, raw **and** entry-month-clustered t ≥ 2.69,
≥24 clusters, ≥240 trades, PF ≥ 0.8, all on trades that OPEN after 2026-12-08.
Kill criteria are the same numbers negated.

Why k=10 and not the highest-mean cell: on the plain return signal at hold 63 the
clustered t rises with breadth (1.79 → 2.30 → 4.09 → 5.02 for k=1/2/5/10) while
the mean per trade falls (7.22% → 4.16%). The 21-bar rule was never wrong about
direction; a one-or-two-name book was too concentrated to distinguish the edge
from noise. H-323 pre-registers **portfolio construction**, and the entry says so.

Honesty fields in the entry: `m107_status = POST_HOC_SURVIVOR` (found by a
64-cell sweep, never an ex-ante pre-registration), multiplicity stated (27 pass
vs 0.23 expected under an independence null, but the cells are re-cuts of the
same trades, not independent trials), and `evaluation` recording that
`tools/forward_clock_frontier.py` **cannot** score this row — it resolves specs
over a fixed AAPL/MSFT/NVDA three-name universe, and filing a spec id there would
have produced a `MISSING_SPEC` row rather than a test. Its clock is:

    python3 tools/lb21_rule_sweep.py --forward-since 2026-12-08

which now exists: `--forward-since/--as-of` keep only trades that opened after
the lock and closed by the as-of date, written to a separate
`reports/forward/lb21_rule_sweep_forward.{json,md}` so the search artefact is
never overwritten by forward numbers.

## 2. Defect found while freezing the numbers: `resid` was a phantom signal

The first sweep reported "64 candidates, 32 scored, 11 passing". Both halves were
wrong:

* `series` comes from the constituent manifest, which holds index **members** —
  SPY is an ETF and is never in it, so `_market_returns` was empty. With every
  market return reading 0, the beta-adjusted signal collapses arithmetically to
  the raw return: `ret` and `resid` k=10 were byte-identical (n 3710, mean 4.18,
  t 5.04, 371 clusters). Eight `resid` cells were duplicates of `ret` cells and
  counted as independent evidence.
* Every `trend_gate=yes` cell silently scored nothing (`if gate: if not spy:
  continue`), so 32 of the 64 advertised candidates were never computed.

Fix in `tools/lb21_rule_sweep.py`: `_load_market()` reads SPY from the instrument
panel (8,522 bars, 1993-01-29 → 2026-12-07) instead of injecting an ETF into the
constituent universe, `sweep(..., market=...)` uses it, `resid` is **skipped** (and
reported as skipped) when no market series exists, and the JSON now records
`market_series` and `signals_scored`.

Full re-run, 64/64 cells scored: **27 pass**, `ret`/k=10/h=63 at n 3710, mean
4.16%, raw t 7.66, clustered t **5.02** over 371 clusters. The best cell is now
the residual-with-trend-gate variant (n 2790, mean 4.27, clustered t 6.03) — also
post-hoc, and not what was pre-registered.

Tests `tests/test_lb21_rule_sweep.py` (3) pin both hazards: `resid` absent without
a market series, present with one, and `--forward-since 2099-01-01` returning zero
trades from a fixture that otherwise has trades.

## 3. "Price the acquisitions" — the premise was wrong

The standing note said the six acquired S&P 500 names could not be priced without
a deal-terms source. They can. The keyed source serves each **target's own** bars
right up to its last trading day, which is exactly the return a holder earned
(the price converges to deal value, so cash/stock terms never need modelling).
Probed live on 2026-12-08:

| ticker | rows | first | last |
|---|---|---|---|
| ATVI | 2321 | 2014-07-28 | 2023-10-13 |
| ALXN | 2579 | 2011-04-21 | 2021-07-21 |
| XLNX | 5880 | 1998-10-05 | 2022-02-14 |
| COL | 4390 | 2001-06-15 | 2018-11-26 |
| AGN | 6407 (already cached) | 1994-11-28 | 2020-05-08 |
| ABMD | 1427 (already cached) | 2017-04-26 | 2022-12-22 |

So no deal-terms table is needed, and substituting the acquirer would still be
wrong — `same_entity: false` stays correct, it just means "not a mapping", not
"not priceable". Recorded in `data/index_constituents/ticker_renames.json` as
`_acquisitions_are_priceable`.

Two supporting defects fixed on the way:

* The COL row claimed `COL → GE, 2024-04-02`. Wrong deal: United Technologies
  acquired Rockwell Collins and COL left the index **2018-11-27**. Corrected to
  `COL → UTX, 2018-11-26` with the history in the note.
* 21 records carried `FAILED` with a no-key reason from the 23:05 run that had no
  credentials. A config fault is not a data verdict, so they are now `PENDING`
  ("unverified"). ATVI was one of them — the manifest was asserting that a ticker
  with 2,321 available bars had none.

ALXN was priced by the hourly cron batch early on 2026-12-08 (2,579 rows). The
remaining three could not be reached: the batch had already spent the free tier's
hourly allocation, and the alphabetical queue would need hours to walk to them. They
got a self-limiting slot of their own at `:02` (`--tickers COL,ATVI,XLNX`, skipped
once a ticker is `OK`) and all three landed on the first attempt after the quota
reset: **COL 4,390 rows, ATVI 2,321, XLNX 5,880**. All six acquisitions are now
priced from their own history; the deal-terms table this thread was waiting for is
not needed.

## 4. Post-fill checkpoint

| metric | baseline (22:30Z) | now (01:05Z) |
|---|---|---|
| priced constituents | 774 | **792** (+18) |
| unpriced ex-members | 435 | **417** (−18) |
| rename-mappable still unpriced | 11 | 0 |
| priced via a rename | 0 | 1 |
| median monthly coverage | 73.8% | **76.3%** |
| worst month | 56.1% | 56.9% |

Manifest: 792 OK · 117 PENDING · 300 FAILED of 1,209 tickers. `PENDING` means the
source never answered (quota); `FAILED` means it answered and carried no bars.

**No verdict changed class.** Re-running `tools/pit_universe_check.py` after the
acquisitions landed moved the t-stats by hundredths and left every verdict where it
was: `lb21_top1` 1.80 / `lb21_top2` 2.21 → `UNIVERSE_DEPENDENT`; `lb63_top1` 3.28,
`lb63_top2` 4.61, `lb126_top1` 3.69, `lb126_top2` 5.47 →
`HOLDS_ON_PIT_UNIVERSE`. An earlier trip at 00:31 produced a byte-identical report,
which is why that file was not rewritten. That is the expected direction: the names
still missing are mostly dead tickers, and pricing them adds losers.

Cron plumbing also fixed: the `:05` line now runs `--reconcile` **before**
`keyed_fill_report.py`. It ran the report first, so a reconcile's gains (10
records recovered from files that hour) were invisible until the next cycle.

## Verification

```
python3 -m pytest tests/test_index_constituents.py tests/test_forward_clock_pit.py -q   # 30 passed
python3 -m pytest tests/test_lb21_rule_sweep.py -q                                      # 3 passed
python3 -m pytest tests/test_hypothesis_registry_ids.py tests/test_registry_append_only.py -q  # 9 passed
python3 tools/preregister_pit_breadth.py --check        # H-323 idempotent, 1 entry
python3 tools/lb21_rule_sweep.py                        # 64/64 scored, 27 pass
python3 tools/pit_universe_check.py                     # verdict classes unchanged, coverage 76.3%
python3 tools/keyed_fill_report.py                      # 792 priced
```

Verified end to end: the `:02` acquisition slot priced COL, ATVI and XLNX on the
first attempt after the quota reset (3/3 OK), and the `--tickers` path was also
exercised while the quota was still spent, where it correctly stopped with no record
written rather than filing a fake `FAILED`.

## Remaining

* 417 ex-members still unpriced, at roughly 30 answered requests/hour on the free
  tier (the batch now stops cleanly when the allocation is gone instead of writing
  fake verdicts).
* H-323 cannot produce its first forward trade until a month-end closes after
  2026-12-08 and 63 bars elapse, i.e. roughly 2027-03; 24 clusters is a 2029
  question. It stays `UNTESTED` until then, by design.
* The `resid`+gate cell (t 6.03) is the strongest row in the sweep and is **not**
  pre-registered; if it is to be pursued it needs its own entry, and it would be
  the fourth nested cut of the same trades.

PAPER ONLY. No capital, no orders.
