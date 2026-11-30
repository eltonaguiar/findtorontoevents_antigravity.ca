# Cross-asset multi-horizon predictability matrix — 2026-11-30

Protocol sealed before the first run: `research/prereg_predictability_matrix_2026-11-30.md`.
Harness: `tools/research/predictability_matrix.py`. Artifact: `PREDICTABILITY_MATRIX_2026-11-30.json`.

**Bottom line: 512 cells, 1 passes its own gate — and that one does not survive a
multiple-testing correction. No stock, ETF, crypto, FX or futures series in this repo has a
demonstrated directional edge at 1h/4h/1d/2d/3d/5d/7d. The honest live probabilities are 0.48–0.56,
and every one of them except ETH's 16h is labelled "not a demonstrated edge".**

## 1. What was tested

| | |
|---|---|
| Series | 127 (49 hourly, 96 daily; overlaps where both exist) |
| Cells | 512 `(series, horizon)` |
| Cells per class | CRYPTO 90, STOCKS 263, ETF 124, FUTURES/FOREX/OTHER 35 |
| Horizons | 1h and 4h bars for hourly series (horizon 1 and 4 bars); 1/2/3/5/7 days for daily series |
| Model | one pipeline everywhere: HistGB (60 iters, depth 3), 14 causal features, 3 expanding walk-forward folds, purge gap = horizon |
| Nulls | base rate / majority class **and** a shuffled-training-label null through the identical pipeline |

The gate (pre-registered): pooled AUC ≥ 0.55, AUC − null ≥ 0.02, AUC > 0.50 in ≥ 2 of 3 folds,
n_test ≥ 500.

## 2. The distribution matters more than the winner

| statistic | value |
|---|---|
| mean AUC over 512 cells | **0.5050** |
| SD | **0.0161** |
| 95th percentile | 0.5295 |
| max | **0.5544** (ETHUSDT, 4h bars, 4-bar horizon) |

The maximum is **3.07 SD** above the mean. For 512 independent draws the *expected maximum of pure
noise* is ≈ √(2 ln 512) ≈ **3.5 SD**. So a 0.554 cell is exactly what 512 coin-flip pipelines
produce — the matrix was built to make that visible rather than to hide it behind one highlighted row.

By class, mean AUC (lift over the shuffled null in brackets):

| class | best horizon | mean AUC | lift vs null | cells passing |
|---|---|---:|---:|---:|
| CRYPTO | 1d, h=1 | 0.519 | +0.025 | 0 |
| CRYPTO | 4h, h=4 | 0.511 | +0.008 | **1** (ETH) |
| STOCKS | 1h, h=1 | 0.511 | +0.012 | 0 |
| STOCKS | 1d, h=1 | 0.507 | +0.007 | 0 |
| ETF | 1h, h=1 | 0.503 | −0.000 | 0 |
| ETF | 1d, h=1 | 0.506 | +0.007 | 0 |
| FUTURES/OTHER | 1d, h=1 | 0.502 | +0.005 | 0 |

Crypto is the only class whose mean AUC is reliably above 0.50 (+0.02 over 60 cells) — consistent
with crypto being noisier and more trend-persistent, but still far below anything tradeable.

## 3. The winner, stress-tested (`research/VALIDATE_ETHUSDT_1h_h4_2026-11-30.json`)

ETHUSDT, 4h bars, 4-bar (16h) horizon. `tools/research/validate_winner.py`:

