"""Regression tests: purge/embargo windows must be time-based, not row-based.

``alpha_engine.validation.purged_cv.PurgedKFoldCV`` documents ``purge_days``
and ``embargo_days`` as *days* ("Purges N days around train/test boundary",
"Adds embargo period after each test set"). Before the 2026-12-14 fix,
``split()`` applied them as integer *row* offsets, so on intraday bars a
"5-day" embargo removed only 5 rows and left ~115 hourly bars inside the
forbidden window — leaking test-period-adjacent observations into training.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from alpha_engine.validation.purged_cv import PurgedKFoldCV  # noqa: E402


def _leak_count(dates, train_idx, test_idx, purge_days, embargo_days):
    """Number of train bars whose timestamp falls inside the forbidden window."""
    lo = dates[test_idx[0]] - pd.Timedelta(days=purge_days)
    hi = dates[test_idx[-1]] + pd.Timedelta(days=embargo_days)
    train_dates = dates[train_idx]
    return int(((train_dates >= lo) & (train_dates <= hi)).sum())


def test_intraday_embargo_is_time_based():
    """No train bar may fall within purge/embargo of any fold boundary."""
    dates = pd.date_range("2024-01-01", periods=720, freq="1h")  # 30 days
    cv = PurgedKFoldCV(n_folds=5, purge_days=5, embargo_days=5)
    splits = cv.split(dates)
    assert len(splits) == 5
    for train_idx, test_idx in splits:
        leaked = _leak_count(dates, train_idx, test_idx, 5, 5)
        assert leaked == 0, f"{leaked} bars leak into the 5-day purge/embargo window"


def test_intraday_embargo_removes_full_five_days():
    """A 5-day embargo must exclude ~120 hourly bars, not 5."""
    dates = pd.date_range("2024-01-01", periods=720, freq="1h")
    cv = PurgedKFoldCV(n_folds=5, purge_days=5, embargo_days=5)
    train_idx, test_idx = cv.split(dates)[0]
    test_end = dates[test_idx[-1]]
    # Bars strictly after the test end and within +5 days.
    after_mask = (dates > test_end) & (dates <= test_end + pd.Timedelta(days=5))
    assert int(after_mask.sum()) == 120  # 5 * 24 hourly bars
    # None of those bars may appear in the train split.
    assert not np.any(np.isin(train_idx, np.flatnonzero(after_mask)))


def test_daily_bars_unchanged():
    """On daily bars 1 row == 1 day, so the fix must not change behaviour."""
    dates = pd.date_range("2024-01-01", periods=600, freq="1D")
    cv = PurgedKFoldCV(n_folds=5, purge_days=5, embargo_days=5)
    for train_idx, test_idx in cv.split(dates):
        assert _leak_count(dates, train_idx, test_idx, 5, 5) == 0
    # Numeric regression: fold 0 on 600 daily bars -> fold_size 120, test
    # [0,120); a 5-day embargo makes the first train bar index 125.
    train_idx, test_idx = cv.split(dates)[0]
    assert int(train_idx.min()) == 120 + 5


def test_non_datetime_index_falls_back_positional():
    """Without timestamps, "days" is undefined -> keep legacy row-offset path."""
    dates = pd.RangeIndex(600)
    cv = PurgedKFoldCV(n_folds=5, purge_days=5, embargo_days=5)
    train_idx, test_idx = cv.split(dates)[0]
    assert int(train_idx.min()) == 120 + 5
