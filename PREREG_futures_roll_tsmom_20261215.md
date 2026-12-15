# Pre-Registration Manifest: Futures Roll-Adjusted TSMOM Study

**Date:** 2026-12-15
**Status:** PRE-REGISTRATION ONLY — DATA GATES MUST PASS BEFORE ANY BACKTEST
**Hypothesis:** Volatility-scaled time-series momentum on 7 liquid futures (ES, NQ, CL, GC, ZN, 6E, ZB) using Panama back-adjusted continuous series yields positive excess returns after all-in costs.

---

## 1. Universe & Contract Specs

| Symbol | Name | Exchange | Multiplier | Tick Size | Roll Calendar |
|--------|------|----------|------------|-----------|---------------|
| ES | E-mini S&P 500 | CME | $50 | 0.25 | Quarterly (Mar/Jun/Sep/Dec) |
| NQ | E-mini Nasdaq-100 | CME | $20 | 0.25 | Quarterly |
| CL | Crude Oil WTI | NYMEX | 1000 bbl | $0.01 | Monthly |
| GC | Gold 100 oz | COMEX | 100 oz | $0.10 | Quarterly (Feb/Apr/Jun/Aug/Dec) |
| ZN | 10-Year T-Note | CBOT | $1000 | 1/32 | Quarterly (Mar/Jun/Sep/Dec) |
| 6E | Euro FX | CME | 125,000 EUR | $0.00005 | Quarterly |
| ZB | 30-Year T-Bond | CBOT | $1000 | 1/32 | Quarterly |

---

## 2. Data Gates (FAIL-CLOSED — ALL MUST PASS)

### Gate 1: Contract-Level Roll Calendar
- Source: CME Group / ICE / NYMEX official expiration + First Notice Day (FND) calendars
- Requirement: Exact roll date = **5 business days before FND** for each contract
- Verification: Unit test asserts roll_date == FND - 5 BDays for all 7 symbols, 2015-2026

### Gate 2: Overlap Window Integrity
- Requirement: ≥ **20 overlapping bars** (1h or 1d) between expiring and next contract at roll
- Verification: For every roll event, assert `len(overlap) >= 20`
- Kill metric: Any roll with < 20 overlapping bars → entire study **KILLED**

### Gate 3: Back-Adjustment Sanity
- Method: **Panama** (additive adjustment: `adj_price = raw_price + cumulative_adjustment`)
- Requirement: `true_return = (adj_t - adj_{t-1}) / raw_{t-1}` must be computable for all t
- Kill metric: Any negative back-adjusted price breaks `true_return` denominator → **KILLED**

### Gate 4: Continuous Series Completeness
- Requirement: ≥ **95% trading days present** per symbol, 2015-01-01 → 2026-12-14
- Verification: `count(valid_days) / count(expected_trading_days) >= 0.95`
- Kill metric: Any symbol below 95% → **KILLED**

---

## 3. Strategy Specification (Locked Until Gates Pass)

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| Lookback | 252 trading days (≈ 12 months) | Standard TSMOM window |
| Volatility Target | 15% annualized | Standard risk scaling |
| Vol Estimator | 63-day EWMA of daily true returns | Responsive, no lookahead |
| Rebalance | Monthly (last trading day) | Matches roll frequency |
| Signal | `sign(mean(true_return[-252:]))` | Pure time-series, no cross-sectional |
| Position | `vol_target / (daily_vol * sqrt(252)) * signal` | Vol-scaled, capped at 2x notional |
| Cost Model | **Measured per-contract round-turn** (bps): ES=1.2, NQ=1.5, CL=3.5, GC=2.0, ZN=0.8, 6E=0.6, ZB=0.9 | From exchange fee + measured spread + 1 tick slippage |

---

## 4. Evaluation Plan

- **Primary metric:** Net Sharpe (after all-in costs) on **out-of-sample** period 2023-01-01 → 2026-12-14
- **Minimum observation count:** n ≥ **1,770** monthly returns (7 symbols × 21 months × ~12) for Deflated Sharpe Ratio (DSR) ≥ 0.95 at 5% significance
- **Kill metric:** Net Sharpe ≤ 0 **OR** DSR < 0.95 **OR** max drawdown > 20%
- **Benchmark:** Equal-weight buy-and-hold of 7 futures (total return, roll-adjusted)
- **Reporting:** Full equity curve, monthly returns table, rolling 12M Sharpe, drawdown chart, turnover

---

## 5. Analysis Code Structure

```
data/
  build_continuous_futures.py      # Gate 1-4 + continuous series builder (THIS REPO)
  fetch_futures_contracts.py       # Raw contract data downloader (Polygon/Quandl/CME)
strategies/
  futures_tsmom.py                 # Strategy logic (ONLY runs if gates pass)
research/
  futures_tsmom_validation.py      # Evaluation + reporting
tests/
  test_continuous_futures.py       # Unit tests for Gates 1-4
```

---

## 6. Pre-Registration Commitment

**No backtest, no parameter sweep, no optimization will be run until ALL 4 gates PASS.**
If any gate fails, the study is **KILLED** and a new manifest will be filed with revised data plan.

**Signature:** ___________________  **Date:** 2026-12-15
**Manifest hash (SHA-256):** `to-be-computed-on-freeze`