# Strategy exploration round-up (2026-12-04)

Goal: find strategies that outperform the current Strategy Hub roster
(`docs/strategy_hub/strategies_hub.json`) from the standard technical-analysis
library, candlestick patterns, and growth-screener methodology
(`starboi-63/growth-stock-screener`).

## What was tested

Two explorers over the cached daily panel (`data/cache/hub_scan`, 7 asset
classes, yfinance auto-adjust):

1. **`tools/strategy_explorer.py`** - 27 families x 7 classes:
   - Classic TA: MACD cross, BB squeeze breakout, Keltner breakout, Supertrend,
     ADX trend, Williams %R, CCI extreme, ROC momentum
   - Candlesticks: engulfing, hammer, inside-bar break, NR7, three white soldiers
   - Mean reversion: Connors RSI(2), BB lower touch in uptrend
   - Growth screener (Minervini/Kell lineage): Minervini trend template, VCP
     contraction, volume dry-up breakout, stage-2 trend template (exact
     `growth_stock_screener/screen/iterations/trend.py` criteria), O'Neil-style
     weighted RS
   - Seasonality: turn of month
   - Short side: 200d breakdown, rally fade, BB upper fade
2. **`tools/market_neutral_explorer.py`** - pairs z-fade, long/short
   cross-sectional momentum, VIX-regime-gated trend.

Every trade enters at the NEXT bar's open, pays per-class round-trip costs, and
is gated with the audit3 statistics: block-bootstrap 95% CI, Deflated Sharpe
Ratio corrected for the full search space (>= 658 trials), chronological
split-half, concentration (<= 60% single symbol), and G8 selection alpha
(pick net - buy-and-hold of the same symbol over the same window).

## Results

- **0 of 191 (family, class) cells reached CANDIDATE or better** (171 in the
  long/short sweep + 20 market-neutral).
- 21 cells passed the H-301 pre-registered IS/OOS survivor rule
  (IS t>=2, OOS t>=2), but every one was **BETA_DOMINANT**: profitable only
  because the asset rose. None beat buy-and-hold (excess CI lower bound > 0).
- Market-neutral companion: 0 of 20 cells at CANDIDATE+ (best DSR 0.08:
  cross-sectional momentum on EQUITY, mean +0.63%/trade, n=326).
- FOREX and BOND showed no edge in any family (all CIs cross zero).
- Short-side families were uniformly weak (best: 200d breakdown on CRYPTO,
  +1.07%/trade, n=134, CI crosses zero).

Classes where long-only rules *did* look strong (all beta):
EQUITY adx_trend (+0.97%, n=2024), roc_momentum (+1.96%, n=1444),
CRYPTO roc_momentum (+8.07%, n=247), CRYPTO keltner (+4.27%, n=278).

## Why this is the honest answer

The panel covers 5 years of a bull market for equities and crypto: a long-only
rule that simply stays in during uptrends "wins" without skill. The G8 gate
demotes exactly those cells, and after demotion nothing remains. The existing
hub rows (S1-MIMO 8 gates, ETF-SWEEP-1 8 gates, HERMES-02 7 gates, CM-05 7
gates) still lead - they were built with class-specific construction, not off-
the-shelf indicators.

## What would change this

- A construction with a real economic prior (carry, funding, basis, event
  drift) rather than another price-pattern variation.
- More history or a bear-market-weighted window to separate skill from beta.
- Forward evidence: no backtest result here is promotable; anything that
  survives must accrue forward observations in `reports/forward_observations.jsonl`.

## Artifacts

- `research/theory_lab/explore_ledger.json` - all cells with gate statistics
- `research/theory_lab/market_neutral_ledger.json` - market-neutral round
- `reports/hypothesis_registry.json` - H-301 updated to REJECTED with this verdict
- `tools/strategy_explorer.py`, `tools/market_neutral_explorer.py` - rerun any time
- `tools/cron_explore_strategies.py` - now runs the explorer each cron cycle
