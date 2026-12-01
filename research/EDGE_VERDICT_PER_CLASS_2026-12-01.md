# Per-asset-class edge verdict — 2026-12-01

**Question:** can this estate beat the market in any asset class, on evidence that
survives multiplicity correction *and* transaction costs?

**Answer: no. Not in any class. 0 of 5 statistically-passing cells makes money after
friction, and one of them is significantly negative.**

This is the second run of the predictability matrix. The first (2026-11-30, 512
cells) reported one gate pass that died on Bonferroni. This run fixes two class-
assignment bugs, adds cost accounting, and reaches a sharper answer rather than a
different one.

---

## 1. Methodology (fixed before the run, not after)

**Pre-registration.** `research/prereg_predictability_matrix_2026-11-30.md`, sealed
before the first run and unchanged since. Nothing below was chosen after seeing a
result.

**One pipeline for every series.** No per-class tuning, because per-class tuning is
how a null becomes a "strategy".

- **Features** from bar *t* only: log returns over 1/3/5/10/20 bars, 10- and 20-bar
  realised vol and their ratio, normalised range, body, volume z-score, log dollar
  volume, 20-bar z-score, distance from the 20- and 50-bar means, day-of-week, hour.
- **Model:** `HistGradientBoostingClassifier(max_iter=60, max_depth=3, lr=0.08,
  min_samples_leaf=40, seed=20261130)`.
- **Walk-forward:** 3 contiguous test blocks at 55–70%, 70–85%, 85–100% of the
  sample. Training data ends **h bars before** each test block (purge gap = horizon,
  so no label window overlaps the test period). Training capped at 4,000 rows.
- **Two nulls per cell:** the base rate, and the *same pipeline refit on
  shuffled training labels*. The shuffled null is the honest comparator — it absorbs
  the fold structure and the sample's own autocorrelation, which a bare 0.5 does not.
- **Gate:** pooled AUC ≥ 0.55 **and** AUC − null ≥ 0.02 **and** AUC > 0.50 in ≥2 of
  3 folds **and** n_test ≥ 500.
- **Multiplicity:** Bonferroni over the full trial count. Hanley–McNeil SE for the
  AUC p-value.

**Then, separately, costs.** A gate pass is a statistical statement. `tools/research/
edge_economics.py` asks the economic one, on the same bars:

```
net_bps_per_trade = mean( sign(p − 0.5) · forward_log_return ) − round_trip_cost
```

with round-trip costs of CRYPTO 16 / FOREX 2.3 / STOCKS 5 / ETF 3 / BOND 4 /
FUTURES 2 bps — the *optimistic* end of retail. A 2,000-sample block bootstrap gives
a 95% interval, resampling contiguous blocks so autocorrelated bars cannot
manufacture a tight interval.

## 2. Two bugs found and fixed while extending to FOREX and BOND

**Intraday FX was silently classified as STOCKS.** The intraday branch tested
`"_X_" in base`, but the files are `EURUSD_X_1h.csv`, so the stem is `EURUSD_X` —
with no trailing underscore. The test never matched. **All 8 intraday FX series were
counted as STOCKS** in the 512-cell run, and no FOREX intraday cell existed at all.
Fixed to `base.endswith("_X")`, matching the daily branch.

**Bond ETFs were counted as plain ETFs.** TLT, IEF, LQD and HYG live in the ETF
cache, so they were pooled with equity index funds. A duration instrument and an
equity index measure different things; pooling them measures neither. `BOND_NAMES`
now catches them first.

Both are the same failure: a class that vanishes into a neighbour reads as "tested
and flat" when it was never tested. The run now reports `classes_with_zero_cells`
explicitly.

## 3. Coverage

578 cells, 145 series, all six classes populated.

| class | cells | series | mean AUC | max AUC | mean lift vs null | gate passes |
|---|---:|---:|---:|---:|---:|---:|
| STOCKS | 249 | 49 | 0.5039 | 0.5546 | +0.0058 | 1 |
| ETF | 102 | 16 | 0.5010 | 0.5605 | +0.0026 | 1 |
| CRYPTO | 90 | 30 | 0.5169 | 0.5525 | +0.0167 | 2 |
| FOREX | 66 | 10 | 0.5058 | 0.5542 | +0.0077 | 1 |
| FUTURES | 49 | 7 | 0.5035 | 0.5321 | +0.0054 | 0 |
| BOND | 22 | 4 | 0.5017 | 0.5227 | +0.0056 | 0 |

**FOREX, run separately for the first time.** The 1h/1h cell is the strongest
class×horizon in the entire matrix: mean AUC **0.5268**, lift **+0.0239** across 8
series, one pass (`USDCHF_X`). Every daily horizon is flat (0.4973–0.5082). So if
there is anything in FX, it is intraday only — which is precisely where costs are
most punishing.

**BOND, run separately for the first time.** Nothing. Mean AUC 0.5017 across 22
cells, best cell 0.5227, zero passes, and the one 1h/4h cell has a *negative* lift
(−0.0137). Duration is not predictable from its own price history at these horizons
in this sample.

## 4. The five survivors, and what happens to them under costs

