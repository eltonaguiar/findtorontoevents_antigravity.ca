"""
Labels for the honest direction+magnitude pipeline.

- ``build_labels_3class``: adapted from ``crypto_ml_edge.labeler.build_labels``
  with the one-line divergence: SL-first emits -1 (not 0). Same scan loop,
  same cost gate, same zero-lookahead semantics.
- ``build_labels_binary``: UP-vs-not (1 if 3class==+1 else 0).
- ``magnitude_targets``: forward log-return at H ∈ {6, 20} bars (in bps).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from crypto_ml_edge.config import TPSL_CONFIG, get_total_cost


def _atr_raw(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    """Raw ATR (absolute price units), Wilder smoothing."""
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()


def compute_atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    """ATR as fraction of close (stationary), for feature use."""
    atr_abs = _atr_raw(high, low, close, period)
    return atr_abs / (close + 1e-10)


def compute_atr_abs(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    """Absolute ATR for barrier computation."""
    return _atr_raw(high, low, close, period)


def build_labels_3class(
    close: pd.Series,
    high: pd.Series,
    low: pd.Series,
    atr: pd.Series,
    timeframe: str = "4h",
    pair: str = "BTCUSDT",
) -> pd.Series:
    """Triple-barrier 3-class label: +1 (TP first), -1 (SL first), 0 (timeout).

    Adapted from ``crypto_ml_edge.labeler.build_labels`` — identical scan loop
    and cost gate; the ONLY divergence is the ``elif sl_bar`` branch emits -1
    instead of 0 (so SL-first is distinguishable from timeout).
    """
    cfg = TPSL_CONFIG[timeframe]
    tp_mult = cfg["tp_atr_mult"]
    sl_mult = cfg["sl_atr_mult"]
    max_hold = cfg["max_hold_bars"]
    min_profitable_move = get_total_cost(pair)

    n = len(close)
    labels = np.zeros(n, dtype=np.int8)

    close_arr = close.values
    high_arr = high.values
    low_arr = low.values
    atr_arr = atr.values

    for i in range(n - 1):
        entry_price = close_arr[i]
        if entry_price <= 0:
            continue
        atr_val = atr_arr[i]
        if np.isnan(atr_val) or atr_val <= 0:
            continue

        tp_level = entry_price + tp_mult * atr_val
        sl_level = entry_price - sl_mult * atr_val
        cost_threshold = entry_price * min_profitable_move

        tp_bar = None
        sl_bar = None
        end = min(i + max_hold, n - 1)
        for j in range(i + 1, end + 1):
            if tp_bar is None and high_arr[j] >= tp_level:
                tp_bar = j
            if sl_bar is None and low_arr[j] <= sl_level:
                sl_bar = j
            if tp_bar is not None and sl_bar is not None:
                break

        if tp_bar is not None and (sl_bar is None or tp_bar <= sl_bar):
            gross_move = tp_level - entry_price
            if gross_move >= cost_threshold:
                labels[i] = 1
        elif sl_bar is not None and (tp_bar is None or sl_bar < tp_bar):
            labels[i] = -1  # ← DIVERGENCE: -1 instead of 0
        # else timeout → 0 (already set)

    return pd.Series(labels, index=close.index, dtype="int8", name="label_3class")


def build_labels_binary(label_3class: pd.Series) -> pd.Series:
    """Binary UP-vs-not: 1 if 3class==+1 else 0."""
    return (label_3class == 1).astype("int8").rename("label_bin")


def magnitude_targets(close: pd.Series, horizons: list[int]) -> dict[str, pd.Series]:
    """Forward log-return in bps at each horizon H.

    ``y_mag_H = log(close[T+H] / close[T]) * 10000``
    """
    log_close = np.log(close)
    out: dict[str, pd.Series] = {}
    for h in horizons:
        fwd = log_close.shift(-h) - log_close
        out[f"y_mag_{h}"] = (fwd * 10000.0).rename(f"y_mag_{h}")
    return out
