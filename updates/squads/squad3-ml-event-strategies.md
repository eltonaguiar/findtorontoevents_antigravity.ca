# Squad 3 - ML / Event Strategies (3y daily, yfinance)

Generated: 2026-12-03T19:15:12Z  |  PAPER ONLY - no orders.
Lookahead guard: point-in-time features on close; purged walk-forward with a 10-row embargo; 10 bps round trip.

## A. Meta-labeling on the Donchian primary (GradientBoosting depth 2)

Pooled across symbols (time-ordered, purged walk-forward - the headline):
- Brier (model): **0.2896**
- Brier (base rate): 0.2206
- Improvement: -0.0690
- Calibration slope: 0.053 (1.0 = well calibrated)
- Pooled test trades: 70 of 116 labeled

Per-symbol walk-forward (INSUFFICIENT where a symbol has <40 labeled trades):
- Mean Brier (model): UNMEASURED
- Mean Brier (base rate): UNMEASURED
- Mean calibration slope: UNMEASURED
- Primary pooled: n=163, WR=0.380, PF=1.22, gates=fail

| Symbol | Status | n test | Base rate | Brier model | Brier base | Calib slope |
|---|---|---|---|---|---|---|
| BTC-USD | INSUFFICIENT | - | - | - | - | - |
| ETH-USD | INSUFFICIENT | - | - | - | - | - |
| SOL-USD | INSUFFICIENT | - | - | - | - | - |
| SPY | INSUFFICIENT | - | - | - | - | - |
| QQQ | INSUFFICIENT | - | - | - | - | - |
| NVDA | INSUFFICIENT | - | - | - | - | - |
| EURUSD=X | INSUFFICIENT | - | - | - | - | - |
| USDJPY=X | INSUFFICIENT | - | - | - | - | - |
| GC=F | INSUFFICIENT | - | - | - | - | - |
| CL=F | INSUFFICIENT | - | - | - | - | - |
| TLT | INSUFFICIENT | - | - | - | - | - |
| GLD | INSUFFICIENT | - | - | - | - | - |

## B. Pair spreads (z-score of log ratio, |z|>2 entry, z=0 exit)

| Pair | n | WR | PF | avg PnL% | Wilson lo | Boot lo | Gates |
|---|---|---|---|---|---|---|---|
| BTC-USD-ETH-USD | 13 | 0.538 | 0.51 | -1.0745 | 0.291 | -3.6938 | fail |
| SPY-QQQ | 11 | 0.727 | 3.45 | 11.7808 | 0.434 | -8.2351 | fail |

## C. Volatility-tercile filter on Donchian (ATR% rank over 252d)

| Tercile | Symbols | Mean of symbol avg PnL% |
|---|---|---|
| low | 12 | 0.6764 |
| mid | 12 | -1.3325 |
| high | 11 | -2.2149 |

Best tercile: {'tercile': 'low', 'mean_avg_pnl_pct': 0.676371}