| test | result |
|---|---|
| overlapping (as in the matrix) | AUC 0.5544, n=1,948 |
| **non-overlapping** (every 4th bar) | **AUC 0.5659, acc 55.4% vs majority 51.1%, n=489** |
| permutation null, 200 label shuffles | mean 0.4958, sd 0.0265, p95 0.542, max 0.572 → **p = 0.010** |
| multiplicity, 512 trials | z = 2.06, p_single = 0.020, **p_Bonferroni = 1.000** |
| parameter sensitivity | depth2 0.561, depth3/30 0.573, depth3/120 0.564, depth4 0.542 → stable, not a knife-edge |
| best costed rule (long/short, |p−0.5| ≥ 0.05, 10 bp) | **+16.5 bp/trade, t = +1.10, n=285** |
| long-only rules at 0.50/0.55/0.60 | −4.6 / −0.6 / −24.4 bp per trade |
| always-long over the same window | −23.3 bp/trade; buy & hold −47.9% (bear window) |

So the cell is **stable, directionally consistent across folds, and beats its own permuted null at
p = 0.01** — but with 512 cells tested, p=0.01 is what ~5 false positives look like, and the costed
rule's t is 1.10. It is a **forward-test candidate**, not a proven edge. I will not call it one.

## 4. What about a stock?

The user asked for at least one stock. The best equity cells and their validation:

| cell | matrix AUC | non-overlap AUC | acc vs majority | perm p | costed rule |
|---|---:|---:|---:|---:|---|
| SPY 1h 4-bar (16h) | 0.547 | **0.581** | 62.4% vs 55.9% | 0.04 | long/short p≥0.55: **−0.5 bp/trade (t −0.05)** |
| PYPL 1d 3d | 0.550 | 0.528 | 52.3% vs 50.4% | 0.03 | −0.1 bp/trade (t −0.00) |
| AVGO 1d 5d | 0.549 | 0.540 | 57.2% vs 58.5% (**below always-long**) | 0.12 | +58.6 bp/trade (t +1.54), but B&H same window +1257% |

SPY is the interesting failure: it gets the **direction** right 62.4% of the time against a 55.9%
base rate, yet nets ≈ 0 because the moves it misses are larger than the ones it catches. That is the
clearest statement of why "accuracy" was never the right target.

None of the three survives multiplicity (Bonferroni p = 1.0 in every case).

## 5. Does volume or market cap matter? (`VOLUME_SIZE_PYPL_h3_2026-11-30.json`)

Pre-registered on the best daily-equity cell (PYPL, 3 days), non-overlapping rows, thresholds from
the training window, permutation p conditional on the fitted model inside each bucket:

| bucket | n | AUC | base rate | perm p |
|---|---:|---:|---:|---:|
| volume low | 10 | 0.600 | 0.500 | 0.31 |
| volume mid | 49 | 0.636 | 0.571 | 0.046 |
| volume high | 364 | 0.543 | 0.486 | 0.08 |
| mcap q1 (smallest) | 85 | 0.527 | 0.541 | 0.32 |
| mcap q2 | 84 | 0.600 | 0.607 | 0.034 |
| mcap q3 | 85 | 0.573 | 0.494 | 0.12 |
| mcap q4 | 84 | 0.600 | 0.524 | 0.054 |
| mcap q5 (largest) | 85 | **0.643** | 0.318 | **0.012** |

**Answer: no.** The nominal hits (largest-cap p=0.012 among 5 buckets, mid-volume p=0.046 among 3)
are what 8 bucket tests produce by chance; the highest-volume bucket — the one the mechanism would
predict — is the *weakest* (0.543, p=0.08), and the buckets are badly imbalanced (364 vs 49 vs 10
rows) because the training-window volume thresholds no longer partition the test window evenly.
Volume and size do not rescue predictability here.

## 6. Live forecasts logged at 2026-11-30 (~07:05 EST, before the US open)

`research/live_forecasts_2026-11-30.jsonl` — 11 forecasts from `tools/research/live_forecast.py`,
each with an isotonic-calibrated probability, the OOS hit-rate 95% CI, and an explicit label.

