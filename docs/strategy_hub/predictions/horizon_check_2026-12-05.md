# R8 Prediction Horizon Check — 2026-12-05

**Check:** T+0 (baseline: 2026-12-01, live: 2026-12-04/05)

## Overall Status: BREACHED (6/10 signals breached)

| Signal | Symbol | T0 Baseline | Live Price | Δ% | Direction | Status |
|--------|--------|-------------|------------|-----|-----------|--------|
| SIG_EQ_BEAR | SPY | 732.92 | 728.08 | -0.66% | BEARISH | **BREACHED** (F03: Vol Spike) |
| SIG_NG_BULL | NG=F | 3.383 | 3.584 | **+5.94%** | BULLISH | **BREACHED** (F07: Target Hit) |
| SIG_CL_BEAR | CL=F | 82.40 | 83.15 | +0.91% | BEARISH | **BREACHED** (F04: Gap) |
| SIG_DOGE_BEAR | DOGE-USD | 0.05871 | 0.04372 | **-25.53%** | BEARISH | **BREACHED** (F03, F07) |
| SIG_VXX_BULL | VXX | 21.21 | 20.54 | -3.16% | BEARISH | **BREACHED** (F02: Vol Breach) |
| SIG_EUR_BEAR | EURUSD=X | 1.0933 | 1.0813 | -1.10% | BEARISH | OK |
| SIG_BTC_BEAR | BTC-USD | 59621.58 | 43104.92 | **-27.70%** | BEARISH | **BREACHED** (F02, F03, F07) |
| SIG_BOND_BULL | TLT | 81.51 | 80.51 | -1.23% | BULLISH | OK |
| MONITOR | HYG | 76.62 | 76.35 | -0.35% | MONITOR | MONITOR |
| MONITOR | IEF | 91.63 | 90.88 | -0.82% | MONITOR | MONITOR |

## T0 Breaches Detail

### 🔴 DOGE-USD (−25.53%)
Massive crash from 0.059 to 0.044. Bearish call was correct but volatility spike and range (>30%) triggered F03 and F07 falsifiers. Total falsification.

### 🔴 BTC-USD (−27.70%)
Crash from 59.6K to 43.1K in 4 days. Bearish call directionally correct but stop-loss and volatility thresholds massively exceeded.

### 🔴 NG=F (+5.94%)
Natural gas rallied 5.9% in 5 days — bullish call correct but target hit prematurely (F07). Within 1 day NG had already moved >4%.

### 🔴 VXX (−3.16%)
Vol crush continued as predicted (bearish on vol). Direction held but the 22.18 high on the spike breached the 5% stop-loss threshold from baseline.

### 🔴 SPY (−0.66%)
Small decline confirmed bearish direction but 5-day range (741-725, 2.1%) triggered volatility spike rubric.

### 🔴 CL=F (+0.91%)
Crude slightly up; enough gap from baseline low to trigger F04.

## Key Observations
- **Crypto/Memecoin crash:** DOGE and BTC both suffered severe drawdowns (−25% and −28%). Not a signal failure but the magnitude invalidated trade management.
- **Equities:** SPY mild decline (−0.66%) with elevated range. Bearish thesis intact but vol breach flag.
- **Commodities:** NG bullish thesis correct and profitable; CL nearly flat.
- **Bonds/FX:** TLT, IEF, HYG, EURUSD all within nominal ranges — no falsifications.
- **R7 data gap:** Original `class_predictions_tracker.json` not found on disk; baselines reconstructed from 5d-ago close.
