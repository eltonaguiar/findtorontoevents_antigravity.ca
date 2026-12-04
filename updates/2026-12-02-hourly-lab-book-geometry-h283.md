# Hourly lab — the book's geometry could never show an edge (H-283)

**Date:** 2026-12-02 · **Scope:** `tools/hourly_multi_edge_lab.py`, `reports/hypothesis_registry.json`, `tests/test_hourly_lab_scorecard.py`
**Mode:** paper/lab only. No orders, no capital, nothing promoted.

## What was wrong

While checking the next steps after the resolver fix, the book itself turned out to be the
blocker, not the resolver:

1. **Reward:risk was 0.5, not 1:2.** `emit_cycle` booked `tp = px + 1.0·ATR` and
   `sl = px - 2.0·ATR`. Break-even at that geometry is
   `2/(1+2) = 66.7%` **before** costs (10 bp equity, 20 bp crypto, 4 bp FX).
   A genuine hourly edge of 55-60% scores *negative* in that book, so the lab was
   measuring its own break-even rather than the signals it exists to test.
2. **A 30 h hold for an "hourly" lab.** With `MAX_HOLD_H = 30` for every class and a 50-minute
   cycle guard, no pick could time-exit before **2026-12-03 ≈ 23:01Z**, so the first
   30-close verdict in any bucket was a day away at best.
3. **No book identity.** Picks carried no geometry tag, so a fix would silently pool a new
   geometry with the locked cohort and confound both.

Measured on the live book (62 picks, 61 open, 1 closed) this was not a hypothesis — it was
arithmetic on stored `tp`/`sl`/`atr` fields.

## What changed

- **`BOOKS` + `ACTIVE_BOOK`.** `g1 = {tp 1×ATR, sl 2×ATR, 30 h}` (H-282's cohort, unchanged),
  `g2 = {tp 2×ATR, sl 1×ATR, 6 h}` (H-283's arm, break-even 33.3%). New picks are booked
  into `g2`; `LAB_BOOK=g1` restarts the old geometry.
- **Every pick carries `book`**, and `max_hold_h` now comes from its book, not the class table.
- **Scoring buckets by `(book, family, class)`**, defaulting untagged rows to `g1`, so the
  locked cohort and the new arm can never be pooled into one verdict. `performance.json` gains
  `books` (geometry, hold, break-even WR, active flag) and `by_book`.
- **Markdown reports the geometry it judges**: a *Books under test* table and a per-book
  break-even line that says whether a 55% hit rate can clear that book.
- **The resolver's sampled fallback** now honours the pick's stored `max_hold_h` instead of the
  class default.

Storage safety: `tp`, `sl` and `max_hold_h` are written at entry, so the 51 already-open g1
picks keep resolving on exactly the numbers they were booked with — the generator change cannot
rewrite a running cohort.

## Pre-registration (M-107)

`H-283` (family `hourly_geometry`) was written to `reports/hypothesis_registry.json` at
**2026-12-02T19:35:51Z**, *before* any `book=g2` pick existed (first g2 pick 19:36:31Z).
It states: ≥30 closes, mean net > 0, t ≥ 2, must beat the g1 book; `data_sample_lock` records
that g1 is scored separately; `banned_check` records that this is a geometry replication of the
same signals, not independent evidence. No interim marks were used to set it.

## Verification

- `python3 -m pytest tests/test_hourly_lab_{resolver,scorecard,netting,coms,coms_standard}.py -q`
  → **50 passed** (incl. new `test_books_are_never_pooled_and_geometry_is_preregistered`).
- `python3 tools/hourly_multi_edge_lab.py --self-test` → OK.
- One real cycle at `2026-12-02T19:36Z` booked 11 g2 picks; geometry confirmed in the log:
  BTCUSDT 59792 → TP 60667 / SL 59354 (2:1), MSFT 476.24 → 507.28 / 460.72 (2:1).
- `--scorecard` wrote `performance.json` / `PERFORMANCE.md` with the books table:
  `g1 66.7% break-even, n=1` · `g2 33.3%, n=0`, both `INSUFFICIENT`.

## Limits (still true)

- **No verdict exists yet.** g2 has 0 closes; H-282's g1 book has 1 close and its cohort
  resolves from 2026-12-03 onward. Neither can be called.
- **g1 cannot be rescued by data volume.** At 1:2 its break-even is 66.7% before costs; its
  30-close verdict mostly reports that the geometry needed a hit rate the signals never had.
- **Same signals.** H-283 re-books the same families and instruments, so it is a geometry test,
  not an independent edge test, and it cannot confirm the signal on its own.
- **Slippage model is still flat** (`cost_bp` only) and 1-minute bars are still the fill source.
- **Cron:** last unattended tick was 18:40Z; the 19:40Z tick had not fired at the time of this
  note. The 19:36Z cycle was run manually with `--force`, so that hour holds two cohorts
  (g1 19:40-empty, g2 19:36) — nothing scored, and the 50-minute guard still applies to cron.
