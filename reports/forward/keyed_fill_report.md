# Keyed delisting fill — progress and verdict movement

Generated 2026-12-08T12:05:02+00:00 UTC · baseline 2026-12-07T22:30:16+00:00

| metric | now | change vs baseline |
|---|---|---|
| priced constituents | 808 | +34 |
| unpriced ex-members | 402 | -33 |
| of those, rename-mappable | 0 | -11 |
| priced via a rename | 7 | +7 |
| median monthly coverage | 79.3% | +5.5% |
| worst month | 59.5% | +3.4% |

Manifest state: **808** priced · **111** pending · **292** failed (a pending record is one the keyed source never answered, usually the hourly quota; a failed record is an answer that carried no bars).

## Published verdicts

| spec | clustered t | n | mean % | verdict | change |
|---|---|---|---|---|---|
| `lb21_top1` | 1.78 | 371 | 7.23 | **UNIVERSE_DEPENDENT** | UNIVERSE_DEPENDENT -> UNIVERSE_DEPENDENT (t 1.79 -> 1.78) |
| `lb21_top2` | 2.23 | 742 | 5.18 | **UNIVERSE_DEPENDENT** | UNIVERSE_DEPENDENT -> UNIVERSE_DEPENDENT (t 2.3 -> 2.23) |
| `lb63_top1` | 3.12 | 371 | 6.09 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 3.44 -> 3.12) |
| `lb63_top2` | 4.7 | 742 | 5.8 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 4.68 -> 4.7) |
| `lb126_top1` | 3.7 | 371 | 6.66 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 3.68 -> 3.7) |
| `lb126_top2` | 5.29 | 742 | 6.82 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 5.54 -> 5.29) |

## Reading

* No verdict moved. Coverage is filling in without changing the answer yet — which is the expected direction: the names still missing are mostly dead tickers, and pricing them adds losers.
* Still unpriced examples: ABKFQ, ABS, ACKH, ADS, AFS.A, AGC, AHM, AL, ALTR, ANDW, ANTM, APCC

PAPER ONLY.
