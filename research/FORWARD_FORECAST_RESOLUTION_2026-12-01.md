# Forward forecast resolution — first live read, 2026-12-01

**Harness:** `tools/research/monitor_forecasts.py` · **Source:**
`research/live_forecasts_2026-11-30.jsonl` (logged 2026-11-30, before the US open)
· Real bars from `data/cache/`.

## Result

```
forecasts: 11 | resolved: 8 | pending: 3
hit rate:  0.625 (n=8) | up-rate: 0.375 | base rate quoted: 0.522
Brier:     model 0.2391  vs  base-rate 0.2365   -> base rate is BETTER
```

| symbol | bar / h | call | p | realised | outcome |
|---|---|---|---|---:|---|
| SPY | 1d / 1 | UP | 0.548 | +0.6316% | HIT |
| QQQ | 1d / 1 | UP | 0.557 | +1.0999% | HIT |
| NVDA | 1d / 1 | UP | 0.542 | +1.3689% | HIT |
| AAPL | 1d / 1 | UP | 0.519 | −1.2662% | miss |
| MSFT | 1d / 1 | UP | 0.518 | −1.1464% | miss |
| ETHUSDT | 1h / 4 | UP | 0.540 | −0.2095% | miss |
| ETHUSDT | 1h / 1 | DOWN | 0.482 | −0.1997% | HIT |
| BTCUSDT | 1h / 1 | DOWN | 0.491 | −0.1779% | HIT |

Calibration, quoted probability vs realised up-rate:

| bucket | n | realised up-rate | mean quoted |
|---|---:|---:|---:|
| p ∈ [0.47, 0.53) | 4 | **0.000** | 0.503 |
| p ∈ [0.53, 0.60) | 4 | **0.750** | 0.547 |

## What this does and does not say

**It does not show an edge.** The proper scoring rule disagrees with the hit rate:
the model's Brier score is *worse* than simply forecasting the base rate. 0.625 on
n=8 is 5 hits; under a 0.522 base rate the expected count is 4.2, so this is one
coin-flip's worth of variation, not information.

The one interesting shape is the calibration split: every call in the low bucket
went down (0/4 up) and three of four in the high bucket went up (0.750 vs 0.547
quoted). That is the direction a working model would show — but at n=4 per
bucket it is not evidence, and the Brier score already says the probabilities are
not adding value.

**The candidate did not confirm.** ETHUSDT 4h/16h was the only cell of 512 that
cleared its gate in the matrix, and it is the one labelled "candidate edge,
forward-test only". Its first live call **missed** (−0.2095% against an UP call).
One miss settles nothing; it is recorded because the ledger is supposed to
accumulate exactly this kind of row.

## Standing verdict, unchanged

From `research/PREDICTABILITY_MATRIX_2026-11-30.md`: 512 honest cells, **one**
gate pass, and that pass dies on multiplicity (Bonferroni p = 1.000). Mean AUC
across all cells is **0.5050**; the max (0.5544) is 3.07 SD above the mean, while
the expected maximum of 512 pure-noise draws is ≈ 3.5 SD. No asset class in this
estate has a demonstrated directional edge at 1h/4h/1d/2d/3d/5d/7d.

Per-class mean AUC (lift over shuffled null):

| class | best horizon | mean AUC | lift | cells passing gate |
|---|---|---:|---:|---:|
| CRYPTO | 1d h=1 | 0.519 | +0.025 | 0 |
| CRYPTO | 4h h=4 | 0.511 | +0.008 | 1 (ETH) |
| STOCKS | 1h h=1 | 0.511 | +0.012 | 0 |
| STOCKS | 1d h=1 | 0.507 | +0.007 | 0 |
| ETF | 1h h=1 | 0.503 | −0.000 | 0 |
| ETF | 1d h=1 | 0.506 | +0.007 | 0 |
| FUTURES/FOREX/OTHER | 1d h=1 | 0.502 | +0.005 | 0 |

## What would change it

Roughly **300 resolved non-overlapping trades** on the ETH cell before a
Bonferroni-corrected claim is possible; at one 16h call per pass that is a long
clock. Until then every quoted probability in `live_forecasts_*.jsonl` carries a
95% interval that contains the base rate, and is a guess with a well-behaved
histogram rather than a forecast that has earned trust.
