# TA / candlestick / screener battery — 2026-12-04 (H-301)

146 (rule × asset class) cells, 21 rules, 7 classes, cached daily panel.
Pre-registered in `41ca742`, run by `tools/ta_candle_sweep.py`.

Rules: RSI(2)/RSI(14) extremes, MACD cross, Bollinger break and revert, Donchian 20/55,
Keltner, bullish/bearish engulfing, hammer, shooting star, three soldiers/crows, gap-up
continuation, gap-down reversal, volume-confirmed breakout, Minervini-style trend template
(price > SMA50 > SMA150 > SMA200, within 25% of the 52-week high), volatility-contraction
(VCP) breakout, and 12-1 momentum.

Conventions: signal on bar *t* close, entry at bar *t+1* open, exit at the hold-bar open or
an ATR stop whichever comes first, per-class round-trip costs, IS ≤ 2018-12-31, OOS ≥ 2019-01-01.

## Headline

- **22 of 146 cells clear the gate** (IS t ≥ 2, OOS t ≥ 2, OOS n ≥ 20, pooled n ≥ 40).
- **0 of 22 beat buy-and-hold on CAGR out of sample.**
- **12 of 22 beat buy-and-hold on Calmar** — but most of those simply sit in cash.

The gate-survivors are long-only exposure to a 2019-2026 bull market. High t-stats on a
long-only rule in that window measure the market, not the rule.

## The four that are actually interesting

Crypto breakout rules give up CAGR but cut the drawdown roughly in half:

| rule | OOS CAGR | max DD | Calmar | buy-and-hold CAGR | BH max DD | BH Calmar |
|---|---|---|---|---|---|---|
| keltner_up_h10 | 54.2% | −40.3% | 1.35 | 71.6% | −84.1% | 0.85 |
| donchian20_h10 | 45.1% | −39.4% | 1.14 | 73.2% | −84.1% | 0.87 |
| bb_break_up_h10 | 43.4% | −39.5% | 1.10 | 76.4% | −84.1% | 0.91 |
| vol_break_h10 | 35.8% | −29.7% | 1.20 | 69.1% | −84.1% | 0.82 |

Promoted to the hub as **KYT-01..04** (CANDIDATE, backtest tier, Calmar falsifier).
They are not money-ready: 60-75% of buy-and-hold's return is still a loss of return, and
the comparison is against a portfolio that never de-risks.

## Why most Calmar "wins" are not wins

| example | CAGR | max DD | Calmar | buy-and-hold |
|---|---|---|---|---|
| EQUITY vcp_break_h10 | 6.7% | −5.0% | 1.35 | 45.2% / −45.8% |
| EQUITY rsi2_lt5_h3 | 8.1% | −37.0% | 0.22 | 38.3% / −45.8% |

The VCP rule spends most of its life flat, so both its return and its drawdown shrink. A
ratio computed on 16% of exposure is not a better strategy, it is a smaller one. Any
Calmar claim here needs an exposure-matched benchmark (cash-blended buy-and-hold) before it
means anything — that is the next test, not a conclusion.

## What did not work at all

Candlestick patterns: every one of the nine (engulfing both ways, hammer, star, soldiers,
crows, gap up, gap down) fails the gate in every class. They are too frequent and too small
to clear costs — the bearish ones (star, crows) are actively negative on FOREX
(t = −1.30, −1.96), where 4 bps is already the cheapest cost in the panel.

FOREX: the panel starts 2021-12-06, so there is **no in-sample period at all** for FX.
Every FX cell is OOS-only and cannot pass a gate that requires IS evidence. That is a data
limitation, not a verdict on FX rules.

Full results: `results.json` (every cell, trades included), `oos_benchmark.json`
(OOS CAGR / drawdown / Calmar against each symbol's own buy-and-hold).

PAPER ONLY.
