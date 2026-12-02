# The surviving trend cells are one factor, and the lab has nothing to score yet

## 1. Correction first: the 17:01Z cycle was not all crypto

I reported earlier that the first lab cycle emitted only CRYPTO picks while US
equities were open. That was wrong — I read a key named `asset` that does not
exist. The picks carry `asset_class`, and the 17:01Z cycle produced:

| asset class | picks |
|---|---|
| EQUITY | 8 |
| FOREX | 4 |
| CRYPTO | 1 |

By family: analyst 2, fundamental 2, pattern 5, technical 4. So the eligibility
path worked: `open_classes()` in [hourly_multi_edge_lab.py](../tools/hourly_multi_edge_lab.py)
opens EQUITY for US regular hours 13:30–20:00 UTC on weekdays, FOREX from Sunday
21:00 to Friday 21:00 UTC, and CRYPTO always; at 17:01Z Wednesday all three were
open and all three were picked. There is no bug to fix here — only a reporting
error on my side, corrected here.

## 2. Are the surviving EQUITY cells one factor? Yes — 81% one factor

The 12 cells the sweep left blocked *only* by the deflated-Sharpe gate are nine
EQUITY trend/momentum specifications and one ETF cross-sectional momentum. New
tool [equity_trend_factor_test.py](../tools/equity_trend_factor_test.py) rebuilds
their daily net returns **through the sweep's own code path** (it intercepts the
net series the sweep's `evaluate()` already computes, so no strategy logic is
duplicated), on 3,744 common days, 2012-01-03 … 2026-11-20.

Pairwise daily-return correlation:

- minimum **0.520** (E08 donchian vs T11 ETF xsmom), median **0.786**,
  maximum **0.955** (E05 ma_cross_50_200 vs E01 tsmom_12m).
- First principal component explains **81.0%** of variance; second 5.6%
  (eigenvalues 9.72, 0.67, 0.46, 0.31, …). Loadings are equal at ≈0.31 — the
  factor *is* equal-weight trend.

Per cell against an equal-weight trend factor (full-sample Sharpe +1.378):

| cell | class | Sharpe | beta | R² | residual SR | SR from factor | residual alpha t |
|---|---|---|---|---|---|---|---|
| E01 | EQUITY | +1.23 | 0.830 | 0.91 | −0.29 | 94.5% | −1.11 |
| E02 | EQUITY | +1.29 | 0.751 | 0.90 | −0.06 | 99.8% | −0.21 |
| E03 | EQUITY | +1.11 | 0.642 | 0.80 | −0.27 | 94.2% | −1.03 |
| E05 | EQUITY | +1.21 | 0.833 | 0.90 | −0.30 | 93.6% | −1.17 |
| E06 | EQUITY | +1.23 | 0.706 | 0.85 | −0.10 | 99.3% | −0.40 |
| E08 | EQUITY | +1.29 | 0.366 | 0.48 | +0.46 | 87.2% | +1.77 |
| E11 | EQUITY | +1.33 | 2.064 | 0.80 | +0.22 | 97.4% | +0.83 |
| E12 | EQUITY | +1.37 | 2.019 | 0.78 | +0.31 | 94.7% | +1.21 |
| E15 | EQUITY | +1.25 | 0.981 | 0.81 | +0.02 | 100.0% | +0.09 |
| E19 | EQUITY | +1.16 | 0.941 | 0.72 | −0.02 | 100.0% | −0.06 |
| E20 | EQUITY | +1.20 | 0.681 | 0.89 | −0.29 | 94.2% | −1.12 |
| T11 | ETF | +0.91 | 1.186 | 0.73 | −0.52 | 67.9% | −1.99 |

Median cell gets **95%** of its squared Sharpe from the shared factor; **no cell
retains a significant residual alpha** (all |t| < 2, the largest is T11 at −1.99
with a *negative* sign). Nine "independent" candidates are one trend exposure
with different parameterisations, so the sweep's 160 trials are far from 160
independent bets.

**Caveat:** these are full-sample statistics (2012–2026, including the sweep's
in-sample period). The factor's +1.378 Sharpe is not an out-of-sample claim; the
sweep's OOS Sharpes (max 1.14) remain the decision numbers.

## 3. Does that rescue the best cell from the DSR gate? No — not above 3 trials

This is the honest counterpoint to the multiplicity critique: if the 12 cells are
one factor, penalising them as 160 independent trials is too harsh. So the tool
recomputes the deflated Sharpe on the **same OOS segment the sweep uses**
(validated: at n=160 the recomputation gives 0.461, matching the stored value
exactly) across smaller effective trial counts, with the sweep's cross-trial
variance:

| effective trials | sr0 annualised | max DSR | cells passing |
|---|---|---|---|
| 160 | 1.187 | 0.461 | 0 |
| 40 | 0.966 | 0.654 | 0 |
| 10 | 0.695 | 0.842 | 0 |
| 5 | 0.526 | 0.916 | 0 |
| 4 | 0.464 | 0.935 | 0 |
| 3 | 0.376 | 0.957 | 1 |
| 2 | 0.229 | 0.979 | 3 |
| 1 | 0.000 | 0.995 | 12 |

Crediting the group as **five** independent trials is generous for twelve
distinct specifications, and it still fails (0.916 < 0.95). The group only clears
at **≤3**, which no reasonable count of twelve separate specifications supports.
So the gate's verdict survives the correlation correction; the *bar* is lower than
1.94 in Sharpe terms, but not low enough.

Local variance estimated from these twelve winners (0.000051 daily, versus the
sweep's 0.000772) passes from n=40 upward — that estimate is downward-biased by
construction, since it measures only the cluster that won, and it should not be
used.

## 4. Lab: 26 picks, still zero closed

At 18:10:30 UTC the 18:07Z cycle had run and emitted 13 new picks for 26 total.
`--resolve` closed **0** and `--report` printed "no resolved picks yet". TP is
1×ATR / SL 2×ATR and the time exit is 30h, so the 17:01Z cohort's earliest
possible closure is ≈23:01Z; the 18:07Z cohort's is after 00:07Z. **There is no
closed family to score** — not a scoring failure, an absence of closed cycles.
Family-level results require ≥30 resolved picks per family before a t-statistic
means anything.

## 5. Reproduce

```bash
python3 tools/equity_trend_factor_test.py \
    --sweep reports/ASSET_CLASS_HYPOTHESIS_SWEEP_2026-12-01T0956Z.json
python3 tools/hourly_multi_edge_lab.py --resolve && \
python3 tools/hourly_multi_edge_lab.py --report
```

Artifacts: `reports/equity_trend_factor_test.json`,
`reports/hourly_edge_lab/{picks,resolved}.jsonl`.
