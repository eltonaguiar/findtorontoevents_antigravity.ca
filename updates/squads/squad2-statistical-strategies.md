# Squad 2 - Statistical Strategies (3y daily, yfinance)

Generated: 2026-12-03T19:13:49Z  |  PAPER ONLY - no orders.
Lookahead guard: signal on close, entry next open, exit open after exit signal; 10 bps round trip.
Gates: n>=30, Wilson lower>50%, bootstrap CI lower>0 (2000 resamples, seed 42), >=2/3 thirds positive.

## Aggregate per strategy (pooled across symbols)

| Strategy | n | WR | PF | avg PnL% | median PnL% | Wilson lo | Boot lo | Thirds | Sharpe | Gates |
|---|---|---|---|---|---|---|---|---|---|---|
| tsmom_3_6_12m | 180 | 0.300 | 0.96 | -0.1340 | -0.7150 | 0.238 | -1.8363 | 2/3 | -0.01 | fail |
| cross_sectional_momentum | 76 | 0.553 | 1.83 | 3.5118 | 0.3060 | 0.441 | -0.3584 | 2/3 | 0.19 | fail |
| xs_mean_reversion_5d | 890 | 0.526 | 1.10 | 0.1784 | 0.1184 | 0.493 | -0.2695 | 1/3 | 0.03 | fail |
| donchian_adx20 | 146 | 0.363 | 0.98 | -0.0639 | -1.2737 | 0.289 | -1.8501 | 2/3 | -0.01 | fail |

Passing strategies: none
Best by Sharpe: {'strategy': 'cross_sectional_momentum', 'sharpe': 0.191221}

## No cell passed - closest non-passing profiles

- xs_mean_reversion_5d::ETH-USD: n=110, WR=0.627, Wilson lo=0.534, boot lo=-0.2675, thirds=2/3, fails=bootstrap
- xs_mean_reversion_5d::SOL-USD: n=110, WR=0.618, Wilson lo=0.525, boot lo=-1.4736, thirds=2/3, fails=bootstrap
- xs_mean_reversion_5d::SPY: n=51, WR=0.647, Wilson lo=0.510, boot lo=-0.0099, thirds=2/3, fails=bootstrap
- xs_mean_reversion_5d::JPM: n=90, WR=0.578, Wilson lo=0.475, boot lo=-0.4429, thirds=2/3, fails=wilson,bootstrap
- xs_mean_reversion_5d::QQQ: n=70, WR=0.514, Wilson lo=0.400, boot lo=-0.6846, thirds=2/3, fails=wilson,bootstrap
- xs_mean_reversion_5d::BTC-USD: n=101, WR=0.554, Wilson lo=0.457, boot lo=-1.1333, thirds=1/3, fails=wilson,bootstrap,thirds
- xs_mean_reversion_5d::NVDA: n=99, WR=0.505, Wilson lo=0.408, boot lo=-1.4961, thirds=1/3, fails=wilson,bootstrap,thirds
- xs_mean_reversion_5d::TLT: n=96, WR=0.406, Wilson lo=0.313, boot lo=-0.5022, thirds=0/3, fails=wilson,bootstrap,thirds

## Rules

- **tsmom_3_6_12m**: majority of 3/6/12m returns positive -> long, negative -> short; exit when score decays
- **cross_sectional_momentum**: monthly, long top-3 / short bottom-3 by 126d return, held 21 bars
- **xs_mean_reversion_5d**: every 5 bars, long worst-3 / short best-3 by 5d return
- **donchian_adx20**: close > prior 20d high with ADX(14) > 20; exit close < prior 10d low
