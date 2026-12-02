# What our own 160-cell asset-class sweep says — 2026-12-02

**Source:** `reports/ASSET_CLASS_HYPOTHESIS_SWEEP_2026-12-01T0956Z.json`
(generated 2026-12-01T0956Z, pre-registration
`reports/HYPOTHESIS_PREREG_2026-12-01T0956Z.json`).

160 cells: **20 strategies × 8 asset classes** (BOND, COMMODITY, CRYPTO, EQUITY,
ETF, FOREX, FUTURES, PENNY_STOCK). Each cell is a full backtest with in-sample /
out-of-sample split, Monte-block bootstrap CI, permutation test, Monte Carlo ruin,
and a deflated Sharpe ratio computed at the true trial count.

## Headline: 0 of 160 cells are admissible

| gate criterion | threshold | cells failing |
|---|---|---|
| active days | ≥ 30 | 0 |
| OOS mean | > 0 bps | 51 |
| bootstrap lower bound | > 0 bps | 141 |
| p-value | ≤ 0.05 | 148 |
| OOS max drawdown (p95) | ≥ −60% | 19 |
| **deflated Sharpe** | **≥ 0.95** | **160** |
| Sharpe retention | ≥ 0.50 | 104 |

Every cell fails the deflated-Sharpe gate. The best DSR over all 160 cells is
**0.461** (E08, EQUITY `donchian_20_10`, OOS Sharpe 1.143, p=0.0075, MDD −7.2%),
less than half the required 0.95. `tools/snoop_audit.py` independently recomputes
the same count from stored cells and gets 0 above 0.95 both times, so this is not a
reporting artifact.

Twelve cells are blocked *only* by DSR — they would otherwise be admitted:

| id | class | strategy | OOS Sharpe | DSR | p | MDD |
|---|---|---|---|---|---|---|
| E08 | EQUITY | donchian_20_10 | 1.143 | 0.461 | 0.0075 | −7.2% |
| E02 | EQUITY | tsmom_6m_long_flat | 1.050 | 0.382 | 0.013 | −13.8% |
| E11 | EQUITY | xsmom_12m_top3_abs | 1.012 | 0.348 | 0.020 | −37.6% |
| E20 | EQUITY | tsmom12_regime_200dma | 0.972 | 0.318 | 0.021 | −12.9% |
| E06 | EQUITY | ma_cross_20_100 | 0.968 | 0.316 | 0.020 | −16.4% |
| E03 | EQUITY | tsmom_3m_long_flat | 0.920 | 0.279 | 0.037 | −18.5% |
| E01 | EQUITY | tsmom_12m_long_flat | 0.903 | 0.267 | 0.032 | −16.5% |
| E05 | EQUITY | ma_cross_50_200 | 0.859 | 0.236 | 0.048 | −16.0% |
| E12 | EQUITY | xsmom_6m_top3_abs | 0.841 | 0.221 | 0.036 | −40.5% |
| T11 | ETF | xsmom_12m_top4_abs | 0.811 | 0.206 | 0.043 | −28.0% |

That is one factor, not eight asset classes: nine of the twelve are EQUITY
time-series / cross-sectional trend, one is the same construction on ETFs, and
nothing from BOND/COMMODITY/CRYPTO/FOREX/FUTURES/PENNY makes the list.

## The multiplicity arithmetic

- `n_trials = 160`, variance of daily Sharpe across trials `0.000772`
  (sd ≈ 0.0278 daily ≈ 0.44 annualised), `sr0_ann = 1.19`.
- Regressing Φ⁻¹(DSR) on OOS Sharpe over the 155 cells with a defined DSR gives a
  slope of 2.23 and intercept −2.68. Solving for the DSR ≥ 0.95 quantile:
  **an annualised Sharpe of ≈ 1.94 is required**, against a best observed 1.14.
- Translation: the strongest strategy in the sweep needs another ~0.8 of annualised
  Sharpe — roughly 70% more — to survive the fact that 160 variants were tried.
  That is the price of the search, not a flaw in the gate.

## The uncertainty collapse

109 of 160 cells have a positive OOS mean, but only **19 of 160** have a positive
bootstrap lower bound. Point estimates are far more flattering than the interval
evidence: about 6 in 7 "positive" cells are positive only in the point estimate.
The sweep's own MC statuses tell the same story — REJECT_MC_CI 90,
REJECT_OOS_NEGATIVE 51, REJECT_DSR 11, REJECT_PERMUTATION 7,
REJECT_MC_DRAWDOWN 1, 160 total.

## Per-class best (all reject)

| class | best strategy | OOS Sharpe | DSR | MDD | active days |
|---|---|---|---|---|---|
| EQUITY | donchian_20_10 | 1.143 | 0.461 | −7.2% | 3,661 |
| ETF | xsmom_12m_top4_abs | 0.811 | 0.206 | −28.0% | 3,491 |
| COMMODITY | lowvol_top3_60d | 0.675 | 0.130 | — | 3,683 |
| FUTURES | reversal_3pct_10d | 0.579 | 0.087 | — | 1,853 |
| PENNY_STOCK | lowvol_top2_60d | 0.568 | 0.082 | — | 3,683 |
| CRYPTO | donchian_20_10 | 0.561 | 0.047 | — | 2,691 |
| FOREX | risk_parity_invvol | 0.448 | 0.049 | — | 3,816 |
| BOND | xsmom_ls_12m | 0.365 | 0.035 | — | 3,491 |

CRYPTO's best Sharpe (0.56) sits *below* the hourly lab's own per-family bar and
carries a DSR of 0.047 — i.e. exactly what 160 trials of noise produces at that
Sharpe. FUTURES has only 1,853 active days and fails the ≥30-day gate by
construction nowhere, but its 0.58 Sharpe cannot clear multiplicity either.

## How this connects to the survivorship result

The peer study's ML equity claim died on universe selection (10.3 of 11.4 pp) and on
a ranking gate (3 of 60 name-horizons above 0.52, chance expectation). Our own
sweep dies on multiplicity and interval uncertainty. Both are the same lesson from
different angles: **the apparent edge in both books is produced by the number of
things tried, not by the thing that survived.** `phase3_promotion_readiness.json`
(2026-06-05) says the same thing operationally — 0 promoted strategies, 0 phase-3
ready sleeves, one Tier-2 candidate at 25% WR / 0.567 PF, and the empty
`PROMOTED_STRATEGIES` list is recorded there as intentional.

## Reproduce

```bash
python3 tools/asset_class_hypothesis_sweep.py            # full 160 cells
python3 tools/snoop_audit.py                              # recompute DSR from stored cells
```

## Caveats

- The 1.94 required-Sharpe figure is a regression estimate over 155 cells, not an
  exact inversion of the DSR formula; treat it as "≈1.9–2.0", not a precise bar.
- DSR's `sr0` uses the observed cross-trial Sharpe variance of *this* sweep. If the
  true number of trials ever run on these signals is larger than 160, the bar only
  rises — this is a lower bound on the hurdle.
- Not money-ready, not a promotion, not a pick. Analysis of an existing report only.
