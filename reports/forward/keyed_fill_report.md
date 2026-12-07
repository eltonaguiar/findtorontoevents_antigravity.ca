# Keyed delisting fill — progress and verdict movement

Generated 2026-12-07T23:22:32+00:00 UTC · baseline 2026-12-07T22:30:16+00:00

| metric | now | change vs baseline |
|---|---|---|
| priced constituents | 789 | +15 |
| unpriced ex-members | 420 | -15 |
| of those, rename-mappable | 0 | -11 |
| priced via a rename | 5 | +5 |
| median monthly coverage | 75.9% | +2.1% |
| worst month | 56.9% | +0.8% |

Manifest state: **789** priced · **118** pending · **302** failed (a pending record is one the keyed source never answered, usually the hourly quota; a failed record is an answer that carried no bars).

## Published verdicts

| spec | clustered t | n | mean % | verdict | change |
|---|---|---|---|---|---|
| `lb21_top1` | 1.81 | 371 | 7.31 | **UNIVERSE_DEPENDENT** | UNIVERSE_DEPENDENT -> UNIVERSE_DEPENDENT (t 1.79 -> 1.81) |
| `lb21_top2` | 2.24 | 742 | 5.18 | **UNIVERSE_DEPENDENT** | UNIVERSE_DEPENDENT -> UNIVERSE_DEPENDENT (t 2.3 -> 2.24) |
| `lb63_top1` | 3.24 | 371 | 6.47 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 3.44 -> 3.24) |
| `lb63_top2` | 4.62 | 742 | 5.77 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 4.68 -> 4.62) |
| `lb126_top1` | 3.71 | 371 | 6.67 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 3.68 -> 3.71) |
| `lb126_top2` | 5.53 | 742 | 7.17 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 5.54 -> 5.53) |

## Reading

* No verdict moved. Coverage is filling in without changing the answer yet — which is the expected direction: the names still missing are mostly dead tickers, and pricing them adds losers.
* Still unpriced examples: ABKFQ, ABS, ACKH, ADS, AFS.A, AGC, AHM, AL, ALTR, ANDW, ANTM, APCC

PAPER ONLY.
