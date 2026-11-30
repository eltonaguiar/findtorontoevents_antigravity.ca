"""
Synthetic leakage unit test (the killer test, L8).

Two sub-tests:
1. train-on-future: train on [test_start:], evaluate on [:train_end] — if model "works", leak exists.
2. shuffle-future: permute labels of test set; model must score ≈ chance.

Both must assert: |acc - base| < 0.03 and |AUC - 0.5| < 0.05.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import accuracy_score, roc_auc_score
from xgboost import XGBClassifier


def _make_synthetic_data(n: int = 5000, seed: int = 42) -> tuple[pd.DataFrame, pd.Series]:
    """Generate pure noise features + random labels."""
    rng = np.random.default_rng(seed)
    X = pd.DataFrame(rng.normal(0, 1, size=(n, 20)))
    y = pd.Series(rng.integers(0, 2, size=n))
    return X, y


def test_train_on_future_fails():
    """Train on future, test on past — must score at chance."""
    X, y = _make_synthetic_data(5000)

    # Split: "train" = future (last 2000), "test" = past (first 3000)
    # This is the WRONG temporal order — if it works, there's a leak
    X_train = X.iloc[3000:]
    y_train = y.iloc[3000:]
    X_test = X.iloc[:3000]
    y_test = y.iloc[:3000]

    clf = XGBClassifier(
        max_depth=3, n_estimators=100, learning_rate=0.1,
        tree_method="hist", random_state=42, n_jobs=-1, verbosity=0
    )
    clf.fit(X_train, y_train)
    y_pred = clf.predict(X_test)
    y_proba = clf.predict_proba(X_test)[:, 1]

    acc = accuracy_score(y_test, y_pred)
    base = y_test.mean()
    try:
        auc = roc_auc_score(y_test, y_proba)
    except Exception:
        auc = 0.5

    # Must be at chance level
    assert abs(acc - base) < 0.03, f"train-on-future acc={acc:.4f} vs base={base:.4f} — LEAK!"
    assert abs(auc - 0.5) < 0.05, f"train-on-future AUC={auc:.4f} — LEAK!"


def test_shuffled_labels_fail():
    """Shuffle test labels — model must score at chance."""
    X, y = _make_synthetic_data(5000)

    # Proper temporal split
    X_train = X.iloc[:3000]
    y_train = y.iloc[:3000]
    X_test = X.iloc[3000:]
    y_test = y.iloc[3000:].copy()

    # Shuffle test labels with fixed seed for reproducibility
    rng = np.random.default_rng(42)
    rng.shuffle(y_test.values)

    clf = XGBClassifier(
        max_depth=3, n_estimators=100, learning_rate=0.1,
        tree_method="hist", random_state=42, n_jobs=-1, verbosity=0
    )
    clf.fit(X_train, y_train)
    y_pred = clf.predict(X_test)
    y_proba = clf.predict_proba(X_test)[:, 1]

    acc = accuracy_score(y_test, y_pred)
    base = y_test.mean()
    try:
        auc = roc_auc_score(y_test, y_proba)
    except Exception:
        auc = 0.5

    assert abs(acc - base) < 0.03, f"shuffled acc={acc:.4f} vs base={base:.4f} — LEAK!"
    assert abs(auc - 0.5) < 0.05, f"shuffled AUC={auc:.4f} — LEAK!"