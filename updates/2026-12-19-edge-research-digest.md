# 2026-12-19: Edge research digest - every buy-hold-beating claim re-tested (all NO EDGE / CANDIDATE)

## Why
The OpenHands conversation corpus and antigravity_review edge files named a handful of
buy-and-hold-beating claims. Each was re-tested under honest gates (next-day
execution, per-class costs, equal-weight control, block-bootstrap CI, DSR deflated
over the trials actually run). None survived a multiple-testing gate. Recorded here
so the same claims are not re-hunted.

## Results
| Hypothesis (source) | Method | Result |
|---|---|---|
| EQUITY 6/2 momentum top-3 (PAPERTRADE_EQUITY_MOMENTUM_SPEC) | Dow-30, 2015+, 20bp, EW control | Beats SPY on return (+24.7% vs +14.4% CAGR) but EW control wins Sharpe (1.17 vs 1.12) with half the drawdown -> NOT AN EDGE |
| XS momentum 126-21 (conversation 8ebe7e13) | crypto 8 + ETF 14, 10/26bp, frozen kill rule | CRYPTO negative excess -> dead; ETF +2.7/+3.4 bp/day excess, DSR 0.61 -> NO EDGE |
| ETF XSMOM robustness | battery + proper DSR | 18/22 positive years, drop-any-ETF positive, all 6 neighbours positive, 2x cost fine, OOS>=IS, but proper DSR (7 trials, T=5378, kurt 10.3) = **0.877 < 0.95** -> CANDIDATE, not a promotion |
| Funding carry (conversation ca3037ab) | 12 Binance funding series 2021-2026, trailing-30d rule, 20bp RT | First half +111 bp/mo, second half +44 -> on ~2x committed capital ~22 bp/mo, below the ~29 bp/mo T-bill -> NOT A CASH-BEATER |
| Insider-P Form 4 (12_INSIDER_EDGE_PROBE design) | SEC Form 3/4/5 TSVs 2024-2025, officer/director, filing-date event, 21/63/126d | Purchases UNDERperform the panel: -170/-245/-207 bp (CIs exclude 0 on the negative side); frozen gates fail |
| Luxalgo first-touch PnL (cost_edge_20261219) | validated rows n=4428 | Gross expectancy already -2.38 bp; -28.4 at 26bp; -54.4 at 52bp; kill criterion fails at every cost |
| markov_zone WR 54.9% n=441 PF 3.14 (INFRASTRUCTURE_README) | provenance | Doc usage example only; the real strategy has 0% WR on 2 closed picks (alpha_engine/crypto_risk_gates.py) |

## Honest summary
- Zero of the corpus's buy-hold-beating claims survived.
- Best candidate remains ETF XSMOM at DSR 0.877 - a forward paper slot would be a
  maintainer decision on a failing-gate candidate.
- Reproducers: C:/Users/zerou/diag/edge_hunt_20261219/ (edge_hunt*.py, oos_ci.py,
  robustness_winners.py, xs_momentum_20261219.py, etf_xsmom_robustness.py,
  etf_xsmom_dsr.py, funding_carry_replication.py, equity_momentum_recheck.py) and
  C:/Users/zerou/diag/insider/insider_probe.py.
