# ML direction harness: empty reports, duplicate features, wrong classifier column

**Date:** 2026-11-30
**Area:** `ml_direction_honest/` (new honest direction+magnitude pipeline)
**Status:** fixed and verified by a full 10-symbol run

## What was broken

The 4h crypto harness (`ml_direction_honest/run.py`) had never actually produced a prediction. The
last artifact it wrote (`artifacts/direction_honest_20261130T075907Z.json`) reports
`"symbols": {}` with `bars_per_symbol` all zeros — a "successful" run that scored nothing.

Four independent defects stacked up:

1. **Zero data loaded, exit code 0.** `--data-dir` defaults to the relative path
   `data/cache/binance_4h`. Run from any other working directory the CSVs are not found, every
   symbol is skipped, and the script still wrote a report and returned success.
2. **Duplicate feature columns.** `build_all_features()` concatenates the `crypto_ml_edge` engine
   block with momentum/regime blocks that re-emit `rsi_14`, `funding_rate`, `funding_zscore` and
   `funding_momentum`. Duplicate labels make `data[col]` return a DataFrame, so XGBoost raised
   `AttributeError: 'DataFrame' object has no attribute 'dtype'` and all 10 symbols failed.
3. **Wrong model used for the direction signal.** `TrainResult` never stored `clf_bin` (the binary
   UP-vs-not classifier). `predict_fold()` therefore took `result.clf.predict_proba(X)[:, 1]` — the
   **3-class** model's column 1, which is P(FLAT). The "UP" probabilities were unrelated to UP.
   Because they almost never exceeded 0.5, the trade series was empty, which surfaced as
   `ValueError: n_obs must be >= 2` from `deflated_sharpe_ratio`.
4. **Not JSON-serializable report.** Once folds did run, sklearn/xgboost returned `float32`, and
   `json.dump` raised `TypeError: Object of type float32 is not JSON serializable` after the whole
   run — losing all metrics.

## What changed

| File | Change |
|---|---|
| `ml_direction_honest/run.py` | Resolve `--data-dir`/`--funding-dir` against `REPO_ROOT`; abort (exit 1) when zero symbols load or every symbol fails; `json.dump(..., default=_json_default)` for numpy scalars; record `data_dir` and `symbols_loaded` in the report. |
| `ml_direction_honest/features.py` | Drop duplicate column labels after concatenation, keeping the first (engine) occurrence and logging the dropped names. |
| `ml_direction_honest/train.py` | Add `clf_bin` to `TrainResult`, return and persist it, and read calibrated UP probabilities from `clf_bin.predict_proba(...)[:, 1]`. |
| `ml_direction_honest/stats.py` | `deflated_sharpe_proxy` returns 0.0 when `n_obs < 2` instead of raising. |

## Verification

```
/usr/bin/python3 ml_direction_honest/run.py --cost-bps 20
```

- Exit 0, `data_audit.symbols_loaded = 10`, 10,957 bars per symbol, 102 features.
- All 10 symbols scored (previously 0); every symbol `verdict=HONEST_NULL`.
- Leakage tests still green (`L8a_train_on_future`, `L8b_shuffle_future`, L1-L7).
- Artifacts written: `ml_direction_honest/artifacts/direction_honest_20261130T083106Z.{json,md}`
  and `artifacts/latest.json`.

## Result (unchanged conclusion, now actually measured)

Direction, triple-barrier TP-first vs SL-first, 20 bp round trip, 10 pairs × 4 folds:

- mean accuracy 0.8104 vs majority-class baseline 0.8139 — **below baseline**;
- mean ROC-AUC 0.553 — weak ranking skill, above chance;
- only 11 of 40 symbol-folds traded at all; BTCUSDT traded twice for −135.5 bp and −70.7 bp;
- magnitude regression mean R²(h=6) = −0.007, R²(h=20) = −0.03 — no skill;
- bear fold skipped on every symbol (400 train bars < `MIN_TRAIN=500`), and the rule is long-only,
  so C5 and short-side skill are still untested.

No look-ahead is involved: features use bars ≤ t, labels only use bars > t, and the expanding
walk-forward never puts a bar in both train and test of the same prediction.
