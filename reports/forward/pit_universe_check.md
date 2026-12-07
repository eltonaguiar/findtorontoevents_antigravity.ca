# Point-in-time universe check — equity momentum frontier entries

Generated 2026-12-07T23:22:31+00:00 UTC · universe: **membership** · 16 panel symbols (789 priced constituents) · cost 10 bps · hold 63 bars · gate clustered t ≥ 2.69

The registered specs rank a fixed AAPL/MSFT/NVDA set chosen in 2026. This re-runs the same rule on the names that were actually eligible at each entry date, so the ranking cannot use hindsight.

## Membership universe (published verdict)

| spec | fixed-3 clustered t | n | mean | clustered t | clusters | priced constituents | verdict |
|---|---|---|---|---|---|---|---|
| `lb21_top1` | 8.93 | 371 | 7.31 | 1.81 | 371 | 75.9% (min 56.9%) | **UNIVERSE_DEPENDENT** |
| `lb21_top2` | 8.08 | 742 | 5.18 | 2.24 | 371 | 75.9% (min 56.9%) | **UNIVERSE_DEPENDENT** |
| `lb63_top1` | 9.25 | 371 | 6.47 | 3.24 | 371 | 75.9% (min 56.9%) | **HOLDS_ON_PIT_UNIVERSE** |
| `lb63_top2` | 8.32 | 742 | 5.77 | 4.62 | 371 | 75.9% (min 56.9%) | **HOLDS_ON_PIT_UNIVERSE** |
| `lb126_top1` | 8.66 | 371 | 6.67 | 3.71 | 371 | 75.9% (min 56.9%) | **HOLDS_ON_PIT_UNIVERSE** |
| `lb126_top2` | 8.18 | 742 | 7.17 | 5.53 | 371 | 75.9% (min 56.9%) | **HOLDS_ON_PIT_UNIVERSE** |

## Panel universe (comparison)

| spec | fixed-3 n | fixed-3 clustered t | panel n | panel mean | panel clustered t | clusters | median eligible | verdict |
|---|---|---|---|---|---|---|---|---|
| `lb21_top1` | 488 | 8.93 | 488 | 6.29 | 5.9 | 488 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb21_top2` | 668 | 8.08 | 810 | 4.95 | 6.29 | 405 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top1` | 486 | 9.25 | 486 | 7.68 | 7.19 | 486 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top2` | 664 | 8.32 | 806 | 5.94 | 7.24 | 403 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top1` | 483 | 8.66 | 483 | 7.24 | 6.67 | 483 | 10 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top2` | 658 | 8.18 | 800 | 6.28 | 7.87 | 400 | 10 | HOLDS_ON_PIT_UNIVERSE |

## Delisting coverage — what the membership test still cannot see

* Monthly coverage of the index: median **75.9%** of constituents priced (worst month **56.9%**), across 372 month-ends.
* **420** tickers that were index members and are no longer are still unpriced (delisted or acquired, no free history): ABKFQ, ABS, ACKH, ADS, AFS.A, AGC, AHM, AL, ALTR, ANDW, ANTM, APCC ….
* Those missing names are disproportionately the losers, so whatever edge survives here is an **upper bound**: coverage reduces the bias, it does not remove it.
* Pessimistic bound (a missing name displaces one pick per month and returns -25.0% per hold): see the table above; the per-spec break-even return is in `pit_universe_check.json`.
* Membership is reconstructed from public change records (`github.com/fja05680/sp500`), not official S&P data.

| spec (membership) | most-used symbols |
|---|---|
| `lb21_top1` | EP×23, AMD×10, CPWR×10, MU×9, DDS×7, QCOM×7 |
| `lb21_top2` | EP×30, AMD×25, MU×16, NVDA×13, NFLX×12, CPWR×11 |
| `lb63_top1` | EP×25, AMD×23, NVDA×13, ATI×12, AAPL×10, NFLX×10 |
| `lb63_top2` | AMD×36, EP×30, NVDA×27, NFLX×16, AAPL×15, MU×14 |
| `lb126_top1` | AMD×18, EP×18, NVDA×18, NFLX×12, AAPL×11, MU×8 |
| `lb126_top2` | NVDA×35, AMD×30, EP×21, NFLX×20, MU×17, AAPL×16 |

## What this does and does not fix

* Removes **selection by hindsight**: the universe is rebuilt from names eligible at each month-end, not the three that won by 2026.
* Reduces **delisting bias**: an index member that later went to zero is ranked while it was a member, whenever its price history survives.
* Does **not** eliminate it: the missing constituent-months are the names with no free price history, and they are mostly failures.
* A spec whose edge disappears on the PIT universe is `UNIVERSE_DEPENDENT` and its forward PASS (if any) is not promotable.

PAPER ONLY.
