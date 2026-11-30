"""
Walk-forward splits wrapper + explicit 2022-bear fold.

Wraps ``crypto_ml_edge.validation.WalkForwardSplit`` and adds the mandatory
bear fold covering 2022-01-01..2022-12-31.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import numpy as np
import pandas as pd

from crypto_ml_edge.validation import WalkForwardSplit, Fold as CoreFold


@dataclass(frozen=True)
class Fold:
    """Extended fold with bear flag and timestamp bounds."""
    fold_id: int
    train_start: int
    train_end: int
    test_start: int
    test_end: int
    train_start_ts: Optional[pd.Timestamp] = None
    train_end_ts: Optional[pd.Timestamp] = None
    test_start_ts: Optional[pd.Timestamp] = None
    test_end_ts: Optional[pd.Timestamp] = None
    is_bear_fold: bool = False


def build_walkforward_folds(
    n_samples: int,
    timestamps: pd.DatetimeIndex,
    n_splits: int = 5,
    purge_gap: int = 20,
    embargo_pct: float = 0.01,
    min_train: int = 2000,
    min_test: int = 800,
) -> List[Fold]:
    """Generate 5 expanding folds + 1 mandatory 2022-bear fold.

    Returns list of Fold objects. The bear fold is appended as the last fold
    (fold_id=5) with is_bear_fold=True.
    """
    # Primary expanding schedule
    core = WalkForwardSplit(
        n_samples=n_samples,
        n_splits=n_splits,
        purge_gap=purge_gap,
        embargo_pct=embargo_pct,
        min_train=min_train,
        min_test=min_test,
        rolling=False,
        timestamps=timestamps,
    )

    folds: List[Fold] = []
    for f in core.folds:
        folds.append(Fold(
            fold_id=f.fold_id,
            train_start=f.train_start,
            train_end=f.train_end,
            test_start=f.test_start,
            test_end=f.test_end,
            train_start_ts=f.train_start_ts,
            train_end_ts=f.train_end_ts,
            test_start_ts=f.test_start_ts,
            test_end_ts=f.test_end_ts,
            is_bear_fold=False,
        ))

    # --- Mandatory 2022-bear fold ---
    # 2022-01-01 to 2022-12-31 in iloc terms
    bear_start_ts = pd.Timestamp("2022-01-01", tz="UTC")
    bear_end_ts = pd.Timestamp("2022-12-31 23:59:59", tz="UTC")

    # Find iloc boundaries
    test_start_iloc = int(timestamps.searchsorted(bear_start_ts))
    test_end_iloc = int(timestamps.searchsorted(bear_end_ts, side="right"))

    if test_end_iloc <= test_start_iloc:
        # Bear period not in data
        raise RuntimeError("2022 bear period not covered by timestamps")

    # Train: [0, 500) with relaxed min_train=400
    train_start = 0
    train_end = max(400, test_start_iloc - purge_gap)  # ensure purge gap

    # Purge gap between train and test
    effective_test_start = train_end + purge_gap
    if effective_test_start >= test_end_iloc:
        raise RuntimeError("Bear fold: purge gap eats entire test window")

    folds.append(Fold(
        fold_id=len(folds),
        train_start=train_start,
        train_end=train_end,
        test_start=effective_test_start,
        test_end=test_end_iloc,
        train_start_ts=timestamps[train_start] if train_start < len(timestamps) else None,
        train_end_ts=timestamps[min(train_end - 1, len(timestamps) - 1)] if train_end > 0 else None,
        test_start_ts=timestamps[effective_test_start] if effective_test_start < len(timestamps) else None,
        test_end_ts=timestamps[min(test_end_iloc - 1, len(timestamps) - 1)] if test_end_iloc > 0 else None,
        is_bear_fold=True,
    ))

    # Verify regime coverage on ALL folds
    all_core_folds = core.folds + [CoreFold(
        fold_id=folds[-1].fold_id,
        train_start=folds[-1].train_start,
        train_end=folds[-1].train_end,
        test_start=folds[-1].test_start,
        test_end=folds[-1].test_end,
        train_start_ts=folds[-1].train_start_ts,
        train_end_ts=folds[-1].train_end_ts,
        test_start_ts=folds[-1].test_start_ts,
        test_end_ts=folds[-1].test_end_ts,
    )]

    # Create a temp splitter just for verification
    verifier = WalkForwardSplit(
        n_samples=n_samples,
        n_splits=n_splits,
        purge_gap=purge_gap,
        embargo_pct=embargo_pct,
        min_train=min_train,
        min_test=min_test,
        rolling=False,
        timestamps=timestamps,
    )
    verifier.folds = all_core_folds  # type: ignore
    try:
        verifier.verify_regime_coverage()
    except RuntimeError as exc:
        raise RuntimeError(f"NO_BEAR_FOLD: {exc}") from exc

    return folds


def fold_summary(folds: List[Fold]) -> str:
    lines = [f"WalkForward: {len(folds)} folds"]
    for f in folds:
        bear = " [BEAR]" if f.is_bear_fold else ""
        if f.train_start_ts is not None:
            lines.append(
                f"  Fold {f.fold_id}{bear}: "
                f"train [{f.train_start_ts.date()} - {f.train_end_ts.date()}] ({f.train_end - f.train_start} bars) → "
                f"test [{f.test_start_ts.date()} - {f.test_end_ts.date()}] ({f.test_end - f.test_start} bars)"
            )
        else:
            lines.append(
                f"  Fold {f.fold_id}{bear}: "
                f"train [{f.train_start}:{f.train_end}] ({f.train_end - f.train_start} bars) → "
                f"test [{f.test_start}:{f.test_end}] ({f.test_end - f.test_start} bars)"
            )
    return "\n".join(lines)