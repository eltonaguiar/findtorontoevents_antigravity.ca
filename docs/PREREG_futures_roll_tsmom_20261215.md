# PREREG: Futures Vol-Scaled TSMOM (Roll-Adjusted)

**Date:** 2026-12-15  
**Status:** PRE-REGISTRATION (data-first gates block execution)

---

## 1. Hypothesis
Single-rule vol-scaled TSMOM on ES, NQ, ZN, ZC, ZS, CL, GC. Front-month =F contracts only. No parameter grid. Target: DSR ≥ 0.95 on net-of-cost excess returns vs buy-and-hold of same contracts.

---

## 2. Data-First Gates (ALL must pass before backtest)
| Gate | Requirement | Verification |
|------|-------------|--------------|
| **Contract history** | Expiry/roll calendar + settlements per contract | CME/ICE official calendars; ≥10y history |
| **Roll-adjusted series** | Deterministic point-in-time roll (no splice bias) | `futures_roll/{sym}_CONT_1d.csv` rebuilt from contract settlements |
| **Roll P&L + costs** | Explicit roll yield, spread, slippage per transition | Measured per-roll; charged in resolver |
| **No continuous splice** | Zero continuous-series stitching (per PROOF_METHODOLOGY.md) | Front-month =F only; roll events logged |

**Current state:** 0/4 passed. `futures_daily_ohlcv` = 16,254 rows of raw =F front-month (no contract/expiry/roll cols); ES/NQ only 130 rows. Local `*_CONT_1d.csv` untracked yfinance.

---

## 3. Cost Model
| Component | 1× RT (bps) | 2× Stress (bps) |
|-----------|-------------|-----------------|
| Flat execution | 6.0 | 12.0 |
| Roll cost (est.) | +2.0 | +4.0 |
| Spread + slippage | +2.0 | +4.0 |
| **Total floor** | **10.0** | **20.0** |

Measured 6bp RT is floor only; roll/spread/slippage must be added per-transition.

---

## 4. Power
- Required n at DSR 0.95 over full trial registry count (56–238 trials): **n ≥ 1,770 independent OOS trades**
- Current usable n: 0 (no roll-adjusted series, no net-cost prereg test exists)

---

## 5. Pass/Fail/Kill Gates
| Gate | Threshold |
|------|-----------|
| **PASS** | DSR ≥ 0.95 net-of-cost excess vs buy-and-hold-same-contracts; n ≥ 1,770; 2× cost; forward slot |
| **FAIL** | DSR < 0.95 OR n < 1,770 OR zero-excess hurdle not cleared |
| **KILL** | Roll-adjusted build fails OR cost model unverified OR any data-first gate unmet |

**Zero-excess hurdle:** Strategy net P&L must exceed buy-and-hold of the exact same contract sequence.

---

## 6. File Path
`PREREG_futures_roll_tsmom_20261215.md`

---

**NO BACKTEST RUNS UNTIL ALL 4 DATA-FIRST GATES PASS.**