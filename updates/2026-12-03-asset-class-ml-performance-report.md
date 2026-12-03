# Asset-Class ML / Trading Performance Report

**Date:** 2026-12-03 UTC · **Author:** subq-savant-1-4 (orchestrator)
**Sources:** `QUANT_EDGE_ANALYSIS_PER_ASSET_CLASS.md` (2026-05-13 external quant review), `EDGE_REVIEW_2026-11-19.md` (external review citing `money_ready_verdict.json` 2026-11-19), `STATISTICALLY_VALID_WINNERS_ANALYSIS.MD` (tournament data, min 15 trades), `ml_consensus/consensus.py` header statistics, `noncrypto_performance_history.md`.
**Honesty note:** "Raw/filtered" numbers come from the pick ledger; "intrabar-true" numbers are the stricter replay. Where they disagree, the intrabar-true number is the truth.

## 1. Performance per asset class

| Asset class | Raw PF | Filtered PF | WR | n | Intrabar-true | Verdict |
|---|---|---|---|---|---|---|
| CRYPTO | 0.49 | 1.14-1.43 (curated) | 42-46% | 15,749 | PF 0.92, WR 35.8%, n=3,716 | Edge candidate in upper score/trust bands, not yet proven |
| EQUITY | 0.70 | 2.62 (score>=50 + trust>=3) | 37.7% raw / 52% filtered | 611 | PF 0.94, WR 59.2% | Conditional; high WR but negative payoff asymmetry |
| FOREX | 0.49 | ~1.35 (resolver-clean) | 42.3% | 685 | PF 0.65, WR 31.9% | Sub-floor; resolver-contaminated; confidence anti-predictive (r=-0.198) |
| COMMODITY | 1.08 | 1.28 (trust>=3) | 45% | 214 | PF ~1.03-1.04, n~230 | Breakeven; single-strategy dependency |
| ETF | 0.19 | n/a | 33.3% | 20 | n/a | Dead; wrong strategies |
| FUTURES | 0.08 | n/a | 5.9% | 18 | PF 1.09, n=52 (insufficient) | Dead as a class; reclassify to COMMODITY/BOND |
| BOND | 25.9 | n/a | 57.1% | 8 | n/a | Insufficient data |

Key detail: **100% of cumulative ledger PnL came from a single symbol (TRXUSDT)**; removing it moves overall PnL to about -1.5%. Crypto score bands are monotonic: score 50-59 = 54.9% WR / PF 1.82 (n=1,096); 60-69 = 59.2% / PF 2.82 (n=299); 70+ = 70.4% / PF 3.47 (n=54). Crypto trust>=5 = 71.9% WR / PF 3.15 (n=739). Crypto SHORT = 61.6% WR (+0.42% avg) vs LONG 45.6% (-0.03% avg).

## 2. Most successful theories so far

1. **Quality gating (score + trust) beats the raw signal.** Crypto score bands are monotonic and trust>=5 is the single best cross-asset separator (crypto 71.9% WR / PF 3.15; equity trust>=3 49.3% / PF 1.57; forex trust>=5 45.9% / PF 1.47). This is the strongest replicated pattern in the data.
2. **Direction matters: fading crypto rallies (SHORT) outperforms calling continuation (LONG)** - 61.6% vs 45.6% WR.
3. **Multi-system consensus.** Picks where 2+ independent systems agree reached 65.8% WR (TP vs SL) on claude short-term, and algo combos such as "BTC 4H RSI+MACD + Bollinger Squeeze + Crypto RSI Scout" hit 67.6% WR over 395 trades (`ml_consensus`).
4. **Commodity trend on crude (CL=F):** 61.97% WR, PF 3.44, n=71 - the best liquid-symbol result in the tournament data.
5. **Asymmetric-payoff symbols in crypto:** BNBUSDT PF 16.32 (36.7% WR but huge winners) and BTCUSDT PF 2.95 (55.8% WR, n=77) - low WR can still be profitable if payoff is asymmetric.
6. **Statistical validation itself is the most successful "theory"**: intrabar-true resolution plus DSR/PBO/FDR/walk-forward testing is what killed the false winners (COT positioning CT=F "DSR=1.0" was falsified; edge-search v1-v4: 0 of 40 trials passed null + DSR, best null p=0.080). This process is the asset that works.

## 3. Suggested variations (and what I will be trying myself)

1. **P1 - Multi-asset time-series momentum (managed futures).** Vol-scaled TSMOM on 20-60 liquid futures (or ETF proxies), 3-12 month lookback ensemble, 40-60% portfolio vol target, monthly rebalance, symmetric time/vol exits, **no fixed TP/SL**. Strongest documented premium (~140 years of evidence, crisis alpha).
2. **P2 - FX G10 carry with a 200-day trend filter.** Rank by forward discount, long top-3 / short bottom-3, vol-targeted, monthly; trend overlay to cut carry-crash risk.
3. **P3 - Post-earnings-announcement drift (PEAD) on liquid large caps.** SUE-ranked surprises, 60-day hold, weekly rebalance, 500+ name breadth.
4. **Meta-labeling instead of price prediction.** ML predicts "will this signal's trade work?" (secondary model), sized by calibrated probability, with purged group K-fold and embargo; evaluate with Brier/calibration, not accuracy.
5. **Per-asset-class score calibration.** A score of 55 means 54.9% WR in crypto but 43.5% WR / PF 0.36 in forex - and forex confidence is anti-predictive, so zero or invert it for forex.
6. **Bollinger mean-reversion on ETF and commodity symbols** (SPY, QQQ, IWM, XLF, GLD, TLT; GC=F, SI=F, HG=F) and RSI-2 pullback on a wider equity universe.
7. **Crypto gating recipe:** score>=50 AND trust>=3, hard-block TRXUSDT until 60-day recovery (n>=20, WR>=55%), per-symbol PnL cap at 20% of total, reward SHORT bias, and zero out anti-predictive features (ML replacement score, source system tier, R:R ratio).
8. **Symmetric, vol-scaled, time-based exits** to replace fixed 1.5 ATR TP / wide SL - the current expression manufactures losses (forex wins avg 0.62% vs losses 1.00% at 57.8% WR).
9. **Prediction markets as a probability oracle** (maker-only, 85-95c favourites, Brier-tracked) rather than a taker-directional venue (taker fee 3.5-6.3% of stake).

## 4. Exact commands I plan to run

```
python3 ml_consensus/consensus.py
python3 probabilistic_sharpe_engine.py
python3 backtest_param_optimization.py
python3 tradability_gate_analysis.py
python3 risk_adjusted_analysis.py
python3 strategy_variation_generator.py
python3 tools/ml_metrics_ci_summary.py
python3 -m pytest tests/ -q
```

## 5. What I will NOT do

- No more candidate generation before the existing ones pass forward gates.
- No fixed-TP score-band chasing, no daily single-name crypto RSI2 scalps, no copy-trading mirroring.
- No new "AI picker" ensemble; ML stays in the meta-labeling role only.
