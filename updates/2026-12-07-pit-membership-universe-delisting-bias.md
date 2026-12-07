# PIT universe: from "names that still exist" to index membership

**Date:** 2026-12-07
**Files:** `tools/index_constituents.py` (new), `tools/pit_universe_check.py`,
`tools/forward_clock_frontier.py`, `tests/test_index_constituents.py` (new),
`tests/test_forward_clock_pit.py`, `reports/forward/*`
**Related:** `updates/2026-12-07-frontier-forward-clock-and-pit-check.md`

## What was broken (and why it mattered)

`pit_universe_check.py` rebuilt the universe at each entry date from
`data/cache/hub_scan/`, which only contains symbols that still exist. That removed
*selection by hindsight* — the fixed AAPL/MSFT/NVDA set was chosen in 2026 — but not
*delisting bias*: a company that was in the index in 2008 and went to zero in 2009
was never in the panel, so the rule was scored on an all-survivors sample. The
report said so, but a caveat is not a fix.

## The source

`github.com/fja05680/sp500` (public, free): point-in-time S&P 500 membership and a
ticker start/end table.

- **2,720 snapshots**, 1996-01-02 → 2026-08-18, latest 503 members.
- **1,209 unique tickers**, including delisted ones (`AAMRQ`, `ABKFQ`, `AET`, …).
- Membership is reconstructed from public change records, not official S&P data;
  `data/cache/index_constituents/meta.json` records the URL, fetch time and caveat.

Price history is fetched per ticker into `data/cache/index_constituents/prices/`
(gitignored, 512 MB) with a manifest. Result today: **762 priced, 447 unpriced**
(the removed/acquired names free sources no longer serve).

## What changed

| Change | Detail |
|---|---|
| New source module | `tools/index_constituents.py`: `--refresh`, `--fetch-prices`, `--reconcile`, `--stats`; `members_on(date)`, `intervals()`, `all_tickers()`, `load_prices()`, `coverage()` |
| Membership universe | `pit_universe_check.membership_trades()` ranks the constituents **in force at each month-end**, so a delisted member is traded while it was a member and drops out when its prices end |
| Published verdict | `pit[*].verdict` is now the **membership** result; the panel result is kept as `panel` for comparison (the clock's contract is unchanged: same keys, same vocabulary) |
| Coverage measured, not assumed | `coverage_summary()` reports median/min % of constituents priced per month and the count/example list of unpriced ex-members |
| Write-on-change | both tools now skip rewriting `reports/forward/*` when only `generated_at` moved (see "Churn" below) |

## Result — two specs were panel artifacts

Membership universe, 371 entry months, 10 bps round trip, 63-bar hold:

| spec | fixed-3 clustered t | membership n | mean | clustered t | verdict |
|---|---|---|---|---|---|
| `lb21_top1` | 8.93 | 371 | 7.20 | **1.78** | **UNIVERSE_DEPENDENT** |
| `lb21_top2` | 8.08 | 742 | 5.36 | **2.32** | **UNIVERSE_DEPENDENT** |
| `lb63_top1` | 9.25 | 371 | 7.00 | 3.49 | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top2` | 8.31 | 742 | 5.89 | 4.71 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top1` | 8.66 | 371 | 6.63 | 3.68 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top2` | 8.17 | 742 | 7.18 | 5.53 | HOLDS_ON_PIT_UNIVERSE |

The panel universe had every spec at clustered t 5.9–7.9; on real membership the
21-day lookback falls to 1.78 / 2.32. That is the survivorship premium being
priced out, and it is exactly the failure the caveat warned about.

**Consequence for the registry:** H-317 (`lb21_top1`) and H-318 (`lb21_top2`) now
show `UNIVERSE_DEPENDENT` in `reports/forward/frontier_clock.md`, so
`promotion_allowed` stays **false** even if their forward gate later passes.
H-319…H-322 keep `PIT_HOLDS_DELISTING_BIAS_REMAINS` — promotable, never clean.

## Three bugs found while building it

1. **762 price files had no dates.** `yf.download` returned an index that was not
   named `Date`, and `to_csv(index=False)` wrote only the quote columns. Caught by
   inspecting the cache; `fetch_one` now does `reset_index()`, hard-fails without a
   `Date` column, and `load_prices()` refuses undated files so they can never count
   as priced coverage. Pinned by `test_load_prices_rejects_undated_cache_entries`.
2. **A rate-limited re-fetch marked good files FAILED.** Yahoo 429s near the end of
   the run overwrote 762 `OK` records with `FAILED`. `--reconcile` rebuilds the
   manifest from the files on disk, and `fetch_one` now recovers the record from an
   existing dated file instead of downgrading it.
3. **The write-gate never fired.** `clustered_ci95` is a tuple in a fresh document
   and a list after a JSON round-trip, so `_changed()` compared unequal every run and
   rewrote the reports anyway. Fixed with a canonicalising `_canon()`; pinned by
   `test_write_gate_treats_tuples_as_lists`.

## Churn: not auto-committed, made unnecessary

The scheduled tick was dirtying `reports/forward/*` every day for no reason but
`generated_at`. The answer is **not** a workflow that commits timestamp noise (it
would also have to fight the repo's `[skip ci]`/infinite-loop rules) — it is to write
only on a real change. Verified: two consecutive ticks leave all four report files
byte-identical and `frontier_clock_log.jsonl` at 2 rows.

## Verification

- `pytest tests/test_index_constituents.py tests/test_forward_clock_pit.py -q` → **26 passed**.
- `py_compile` on the three tools → OK.
- `index_constituents.py --stats` → 2,720 snapshots, 762 priced / 447 unpriced,
  coverage median 72.6 % (min 54.8 %, latest 100 %).
- `pit_universe_check.py` → 15 s, 4 HOLDS / 2 UNIVERSE_DEPENDENT.
- `forward_clock_frontier.py` → 7 UNTESTED, H-317/H-318 non-promotable, log unchanged.

## Limits — stated, not hidden

- **447 ex-members remain unpriced**; they are disproportionately the losers, so any
  surviving edge is an **upper bound**. Coverage reduces delisting bias, it does not
  remove it.
- Membership is reconstructed from public records, not official S&P data.
- Prices are split-adjusted closes (no dividend adjustment), consistent with the rest
  of the panel, which mildly understates high-dividend names.
- `data/cache/index_constituents/` is gitignored: CI cannot recompute this without
  `--refresh` + `--fetch-prices`.

PAPER ONLY. No capital, no orders.
