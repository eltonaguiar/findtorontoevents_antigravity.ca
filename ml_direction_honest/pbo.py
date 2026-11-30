"""
Lightweight PBO (Probability of Backtest Overfitting) proxy.

Splits OOS into 16 contiguous blocks, forms balanced 8/8 train-test combos
(C(16,8)=12870 → subsample 500), ranks model vs baselines on "train" blocks,
checks if "train-best" underperforms median on "test" blocks.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def pbo_proxy(
    oos_returns: np.ndarray,
    baseline_returns_list: list[np.ndarray],
    n_blocks: int = 16,
    n_combos: int = 500,
    min_block_size: int = 50,
) -> float:
    """Compute PBO proxy.

    Parameters
    ----------
    oos_returns : np.ndarray
        Model's OOS per-bar returns (net of cost).
    baseline_returns_list : list[np.ndarray]
        List of baseline strategy OOS returns (same length).
    n_blocks : int
        Number of contiguous blocks to split OOS into.
    n_combos : int
        Number of random 8/8 combos to sample (max C(16,8)=12870).
    min_block_size : int
        Minimum block size; if OOS too short, reduces n_blocks.

    Returns
    -------
    float
        PBO proxy in [0, 1]. <0.5 is good; >0.5 suggests overfitting.
    """
    n = len(oos_returns)
    if n < min_block_size * 4:
        return 0.5  # Not enough data

    actual_blocks = min(n_blocks, n // min_block_size)
    if actual_blocks < 4:
        return 0.5

    block_size = n // actual_blocks
    all_strats = [oos_returns] + baseline_returns_list
    n_strats = len(all_strats)

    # Split into blocks
    blocks = []
    for i in range(actual_blocks):
        start = i * block_size
        end = start + block_size if i < actual_blocks - 1 else n
        block_data = [s[start:end] for s in all_strats]
        blocks.append(block_data)

    # Generate random balanced splits
    np.random.seed(42)
    n_half = actual_blocks // 2
    combos = []
    for _ in range(n_combos):
        perm = np.random.permutation(actual_blocks)
        train_idx = np.sort(perm[:n_half])
        test_idx = np.sort(perm[n_half:])
        combos.append((train_idx, test_idx))

    # For each combo, find best on train, check on test
    overfit_count = 0
    for train_idx, test_idx in combos:
        # Compute Sharpe on train blocks
        train_sharpes = []
        for s_idx in range(n_strats):
            train_rets = np.concatenate([blocks[b][s_idx] for b in train_idx])
            if len(train_rets) > 1 and train_rets.std() > 1e-10:
                sr = train_rets.mean() / train_rets.std() * np.sqrt(2190)
            else:
                sr = -np.inf
            train_sharpes.append(sr)

        # Best on train
        best_strat = int(np.argmax(train_sharpes))

        # Evaluate on test
        test_sharpes = []
        for s_idx in range(n_strats):
            test_rets = np.concatenate([blocks[b][s_idx] for b in test_idx])
            if len(test_rets) > 1 and test_rets.std() > 1e-10:
                sr = test_rets.mean() / test_rets.std() * np.sqrt(2190)
            else:
                sr = -np.inf
            test_sharpes.append(sr)

        # If best-on-train is below median on test → overfit signal
        median_test = np.median(test_sharpes)
        if test_sharpes[best_strat] < median_test:
            overfit_count += 1

    return overfit_count / len(combos)