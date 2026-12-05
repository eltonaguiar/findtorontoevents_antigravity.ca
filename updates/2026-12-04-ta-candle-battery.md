# 146-cell TA / candlestick / screener battery: the survivors were the market

Date: 2026-12-04
Pre-registered: `41ca742` (H-301) · Ran: `tools/ta_candle_sweep.py` · Report: `reports/ta_sweep/LATEST.md`

## What was asked

Backtest more strategies per asset class and see whether anything beats what is already on
the hub — using technical-analysis libraries, candlestick patterns, and screener-style
factor construction (the growth-stock-screener pattern).

## What was run

21 rules × 7 asset classes = **146 cells** on the cached daily panel:

- **Oscillators / bands**: RSI(2) < 5 and < 10, RSI(14) < 30 above the 200d, MACD cross,
  Bollinger upper break, Bollinger lower revert, Keltner upper break.
- **Breakouts**: Donchian 20 and 55, volume-confirmed 20d-high break, VCP
  (volatility-contraction) break, 12-1 momentum.
- **Candlesticks**: bullish/bearish engulfing, hammer, shooting star, three white
  soldiers, three black crows, gap-up continuation, gap-down reversal.
- **Screener-style**: Minervini trend template (price > SMA50 > SMA150 > SMA200 and within
  25% of the 52-week high) — the technical half of a growth screener. The fundamental half
  (revenue/EPS growth, margins) cannot be built: there are no fundamentals in this repo.

Fixed before the run: signal on bar *t* close, entry at *t+1* open, exit at hold-bar open
or an ATR stop whichever hits first, per-class costs, IS ≤ 2018-12-31 / OOS ≥ 2019-01-01,
no re-fitting, Bonferroni bar reported from the number of tests actually run.

## Result

- **22 of 146** clear the IS/OOS gate.
- **0 of 22 beat buy-and-hold on CAGR** in the OOS window.
- **12 of 22 beat buy-and-hold on Calmar**, and most of those win by being in cash.

The four that survive a fair reading are crypto breakout rules — they keep 50-75% of
buy-and-hold's CAGR while cutting the drawdown from −84% to −30..−40%:

| rule | OOS CAGR | max DD | Calmar | BH CAGR | BH max DD | BH Calmar |
|---|---|---|---|---|---|---|
| keltner_up_h10 | 54.2% | −40.3% | 1.35 | 71.6% | −84.1% | 0.85 |
| donchian20_h10 | 45.1% | −39.4% | 1.14 | 73.2% | −84.1% | 0.87 |
| bb_break_up_h10 | 43.4% | −39.5% | 1.10 | 76.4% | −84.1% | 0.91 |
| vol_break_h10 | 35.8% | −29.7% | 1.20 | 69.1% | −84.1% | 0.82 |

Published to the hub as **KYT-01..04** (`docs/strategy_hub/submissions/buffy_ta_sweep.json`),
status CANDIDATE, tier backtest, falsifier "mean net ≤ 0 at n ≥ 100, or OOS Calmar ≤
buy-and-hold".

## Why the headline is a negative

A long-only rule with a 10-20 day hold inside a 2019-2026 bull market has a guaranteed
positive drift. RSI(2) on equities posts OOS t = 3.97 while returning 21.6%/yr against
38-45% for simply holding — it captured the drift and paid costs for the privilege. Every
high t-stat in this battery has to be read against that, which is why the benchmark column,
not the t column, decided the outcome.

Candlesticks failed everywhere, including at 4 bps on FOREX. The bearish ones are negative
(t = −1.30 and −1.96), i.e. the pattern is not merely unprofitable, it is backwards.

FOREX has **no in-sample period**: the cached panel starts 2021-12-06 for FX pairs, so all
28 FX cells are OOS-only and cannot pass a gate that requires IS evidence.

## What this says to do next

1. Any Calmar claim from this battery needs an **exposure-matched benchmark** — the same
   strategy's average market exposure applied to buy-and-hold — otherwise "1.35 Calmar" is
   just "16% invested".
2. The crypto breakout family is the only one with a plausible risk-adjusted story and
   should get a forward paper book before any size discussion.
3. A real growth screener needs fundamentals this repo does not have; only the trend
   template half could be tested, and it lost to holding.

## Verification

- `tools/ta_candle_sweep.py` → 146 tests, 22 gate survivors, Bonferroni bar |t| ≈ 3.58.
- OOS benchmark recomputed per symbol from each strategy's own trades, restricted to
  entries ≥ 2019-01-01 (`reports/ta_sweep/oos_benchmark.json`).
- Hub rebuild: 165 strategies, 12 agents, `--check` 0 errors, every code_path resolves.
  The KYT rows initially rendered FORWARD because trades carried no `tier`; tagged
  `backtest`, they render CANDIDATE.

PAPER ONLY. No orders, no capital.
