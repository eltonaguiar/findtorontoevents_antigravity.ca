# Squad 1 - Technical Strategies (2y daily, yfinance)

Generated: 2026-12-03T19:13:41Z  |  PAPER ONLY - no orders.
Lookahead guard: signal on close, entry next open, exit open after exit signal, 1-bar delay; cost 10 bps round trip.
Gates: n>=30, Wilson lower>50%, bootstrap CI lower>0 (2000 resamples, seed 42), >=2/3 thirds positive.

## Aggregate per strategy (pooled across symbols)

| Strategy | n | WR | PF | avg PnL% | median PnL% | Wilson lo | Boot lo | Thirds | Sharpe | Gates |
|---|---|---|---|---|---|---|---|---|---|---|
| engulfing_hammer | 2 | 0.500 | 0.01 | -6.9504 | -6.9504 | 0.095 | -14.0052 | 0/3 | -0.70 | fail |
| bollinger_mr | 110 | 0.673 | 1.32 | 0.7853 | 1.4551 | 0.581 | -0.8550 | 3/3 | 0.09 | fail |
| rsi2_pullback | 111 | 0.640 | 1.07 | 0.0845 | 0.4435 | 0.547 | -0.7278 | 2/3 | 0.02 | fail |
| keltner_compression | 33 | 0.515 | 1.29 | 0.7148 | 0.0230 | 0.352 | -1.7759 | 3/3 | 0.09 | fail |
| donchian_20_55 | 97 | 0.351 | 1.06 | 0.1885 | -1.1618 | 0.263 | -1.9327 | 2/3 | 0.02 | fail |
| macd_rsi | 185 | 0.324 | 0.88 | -0.2727 | -0.8753 | 0.261 | -1.3771 | 2/3 | -0.04 | fail |

Passing strategies: none
Best by Sharpe: {'strategy': 'keltner_compression', 'sharpe': 0.093908}

## No cell passed - closest non-passing profiles

- rsi2_pullback::ETH-USD: n=11, WR=0.727, Wilson lo=0.434, boot lo=0.8074, thirds=3/3, fails=n,wilson
- rsi2_pullback::NVDA: n=12, WR=0.750, Wilson lo=0.468, boot lo=-4.9887, thirds=2/3, fails=n,wilson,bootstrap
- bollinger_mr::SPY: n=11, WR=0.727, Wilson lo=0.434, boot lo=-0.3060, thirds=3/3, fails=n,wilson,bootstrap
- bollinger_mr::SOL-USD: n=13, WR=0.692, Wilson lo=0.424, boot lo=-6.9586, thirds=2/3, fails=n,wilson,bootstrap
- rsi2_pullback::QQQ: n=14, WR=0.571, Wilson lo=0.326, boot lo=-0.6032, thirds=2/3, fails=n,wilson,bootstrap
- bollinger_mr::EURUSD=X: n=10, WR=0.600, Wilson lo=0.313, boot lo=-0.7485, thirds=2/3, fails=n,wilson,bootstrap
- macd_rsi::SOL-USD: n=13, WR=0.462, Wilson lo=0.232, boot lo=-7.1441, thirds=2/3, fails=n,wilson,bootstrap
- macd_rsi::EURUSD=X: n=17, WR=0.412, Wilson lo=0.216, boot lo=-0.2607, thirds=2/3, fails=n,wilson,bootstrap

## Rules

- **engulfing_hammer**: bullish engulfing + hammer (lower wick >= 2x body, upper wick <= body); hold 5 bars
- **bollinger_mr**: long when close < 20d lower band (2sd); exit when close >= 20d mid
- **rsi2_pullback**: RSI(2) < 10 while close > 200d SMA; exit RSI(2) > 60
- **keltner_compression**: BB width in bottom 20% of 100d, then close > EMA20+2ATR; exit close < EMA20
- **donchian_20_55**: close > prior 20d high and > 55d SMA; exit close < prior 10d low
- **macd_rsi**: MACD(12,26,9) crosses up with RSI(14) > 50; exit MACD below signal
