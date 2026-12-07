# Point-in-time universe check — equity momentum frontier entries

Generated 2026-12-07T20:02:54+00:00 UTC · universe: **membership** · 16 panel symbols (762 priced constituents) · cost 10 bps · hold 63 bars · gate clustered t ≥ 2.69

The registered specs rank a fixed AAPL/MSFT/NVDA set chosen in 2026. This re-runs the same rule on the names that were actually eligible at each entry date, so the ranking cannot use hindsight.

## Membership universe (published verdict)

| spec | fixed-3 clustered t | n | mean | clustered t | clusters | priced constituents | verdict |
|---|---|---|---|---|---|---|---|
| `lb21_top1` | 8.93 | 371 | 7.2 | 1.78 | 371 | 72.6% (min 54.8%) | **UNIVERSE_DEPENDENT** |
| `lb21_top2` | 8.08 | 742 | 5.36 | 2.32 | 371 | 72.6% (min 54.8%) | **UNIVERSE_DEPENDENT** |
| `lb63_top1` | 9.25 | 371 | 7.0 | 3.49 | 371 | 72.6% (min 54.8%) | **HOLDS_ON_PIT_UNIVERSE** |
| `lb63_top2` | 8.31 | 742 | 5.89 | 4.71 | 371 | 72.6% (min 54.8%) | **HOLDS_ON_PIT_UNIVERSE** |
| `lb126_top1` | 8.66 | 371 | 6.63 | 3.68 | 371 | 72.6% (min 54.8%) | **HOLDS_ON_PIT_UNIVERSE** |
| `lb126_top2` | 8.17 | 742 | 7.18 | 5.53 | 371 | 72.6% (min 54.8%) | **HOLDS_ON_PIT_UNIVERSE** |

## Panel universe (comparison)

| spec | fixed-3 n | fixed-3 clustered t | panel n | panel mean | panel clustered t | clusters | median eligible | verdict |
|---|---|---|---|---|---|---|---|---|
| `lb21_top1` | 488 | 8.93 | 488 | 6.29 | 5.91 | 488 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb21_top2` | 668 | 8.08 | 810 | 4.95 | 6.3 | 405 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top1` | 486 | 9.25 | 486 | 7.68 | 7.19 | 486 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top2` | 664 | 8.31 | 806 | 5.94 | 7.23 | 403 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top1` | 483 | 8.66 | 483 | 7.23 | 6.67 | 483 | 10 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top2` | 658 | 8.17 | 800 | 6.28 | 7.86 | 400 | 10 | HOLDS_ON_PIT_UNIVERSE |

## Delisting coverage — what the membership test still cannot see

* Monthly coverage of the index: median **72.6%** of constituents priced (worst month **54.8%**), across 372 month-ends.
* **447** tickers that were index members and are no longer are still unpriced (delisted or acquired, no free history): AABA, AAMRQ, ABC, ABKFQ, ABMD, ABS, ACAS, ACKH, ACS, ADS, AET, AFS.A ….
* Those missing names are disproportionately the losers, so whatever edge survives here is an **upper bound**: coverage reduces the bias, it does not remove it.
* Pessimistic bound (a missing name displaces one pick per month and returns -25.0% per hold): see the table above; the per-spec break-even return is in `pit_universe_check.json`.
* Membership is reconstructed from public change records (`github.com/fja05680/sp500`), not official S&P data.

| spec (membership) | most-used symbols |
|---|---|
| `lb21_top1` | EP×23, AMD×10, CPWR×10, MU×9, DDS×7, QCOM×7 |
| `lb21_top2` | EP×30, AMD×27, MU×16, NVDA×13, CPWR×12, NFLX×12 |
| `lb63_top1` | EP×25, AMD×23, NVDA×13, ATI×12, AAPL×10, NFLX×10 |
| `lb63_top2` | AMD×37, EP×30, NVDA×28, NFLX×16, AAPL×15, MU×15 |
| `lb126_top1` | AMD×19, NVDA×19, EP×18, NFLX×14, AAPL×11, MU×8 |
| `lb126_top2` | NVDA×35, AMD×31, EP×21, NFLX×20, MU×17, AAPL×16 |

## What this does and does not fix

* Removes **selection by hindsight**: the universe is rebuilt from names eligible at each month-end, not the three that won by 2026.
* Reduces **delisting bias**: an index member that later went to zero is ranked while it was a member, whenever its price history survives.
* Does **not** eliminate it: the missing constituent-months are the names with no free price history, and they are mostly failures.
* A spec whose edge disappears on the PIT universe is `UNIVERSE_DEPENDENT` and its forward PASS (if any) is not promotable.

PAPER ONLY.
