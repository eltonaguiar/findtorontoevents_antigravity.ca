# Equity Asset Class Deep Scan — Summary

## Research/asset_class/equity/ (55 runs)
All runs: 5 strategies, **no survivors** below 100-trade minimum.

| Strategy | Trades | PF | WR | MDD | Verdict |
|---|---|---|---|---|---|
| equity_ts_momentum_v1 | 4 | 55.79 | 100% | — | MIXED |
| equity_vol_target_v1 | 3 | 55.81 | 100% | 18.8% | MIXED |
| equity_carry_pair_v1 | 5-6 | 5.24-5.88 | 66.7-80% | 19.3% | MIXED |
| equity_hmm_momentum_v1 | 3-20 | 1.41-10.45 | 22.2-100% | 13.9-22.8% | NO_EDGE |
| equity_bab_pair_v1 | 6 | 4.75 | 83.3% | 22.4% | MIXED |

All `_summary.json` verdicts: **NO_EDGE**. Key: 4-6 trades over 5y vs 100-trade floor.

## Per-Class Edge (2026-11-22)
- **EQUITY verdict: WEAK** | n=5,828 | ci_low=-2.578 (<0) | mean +1.49bps | 2x-cost -13.51bps
- blocking_gate: "CI-LB -2.58 (<0) and 2x-cost mean -13.51bps; both halves positive is one stat vs two failures"

## Forward Cohort
- 53/60 resolved; 60.4% hit; +8.34bp; t=.32; DSR .417
- **NOT PROMOTED**

## Live Stock Model v3
- AUC .5124; net −3.72bp; **NOT PROMOTED**

## M-108 Gate (all EQUITY)
- **FAIL** on every gate: naive baseline, ΔIC>0.01, after-cost Sharpe>1, block-perm p<0.05, BH-FDR q<0.05
- No equity candidate passes.

## DSR > 0.95
- **No equity candidates** exceed 0.95. Best: H-201 at 0.9469 (fails multiplicity).

## Smart Money Results
- Claimed +6.64%/trade 71.2% WR: **unverified**
- Actual antigravity backtest: WR 28.1%, avg_pnl -0.772%, PF 0.38, Sharpe -7.26

## Final Status: **ALL EQUITY CANDIDATES KILLED**
No survivors. EQUITY class WEAK with negative cost-adjusted edge. No candidates meet M-108, forward, or DSR thresholds.