| symbol | bar / horizon | P(up) | OOS AUC | hit CI 95% | label |
|---|---|---:|---:|---|---|
| SPY | 1d / 1 | 0.548 | 0.506 | [0.520, 0.551] | not a demonstrated edge |
| QQQ | 1d / 1 | 0.558 | 0.508 | [0.522, 0.556] | not a demonstrated edge |
| AAPL | 1d / 1 | 0.519 | 0.524 | [0.505, 0.532] | not a demonstrated edge |
| MSFT | 1d / 1 | 0.518 | 0.493 | [0.484, 0.513] | not a demonstrated edge |
| NVDA | 1d / 1 | 0.542 | 0.512 | [0.490, 0.526] | not a demonstrated edge |
| AVGO | 1d / 5 | 0.554 | 0.549 | [0.524, 0.569] | not a demonstrated edge |
| PYPL | 1d / 3 | 0.503 | 0.550 | [0.493, 0.548] | not a demonstrated edge |
| SPY | 1h / 16h | 0.547 | 0.547 | [0.533, 0.607] | not a demonstrated edge |
| **ETHUSDT** | **4h / 16h** | **0.540** | **0.554** | **[0.524, 0.568]** | **candidate edge, forward-test only** |
| ETHUSDT | 1h / 1 | 0.482 | 0.527 | [0.505, 0.528] | not a demonstrated edge |
| BTCUSDT | 1h / 1 | 0.491 | 0.524 | [0.504, 0.526] | not a demonstrated edge |

Reading the certainty column honestly: a quoted 0.548 is a *calibrated model probability*, and its
95% band is the interval the backtest actually delivered. Whenever that band contains the base rate —
which is every row except ETH — the number is a guess with a well-behaved histogram, not a forecast
that has earned trust.

## 7. How to resolve them hourly

```bash
/usr/bin/python3 tools/research/monitor_forecasts.py            # resolve what can be resolved
/usr/bin/python3 tools/research/monitor_forecasts.py --watch 3600   # re-check hourly
```

It fills `resolution` for every forecast whose horizon bar now exists, then prints hit rate, the
Brier score against the base-rate forecast, and a calibration table (quoted probability vs realised
up-rate). Equity forecasts resolve after the 2026-11-30 session; the 1h crypto forecasts resolve
within the hour. NOTE: `data/cache/intraday/ETHUSDT_1h.csv` is one hour staler than BTCUSDT's; the
monitor uses the bar actually present, and a stale bar delays resolution rather than corrupting it.

## 8. Verdict

- **No algorithm here "works" in the sense of a demonstrated edge**, and the matrix is the evidence,
  not an opinion: 512 honest cells, one gate pass, and that pass dies on multiplicity.
- The theory that survives contact with the data is narrower: *crypto, 4h bars, ~1-day horizon, is
  the only place where direction is measurably above noise, at AUC ≈ 0.56 and p ≈ 0.01 uncorrected.*
- To promote it, it needs a forward ledger — the 11 forecasts above are the start — and roughly 300
  resolved non-overlapping trades before a Bonferroni-corrected claim can be made.

## 9. Reproduction

```bash
OMP_NUM_THREADS=1 PRED_WORKERS=8 /usr/bin/python3 tools/research/predictability_matrix.py
/usr/bin/python3 tools/research/validate_winner.py --symbol ETHUSDT --bar 1h --horizon 4 --perms 200
/usr/bin/python3 tools/research/validate_winner.py --symbol SPY --bar 1h --horizon 4 --perms 100
/usr/bin/python3 tools/research/volume_size_diagnostics.py --symbol PYPL --horizon 3
/usr/bin/python3 tools/research/live_forecast.py --symbol ETHUSDT --bar 1h --horizon 4
/usr/bin/python3 tools/research/monitor_forecasts.py
```

`OMP_NUM_THREADS=1` is not cosmetic: with 10 worker processes each defaulting to 20 OpenMP threads
the run oversubscribes 20 cores and takes >10 minutes on 98 cells; pinned, the whole 512-cell matrix
takes about 2 minutes. Seed 20261130 throughout.
