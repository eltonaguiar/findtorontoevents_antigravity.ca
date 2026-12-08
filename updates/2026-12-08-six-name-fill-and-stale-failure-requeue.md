# Six named ex-members priced, and the yfinance-era failure backlog requeued

**Date:** 2026-12-08 · **Branch:** `fix/consult-multi-key-repair` · **PAPER ONLY**

## 1. The six remaining collided names are priced

The names left unpriced after the alias fix all turned out to be reachable; the
quota, not the data, was what blocked them.

| ticker | status | rows | first | last | note |
|---|---|---|---|---|---|
| TMK | OK | 6218 | 1994-11-28 | 2019-08-08 | via alias → `GL` (Tiingo's Tamaska collision) |
| TWX | OK | 5930 | 1994-11-28 | 2018-06-15 | |
| TGNA | OK | 5669 | 1994-11-28 | 2017-06-02 | |
| STJ | OK | 5567 | 1994-11-28 | 2017-01-05 | |
| TIF | OK | 5447 | 1999-05-18 | 2021-01-07 | |
| CTXS | OK | 6023 | 1998-10-27 | 2022-10-03 | |

All six had carried a yfinance-era `no rows (likely delisted)` verdict. None of
them is delisted in the sense that mattered: each series ends on its real
acquisition or merger date, which is exactly where the membership window clips it.

## 2. Coverage movement

Against the 11:35 report (the previous checkpoint) and the 22:30 baseline:

| metric | 11:35 | now | vs 11:35 | vs baseline |
|---|---|---|---|---|
| priced constituents | 808 | **821** | +13 | +47 |
| unpriced ex-members | 402 | **389** | −13 | −46 |
| median monthly coverage | 79.3% | **81.9%** | +2.6% | +8.1% |
| worst month | 59.5% | **61.6%** | +2.1% | +5.5% |

**No verdict class moved**, and the direction is the expected one — pricing dead
tickers adds losers:

| spec | before | after | verdict |
|---|---|---|---|
| `lb21_top1` | 1.78 | **1.69** | UNIVERSE_DEPENDENT |
| `lb21_top2` | 2.23 | **2.14** | UNIVERSE_DEPENDENT |
| `lb63_top1` | 3.12 | 3.32 | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top2` | 4.70 | 4.58 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top1` | 3.70 | 3.63 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top2` | 5.29 | 5.29 | HOLDS_ON_PIT_UNIVERSE |

The 21-bar specs weakening further while the wider books hold is consistent with
today's retirement decision; it is not new evidence for or against it.

## 3. The stale-failure backlog

`status == FAILED` with **no `source` field** is the fingerprint of the retired
yfinance fetcher: a keyed attempt always records which source answered. There
were **276** such records, every one carrying the same reason, `no rows (likely
delisted)` — a verdict that BK, MMC, GPS and TMK have already shown to be wrong.

New in `tools/index_constituents.py`:

```
python3 tools/index_constituents.py --fetch-keyed --stale-failed 25 --sleep 8
```

* `stale_failed(manifest)` lists FAILED records that carry no `source`.
* `stale_failed_ranked(n)` orders them by **unpriced member-months** (the same
  weight the ranked queue uses), ties alphabetical, with still-current members
  appended rather than dropped.
* `--stale-failed N` requeues that many through the keyed path; `--tickers`
  still wins when both are given.

First batch (quota ran out after 8 requests, ~7 were available this hour):

| asked | result |
|---|---|
| GAS, SIAL, MWV, JNPR, RDC, X, LSI | OK (1422–5283 rows each) |
| PLL | FAILED, `source: tiingo` — a real no-bars answer under that symbol |

`PLL` is Pall Corp (acquired by Danaher in 2015). Unlike BK/MMC/GPS/TMK there is
no evidence yet of a *different* live symbol hiding behind it, so it is left as a
keyed failure rather than guessed into an alias.

The backlog now reads **263** stale failures, down from 276 at the start of the
session — 13 records converted across the two batches (the six named names plus
the seven priced here; one of the six already carried a `source` and so was never
in this set). `tools/keyed_fill_report.py` prints the count and its movement so it
cannot drift back into a footnote.

## 4. Why the crontab was not changed

The `:05` job already takes `--ranked 40`, and that queue selects every record
whose status is not OK in member-month order — the stale failures are in it. The
new flag exists for *targeted* requeues when the hourly allocation is short, which
is the normal state right now: two runs today stopped at the queue head having
spent zero requests on real answers.

## Verification

* `python3 -m pytest tests/test_index_constituents.py tests/test_lb21_rule_sweep.py -q`
  → 24 passed (2 new stale-failure tests, 2 new H-325 tests).
* `python3 tools/index_constituents.py --reconcile` → 0 records to fix (the
  manifest already agrees with the cached files).
* `python3 tools/pit_universe_check.py` → 4 HOLDS / 2 UNIVERSE_DEPENDENT, unchanged
  in class; `keyed_fill_report.py` and `keyed_fill_blocks.py --write` regenerated.

PAPER ONLY. No live orders, no capital.
