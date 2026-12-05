# KYT exposure-matched benchmark

Generated 2026-12-04T11:28:22.983568+00:00. Window 2020-04-10..2026-12-04 (common calendar of all three symbols). PAPER ONLY.

Calmar is scale-invariant: a rule that is in the market a third of the time earns roughly a third of the return with roughly a third of the drawdown, so it can beat buy-and-hold's Calmar without any timing skill. The question is therefore not "is Calmar higher?" but "does the rule beat the same position grid shifted to random dates?" (joint circular shift: exact exposure, same block lengths, same cross-symbol co-movement).

Buy-and-hold equal weight: CAGR 70.9%, maxDD -85.5%, Calmar 0.829.

| rule | exposure | CAGR | maxDD | Calmar | shifted median Calmar | p(Calmar) | p(CAGR) | SMA200 Calmar | verdict |
|---|---|---|---|---|---|---|---|---|---|
| keltner_up_h10 | 40% | 61.2% | -38.2% | 1.602 | 0.32 | 0.016 | 0.014 | 1.473 | **TIMING** |
| donchian20_h10 | 42% | 53.6% | -31.4% | 1.706 | 0.297 | 0.016 | 0.012 | 1.473 | **TIMING** |
| bb_break_up_h10 | 40% | 48.4% | -29.1% | 1.665 | 0.291 | 0.017 | 0.012 | 1.473 | **TIMING** |
| vol_break_h10 | 27% | 44.9% | -18.1% | 2.481 | 0.216 | 0.008 | 0.008 | 1.473 | **TIMING** |

Verdict key: TIMING = beats the time-shifted null on both Calmar and CAGR at p<=0.05; EXPOSURE = holds the same days at random just as well (p>=0.10); NO_GAIN_OVER_SMA = the trivial 200d-SMA filter's Calmar already matches it; WEAK = neither.

The portfolio leg is gross of cost; per-symbol rows in the JSON charge the 20 bps round trip. The SMA200 comparator is also gross of cost, which flatters it.
