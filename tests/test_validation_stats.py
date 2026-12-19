"""Tests for tools/validation_stats.py (corrected DSR / MinTRL / purged CV)."""
import numpy as np
import pytest

from tools.validation_stats import (
    deflated_sharpe_ratio,
    expected_max_sharpe,
    min_track_record_length,
    purged_kfold_indices,
)


def test_dsr_is_a_probability_and_null_is_half():
    # when sr equals the expected max under the null, DSR is 0.5 exactly
    trials = [0.0, 0.1, 0.2]
    sr0 = expected_max_sharpe(trials)
    assert deflated_sharpe_ratio(sr0, trials, 1000) == pytest.approx(0.5, abs=1e-9)


def test_more_trials_deflate_more():
    trials = [0.0, 0.05, 0.10, 0.15, 0.20]
    narrow = deflated_sharpe_ratio(0.1, trials[:2], 500)
    wide = deflated_sharpe_ratio(0.1, trials, 500)
    assert wide < narrow


def test_dsr_increases_with_sample_and_is_bounded():
    trials = [0.0, 0.1]
    small = deflated_sharpe_ratio(0.05, trials, 100)
    big = deflated_sharpe_ratio(0.05, trials, 1000)
    assert 0.0 <= small < big <= 1.0


def test_min_trl_none_for_nonpositive_sr():
    assert min_track_record_length(0.0) is None
    assert min_track_record_length(-0.1) is None


def test_min_trl_matches_hand_calc_and_shrinks_with_sr():
    # normal returns, sr = 0.1: 1 + (1 + (3-1)/4 * sr^2) * (z/sr)^2
    expected = 1 + (1 + 0.5 * 0.01) * (1.645 / 0.1) ** 2
    assert min_track_record_length(0.1) == pytest.approx(expected)
    assert min_track_record_length(0.2) > min_track_record_length(0.5)


def test_purged_kfold_no_leakage_and_full_coverage():
    n, splits, embargo, horizon = 100, 5, 3, 5
    tests = []
    for train, test in purged_kfold_indices(n, splits, embargo=embargo, horizon=horizon):
        assert not set(train.tolist()) & set(test.tolist())
        a, b = int(test[0]), int(test[-1])
        banned = set(range(max(0, a - horizon), min(n, b + 1 + embargo)))
        assert not set(train.tolist()) & banned
        tests.append(set(test.tolist()))
    assert set().union(*tests) == set(range(n))
