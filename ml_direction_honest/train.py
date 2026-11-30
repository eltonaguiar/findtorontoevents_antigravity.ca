"""
Per-fold training: XGB classifier + regressor, isotonic calibration, permutation importance.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.inspection import permutation_importance
from xgboost import XGBClassifier, XGBRegressor

logger = logging.getLogger(__name__)

def _to_numpy(X: pd.DataFrame) -> np.ndarray:
    """Convert DataFrame to float32 numpy array for XGBoost compatibility."""
    return X.astype(np.float32).values


@dataclass
class TrainResult:
    clf: XGBClassifier          # 3-class {-1,0,1} classifier
    clf_bin: XGBClassifier      # binary UP-vs-not classifier (direction signal)
    reg_h6: XGBRegressor
    reg_h20: XGBRegressor
    iso_calibrator: IsotonicRegression
    feature_importance_gain: dict
    perm_importance: dict
    n_train: int


def _class_weights_3class(y: np.ndarray) -> dict[int, float]:
    """Inverse frequency class weights for 3-class {-1,0,1}."""
    classes, counts = np.unique(y, return_counts=True)
    total = len(y)
    weights = {int(c): total / (len(classes) * cnt) for c, cnt in zip(classes, counts)}
    return weights


def _class_weights_binary(y: np.ndarray) -> float:
    """scale_pos_weight for binary (UP=1 vs not)."""
    pos = (y == 1).sum()
    neg = (y == 0).sum()
    return neg / max(pos, 1)


def train_fold(
    X_train: pd.DataFrame,
    y_dir_3class: pd.Series,
    y_dir_bin: pd.Series,
    y_mag_h6: pd.Series,
    y_mag_h20: pd.Series,
    val_fraction: float = 0.2,
) -> TrainResult:
    """Train models on a single fold's training data.

    Uses the last ``val_fraction`` of train as validation for early stopping
    and isotonic calibration.
    """
    n = len(X_train)
    val_size = int(n * val_fraction)
    if val_size < 50:
        val_size = min(50, n // 4)

    X_tr = X_train.iloc[:-val_size]
    X_val = X_train.iloc[-val_size:]

    y_tr_3 = y_dir_3class.iloc[:-val_size]
    y_val_3 = y_dir_3class.iloc[-val_size:]

    y_tr_bin = y_dir_bin.iloc[:-val_size]
    y_val_bin = y_dir_bin.iloc[-val_size:]

    y_tr_h6 = y_mag_h6.iloc[:-val_size]
    y_val_h6 = y_mag_h6.iloc[-val_size:]

    y_tr_h20 = y_mag_h20.iloc[:-val_size]
    y_val_h20 = y_mag_h20.iloc[-val_size:]

    # Drop NaN in targets
    mask_tr_3 = y_tr_3.notna()
    mask_val_3 = y_val_3.notna()
    mask_tr_bin = y_tr_bin.notna()
    mask_val_bin = y_val_bin.notna()
    mask_tr_h6 = y_tr_h6.notna()
    mask_val_h6 = y_val_h6.notna()
    mask_tr_h20 = y_tr_h20.notna()
    mask_val_h20 = y_val_h20.notna()

    # Convert to numpy for XGBoost
    X_tr_np = _to_numpy(X_tr)
    X_val_np = _to_numpy(X_val)

    # 3-class classifier
    clf = XGBClassifier(
        max_depth=3,
        n_estimators=300,
        learning_rate=0.03,
        subsample=0.8,
        colsample_bytree=0.7,
        min_child_weight=5,
        reg_lambda=2.0,
        reg_alpha=0.5,
        tree_method="hist",
        objective="multi:softprob",
        num_class=3,
        early_stopping_rounds=30,
        eval_metric="mlogloss",
        random_state=42,
        n_jobs=-1,
    )
    # Map labels {-1,0,1} -> {0,1,2}
    y_tr_3_mapped = y_tr_3[mask_tr_3].map({-1: 0, 0: 1, 1: 2})
    y_val_3_mapped = y_val_3[mask_val_3].map({-1: 0, 0: 1, 1: 2})

    sample_weight_3 = np.array([_class_weights_3class(y_tr_3_mapped.values)[int(v)] for v in y_tr_3_mapped])

    clf.fit(
        X_tr_np[mask_tr_3.values], y_tr_3_mapped.values,
        sample_weight=sample_weight_3,
        eval_set=[(X_val_np[mask_val_3.values], y_val_3_mapped.values)],
        verbose=False,
    )

    # Binary classifier (UP vs not)
    clf_bin = XGBClassifier(
        max_depth=3,
        n_estimators=300,
        learning_rate=0.03,
        subsample=0.8,
        colsample_bytree=0.7,
        min_child_weight=5,
        reg_lambda=2.0,
        reg_alpha=0.5,
        tree_method="hist",
        objective="binary:logistic",
        early_stopping_rounds=30,
        eval_metric="logloss",
        scale_pos_weight=_class_weights_binary(y_tr_bin[mask_tr_bin].values),
        random_state=42,
        n_jobs=-1,
    )
    clf_bin.fit(
        X_tr_np[mask_tr_bin.values], y_tr_bin[mask_tr_bin].values,
        eval_set=[(X_val_np[mask_val_bin.values], y_val_bin[mask_val_bin].values)],
        verbose=False,
    )

    # Regressor H=6
    reg_h6 = XGBRegressor(
        max_depth=3,
        n_estimators=300,
        learning_rate=0.03,
        subsample=0.8,
        colsample_bytree=0.7,
        min_child_weight=5,
        reg_lambda=2.0,
        reg_alpha=0.5,
        tree_method="hist",
        objective="reg:squarederror",
        early_stopping_rounds=30,
        eval_metric="rmse",
        random_state=42,
        n_jobs=-1,
    )
    reg_h6.fit(
        X_tr_np[mask_tr_h6.values], y_tr_h6[mask_tr_h6].values,
        eval_set=[(X_val_np[mask_val_h6.values], y_val_h6[mask_val_h6].values)],
        verbose=False,
    )

    # Regressor H=20
    reg_h20 = XGBRegressor(
        max_depth=3,
        n_estimators=300,
        learning_rate=0.03,
        subsample=0.8,
        colsample_bytree=0.7,
        min_child_weight=5,
        reg_lambda=2.0,
        reg_alpha=0.5,
        tree_method="hist",
        objective="reg:squarederror",
        early_stopping_rounds=30,
        eval_metric="rmse",
        random_state=42,
        n_jobs=-1,
    )
    reg_h20.fit(
        X_tr_np[mask_tr_h20.values], y_tr_h20[mask_tr_h20].values,
        eval_set=[(X_val_np[mask_val_h20.values], y_val_h20[mask_val_h20].values)],
        verbose=False,
    )

    # Isotonic calibration on validation tail (binary probs)
    val_probs = clf_bin.predict_proba(X_val_np[mask_val_bin.values])[:, 1]
    val_labels = y_val_bin[mask_val_bin].values
    iso = IsotonicRegression(out_of_bounds="clip")
    iso.fit(val_probs, val_labels)

    # Feature importance (gain)
    gain_imp = dict(zip(X_train.columns, clf.feature_importances_))

    # Permutation importance on validation set
    perm = permutation_importance(
        clf_bin, X_val_np[mask_val_bin.values], y_val_bin[mask_val_bin].values,
        n_repeats=10, random_state=42, n_jobs=-1, scoring="roc_auc"
    )
    perm_imp = dict(zip(X_train.columns, perm.importances_mean))

    return TrainResult(
        clf=clf,
        clf_bin=clf_bin,
        reg_h6=reg_h6,
        reg_h20=reg_h20,
        iso_calibrator=iso,
        feature_importance_gain=gain_imp,
        perm_importance=perm_imp,
        n_train=len(X_tr),
    )


def predict_fold(
    result: TrainResult,
    X_test: pd.DataFrame,
    y_test_3class: pd.Series,
    y_test_bin: pd.Series,
    y_test_h6: pd.Series,
    y_test_h20: pd.Series,
) -> dict:
    """Generate predictions on test fold."""
    X_test_np = _to_numpy(X_test)

    # 3-class probs
    proba_3 = result.clf.predict_proba(X_test_np)
    pred_3 = result.clf.predict(X_test_np)
    # Map back: 0->-1, 1->0, 2->1
    pred_3_mapped = np.array([-1, 0, 1])[pred_3]

    # Binary probs (calibrated). NOTE: must come from clf_bin — using the
    # 3-class clf's column 1 returns P(FLAT), which silently produced zero
    # "UP" signals (and a DSR crash on an empty return series).
    proba_bin_raw = result.clf_bin.predict_proba(X_test_np)[:, 1]
    proba_bin_cal = result.iso_calibrator.predict(proba_bin_raw)
    pred_bin = (proba_bin_cal > 0.5).astype(int)

    # Magnitude predictions
    pred_h6 = result.reg_h6.predict(X_test_np)
    pred_h20 = result.reg_h20.predict(X_test_np)

    return {
        "proba_3class": proba_3,
        "pred_3class": pred_3_mapped,
        "proba_bin_raw": proba_bin_raw,
        "proba_bin_cal": proba_bin_cal,
        "pred_bin": pred_bin,
        "pred_h6": pred_h6,
        "pred_h20": pred_h20,
    }


def save_models(result: TrainResult, fold_id: int, out_dir: str) -> None:
    """Persist models for this fold."""
    import os
    os.makedirs(out_dir, exist_ok=True)
    joblib.dump(result.clf, os.path.join(out_dir, f"fold{fold_id}_clf.pkl"))
    joblib.dump(result.clf_bin, os.path.join(out_dir, f"fold{fold_id}_clf_bin.pkl"))
    joblib.dump(result.reg_h6, os.path.join(out_dir, f"fold{fold_id}_reg_h6.pkl"))
    joblib.dump(result.reg_h20, os.path.join(out_dir, f"fold{fold_id}_reg_h20.pkl"))
    joblib.dump(result.iso_calibrator, os.path.join(out_dir, f"fold{fold_id}_iso.pkl"))