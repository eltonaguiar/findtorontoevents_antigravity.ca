# Machine-learning algorithms — what exists, what it has actually proved (2026-12-02)

Reviewed: the ML artifacts in `findtorontoevents_antigravity.ca` and the ML analysis in
`eltonaguiar/antigravity_review_Nov192026` (`ML_TOP_GAINERS_BRIEF.md`,
`35_TOP_GAINERS_HARVEST_2026-11-23/SYNTHESIS.md`, `01_INVENTORY/asset_classes_investment_hub.md`).

## 1. Inventory — six model families, four with saved artifacts

| family | artifact | trained | training set | honest read |
|---|---|---|---|---|
| `ml_gatekeeper` | `models/gatekeeper_{new,old}.joblib` | 2026-11-20 | 3,500 closed trades, 32 features, base WR 0.416 | **the only model with a defensible signal** (see §2) |
| `meta_strategy` meta-label | `meta_label_model.joblib`, `meta_learner.joblib` | 2026-11-19 | 5,000 samples (1,871 pos / 3,129 neg) | unstable: CV folds 0.456 / 0.674 / 0.466 (§3) |
| `skyrocket_detector` | `skyrocket_model.joblib` | 2026-05-25 | 8,770 bars, **24 positives** (0.27%) | **learned nothing**: precision/recall/F1 = 0.0, AUC = NaN (§3) |
| `claude_gainer_ml` | `claude_{rf,xgb,scaler}.joblib` | 2026-05-25 | 20 features | stale by ~6 months, no recorded OOS metrics |
| `ml_consensus` | `consensus.py` + `models/consensus_report.json` | — | wraps others | a wrapper, not a model |
| `ml_enhanced_*` (live picks) | — | — | — | 24 pick rows over 8 strategies, n = 2–4 each (§4) |

Artifacts exist for six families and **metrics files exist for four**. That distinction matters:
a saved `.joblib` proves a fit ran, not that it discriminates.

## 2. The gatekeeper is the one real result

`ml_gatekeeper/models/training_report.json` — 3,500 real closed trade outcomes (explicitly no
synthetic data), 32 features, base win rate **0.416**:

| fold | accuracy | precision | AUC |
|---|---|---|---|
| 1 | 0.630 | 0.559 | 0.672 |
| 2 | 0.581 | 0.426 | 0.581 |
| 3 | 0.588 | 0.523 | 0.598 |
| 4 | 0.557 | 0.500 | 0.572 |
| 5 | 0.566 | 0.617 | 0.628 |

Mean AUC ≈ **0.61**, mean precision ≈ 0.525 against a 0.416 base rate — roughly a **1.25× lift**.
That is weak but not noise: five folds, all above 0.57 AUC, and none of them at a level that
smells of leakage (the brief's rule: "an IC above 0.1 is rejected on sight"). A gatekeeper that
sorts 52% precision from a 42% base is worth using as a *filter*, and worth nothing as a P&L claim.

## 3. Two of the models are broken, and the metrics say so plainly

- **`skyrocket_detector`**: 24 positives in 8,770 bars (0.27%). Validation `avg_precision`,
  `avg_recall`, `avg_f1` are all **0.0**, `avg_auc` is **NaN**, over 2 folds. The model predicts
  the negative class every time. It should be retrained on a resampled/base-rate-corrected target
  or deleted; today it emits a "detector" that cannot detect.
- **`meta_strategy` meta-label**: `cv_accuracy` 0.5322 but the three fold scores are
  **0.4565 / 0.6737 / 0.4664** — a 21-point spread, with two folds at or below coin-flip. Worse,
  every `feature_importance` entry in `meta_label_stats.json` reads **0.0**, which means the model
  is not using its features. A 0.53 average accuracy hiding two sub-chance folds is not a signal.

## 4. The live `ml_enhanced_*` family cannot be judged yet

24 pick rows across 8 strategies, **2–4 rows each**: `ml_enhanced_BNBUSDT_15m_B_lightgbm` (4),
`LINKUSDT_4h_A_xgboost` (4), `ARBUSDT_1h_D_ensemble_stack` (4), `LTCUSDT_4h_A_xgboost` (4),
`ml_momentum_composite` (3), `TRXUSDT_4h_D_ensemble_stack` (2).

The corroboration file quotes the range honestly: `ml_enhanced_ARBUSDT` at **+66.18% on n=6** and
`ml_enhanced_TRXUSDT_1d_B_lightgbm` at **−68.72% on n=24**. Those are the same family pointing in
opposite directions with single-digit-to-twenty samples. Per the synthesis power table, a 2× lift
over a 5% base rate needs **150 periods**; nothing here is close. The family is **unproven, not
failed** — but reporting its winners as evidence of an ML edge would be small-sample selection.

## 5. Verdict

The repo's own inventory already states it: *"gatekeeper/consensus wrappers exist; the strict
ledger sees no ML edge."* The evidence supports a sharper version:

1. **One usable component**: the gatekeeper (AUC 0.61, 1.25× precision lift) — keep, monitor drift
   (`drift_baseline.json` exists), and do not let it size positions.
2. **Two broken components**: `skyrocket_detector` (zero recall) and the meta-label folds
   (unstable, zero feature importance) — retrain or retire.
3. **One stale component**: `claude_gainer_ml`, 6 months old with no OOS record.
4. **One unproven family**: `ml_enhanced_*`, n = 2–24 — needs 150+ periods per cell before any claim.
5. The brief's first deliverable — the **class × horizon × direction base-rate table** — still does
   not exist, and without it no `ml_enhanced_*` number is interpretable.

## Sources

- `ml_gatekeeper/models/training_report.json`, `drift_baseline.json`, `strategy_router.json`
- `meta_strategy/data/meta_label_stats.json`, `meta_learner_stats.json`
- `skyrocket_detector/data/training_meta.json`
- `claude_gainer_ml/models/training_meta.json`
- `audit_dashboard/data/dashboard_data.json` (ml_* pick rows)
- `antigravity_review_Nov192026/ML_TOP_GAINERS_BRIEF.md`, `35_TOP_GAINERS_HARVEST_2026-11-23/SYNTHESIS.md`,
  `06_CORROBORATION_UNIVERSAL_PISCES/01_FRESH_TRACKING_GAPS.md`,
  `01_INVENTORY/asset_classes_investment_hub.md`