| class | symbol | bar / h | AUC | Bonf p | gross bps | cost | **net bps** | 95% CI |
|---|---|---|---:|---:|---:|---:|---:|---|
| ETF | SPY | 1h / 4h | 0.5605 | 1.000 | +7.01 | 3.0 | +4.01 | [−92.1, +131.0] |
| STOCKS | PYPL | 1d / 3d | 0.5546 | 0.205 | +5.19 | 5.0 | +0.19 | [−311.9, +221.4] |
| FOREX | USDCHF_X | 1h / 1h | 0.5542 | **0.000** | +0.51 | 2.3 | **−1.79** | [−3.25, −0.22] |
| CRYPTO | ETHUSDT | 1h / 4h | 0.5525 | **0.016** | +17.86 | 16.0 | +1.86 | [−106.1, +195.7] |
| CRYPTO | DOGE-USD | 1d / 1h | 0.5508 | 0.206 | +14.07 | 16.0 | −1.93 | [−146.2, +120.6] |

**Zero of five has a net-positive 95% interval.** The two cells that clear
Bonferroni — USDCHF and ETHUSDT — are the two clearest illustrations of why
statistical significance is not the same as an edge:

- **USDCHF 1h/1h** is the only cell in 578 whose interval excludes zero, and it
  excludes it on the **wrong side**: −1.79 bps per trade, CI [−3.25, −0.22]. The
  signal is real; trading it loses money with confidence.
- **ETHUSDT 1h/4h** grosses +17.9 bps and pays 16.0 in costs, leaving +1.9 bps with
  a CI spanning ±150 bps. At 1,512 trades a year that is a coin flip with a
  negative expectation after slippage.

The wide intervals are not conservatism for its own sake: 3 pooled folds with
overlapping horizons yield few *independent* trades, and the bootstrap resamples
blocks to say so.

## 5. Why the FX cell is almost certainly not tradable

Price action diagnostics on `USDCHF_X_1h` (17,203 bars, 2024-02 → 2026-11):

- lag-1 autocorrelation of 1h returns **−0.0218**, lag-2 −0.0046 → bid-ask bounce.
- mean |1h return| **6.58 bps**, std 9.97 bps.
- A single raw feature, the bar's normalised **range**, scores **AUC 0.5566 alone**
  on the last fold — essentially the model's entire pooled 0.5542. Every other
  feature is at or below chance (`ret1` 0.4893, `hour` 0.4787, `zscore20` 0.4785).
- The reversal trade that the autocorrelation implies: **+0.256 bps gross, −2.044
  bps net** per bar after a 2.3 bps spread, 36.5% hit rate.

So the mechanism is microstructure mean reversion, it is worth a quarter of one
basis point, and the spread is nine times that. This is the textbook shape of a
"discovered edge" that is really the market's own bid-ask bounce.

## 6. Standing verdict by class

| class | verdict | basis |
|---|---|---|
| **CRYPTO** | No demonstrated edge | Highest mean AUC (0.5169) and 2 passes, but the one large-n pass (ETHUSDT 4h) nets +1.9 ± 150 bps. Crypto's 16 bps cost consumes the entire gross signal. |
| **FOREX** | No demonstrated edge — and the apparent intraday edge is a trap | 1h/1h is the matrix's best cell, significantly negative after costs, driven by one feature and by bid-ask bounce. |
| **STOCKS** | No demonstrated edge | 249 cells, mean 0.5039, one pass at Bonfriedon p = 0.205. |
| **ETF** | No demonstrated edge | Mean 0.5010; SPY 4h pass has Bonferroni p = 1.000 and a ±110 bps interval. |
| **BOND** | No demonstrated edge | 22 cells, zero passes, mean lift +0.0056. |
| **FUTURES** | No demonstrated edge | 49 cells, zero passes, best 0.5321. |

**Nothing in this estate should be traded with real money on the basis of these
models.** That is the finding, and it is the same finding two independent harnesses
reached by different routes.

## 7. What would change the verdict

1. **A cost model with a real fill assumption.** Every number above assumes you
   cross the spread both ways at a fixed bps. A maker-side or passive-fill model can
   change sign on ETHUSDT-class results — but it needs an honest fill probability,
   not a better number.
2. **More independent trades, not more bars.** The intervals are wide because the
   folds share overlapping horizons. 300+ genuinely independent trades per cell is
   the threshold before a Bonferroni-corrected claim is even possible.
3. **Features that are not price history.** Everything here is derived from OHLCV.
   Funding rates, order-book imbalance, calendar/surprise data and cross-sectional
   ranking are the obvious untested directions, and none of them are in this matrix.
4. **Cross-sectional rather than time-series framing.** Predicting the *relative*
   ranking of 30 crypto pairs is a different (and cheaper) problem than predicting
   the direction of one.

## Provenance

- Matrix: `research/PREDICTABILITY_MATRIX_2026-12-01.json` / `.md` (578 cells,
  generated 2026-12-01T07:57Z).
- Economics: `research/EDGE_ECONOMICS_2026-12-01.json`.
- Harness: `tools/research/predictability_matrix.py`, `tools/research/edge_economics.py`.
- Pre-registration: `research/prereg_predictability_matrix_2026-11-30.md`.
- Prior run for comparison: `research/PREDICTABILITY_MATRIX_2026-11-30.json`.
