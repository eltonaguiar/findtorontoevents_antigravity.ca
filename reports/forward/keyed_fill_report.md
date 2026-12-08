# Keyed delisting fill — progress and verdict movement

Generated 2026-12-08T01:05:32+00:00 UTC · baseline 2026-12-07T22:30:16+00:00

| metric | now | change vs baseline |
|---|---|---|
| priced constituents | 792 | +18 |
| unpriced ex-members | 417 | -18 |
| of those, rename-mappable | 0 | -11 |
| priced via a rename | 1 | +1 |
| median monthly coverage | 76.3% | +2.5% |
| worst month | 56.9% | +0.8% |

Manifest state: **792** priced · **117** pending · **300** failed (a pending record is one the keyed source never answered, usually the hourly quota; a failed record is an answer that carried no bars).

## Published verdicts

| spec | clustered t | n | mean % | verdict | change |
|---|---|---|---|---|---|
| `lb21_top1` | 1.8 | 371 | 7.29 | **UNIVERSE_DEPENDENT** | UNIVERSE_DEPENDENT -> UNIVERSE_DEPENDENT (t 1.79 -> 1.8) |
| `lb21_top2` | 2.21 | 742 | 5.12 | **UNIVERSE_DEPENDENT** | UNIVERSE_DEPENDENT -> UNIVERSE_DEPENDENT (t 2.3 -> 2.21) |
| `lb63_top1` | 3.28 | 371 | 6.55 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 3.44 -> 3.28) |
| `lb63_top2` | 4.61 | 742 | 5.77 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 4.68 -> 4.61) |
| `lb126_top1` | 3.69 | 371 | 6.63 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 3.68 -> 3.69) |
| `lb126_top2` | 5.47 | 742 | 7.09 | **HOLDS_ON_PIT_UNIVERSE** | HOLDS_ON_PIT_UNIVERSE -> HOLDS_ON_PIT_UNIVERSE (t 5.54 -> 5.47) |

## Reading

* No verdict moved. Coverage is filling in without changing the answer yet — which is the expected direction: the names still missing are mostly dead tickers, and pricing them adds losers.
* Still unpriced examples: ABKFQ, ABS, ACKH, ADS, AFS.A, AGC, AHM, AL, ALTR, ANDW, ANTM, APCC

PAPER ONLY.
