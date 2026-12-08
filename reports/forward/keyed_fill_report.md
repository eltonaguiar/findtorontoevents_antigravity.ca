# Keyed delisting fill — progress and verdict movement

Generated 2026-12-08T12:36:05+00:00 UTC · baseline 2026-12-07T22:30:16+00:00

| metric | now | change vs baseline |
|---|---|---|
| priced constituents | 821 | +47 |
| unpriced ex-members | 389 | -46 |
| of those, rename-mappable | 0 | -11 |
| priced via a rename | 8 | +8 |
| failed on a stale pre-keyed verdict | 263 | — |
| median monthly coverage | 81.9% | +8.1% |
| worst month | 61.6% | +5.5% |

Manifest state: **821** priced · **110** pending · **280** failed (a pending record is one the keyed source never answered, usually the hourly quota; a failed record is an answer that carried no bars, and **263** of those failures were issued before the keyed source was ever asked - `--stale-failed N` requeues them).

## Published verdicts

| spec | clustered t | n | mean % | verdict | change |
|---|---|---|---|---|---|
| `lb21_top1` | 1.69 | 371 | 6.83 | **UNIVERSE_DEPENDENT** | UNIVERSE_DEPENDENT -> UNIVERSE_DEPENDENT (t 1.79 -> 1.69) |
| `lb21_top2` | 2.14 | 742 | 4.94 | **UNIVERSE_DEPENDENT** | UNIVERSE_DEPENDENT -> UNIVERSE_DEPENDENT (t 2.3 -> 2.14) |
| `lb63_top1` | 3.32 | 371 | 6.42 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 3.44 -> 3.32) |
| `lb63_top2` | 4.58 | 742 | 5.7 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 4.68 -> 4.58) |
| `lb126_top1` | 3.63 | 371 | 6.6 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 3.68 -> 3.63) |
| `lb126_top2` | 5.29 | 742 | 6.66 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 5.54 -> 5.29) |

## Reading

* No verdict moved. Coverage is filling in without changing the answer yet — which is the expected direction: the names still missing are mostly dead tickers, and pricing them adds losers.
* Still unpriced examples: ABKFQ, ABS, ACKH, ADS, AFS.A, AGC, AHM, AL, ALTR, ANDW, ANTM, APCC

PAPER ONLY.
