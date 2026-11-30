"""
Momentum / returns add-ons — REUSE engine.py + small add-ons.

- Reuse from engine.build_features: ret_1h, ret_4h, ret_24h, ret_7d (for 4h: 1, 6, 42 bars)
- Add: ret_3b, ret_12b (pct_change(3/12))
- z-scored momentum: zscore_20 = (ret_6b - rolling_mean_60(ret_6b)) / rolling_std_60
- RSI slope: rsi_14.diff(3)/3
- Acceleration: ret_6b.diff(6)
- Streak length: signed count of consecutive same-sign close.diff(), capped at ±10
- Cyclical time-of-day / day-of-week: hour_sin/cos, dow_sin/cos
"""
from __future__ import annotations

import numpy as np
import pandas as pd


MOMENTUM_FEATURE_NAMES: list[str] = [
    # Returns from engine.py (already in FEATURE_NAMES): ret_1h, ret_4h, ret_24h, ret_7d
    # Added here:
    "ret_3b", "ret_12b",
    "zscore_20",
    "rsi_slope_3",
    "accel_6b",
    "streak_10",
    "hour_sin", "hour_cos", "dow_sin", "dow_cos",
]


def build_momentum_features(ohlcv: pd.DataFrame, rsi_14: pd.Series | None = None) -> pd.DataFrame:
    """Build momentum add-on features.

    Parameters
    ----------
    ohlcv : pd.DataFrame
        Columns [open, high, low, close, volume], tz-aware DatetimeIndex.
    rsi_14 : pd.Series, optional
        Precomputed RSI(14) from engine.py (if None, will compute).

    Returns
    -------
    pd.DataFrame with columns MOMENTUM_FEATURE_NAMES.
    """
    c = ohlcv["close"]
    n = len(c)
    idx = ohlcv.index

    # Returns
    ret_3b = c.pct_change(3)
    ret_12b = c.pct_change(12)

    # z-scored 6b momentum (engine gives ret_6b as ret_24h for 4h)
    ret_6b = c.pct_change(6)
    rm = ret_6b.rolling(60, min_periods=60).mean()
    rs = ret_6b.rolling(60, min_periods=60).std()
    zscore_20 = (ret_6b - rm) / (rs + 1e-10)

    # RSI slope
    if rsi_14 is None:
        # fallback compute
        delta = c.diff()
        gain = delta.clip(lower=0).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
        rsi_14 = 100.0 - 100.0 / (1.0 + gain / (loss + 1e-10))
    rsi_slope_3 = rsi_14.diff(3) / 3.0

    # Acceleration (change in 6b momentum over 6 bars)
    accel_6b = ret_6b.diff(6)

    # Streak length
    diff = c.diff()
    sign = np.sign(diff)
    streak = pd.Series(0, index=idx, dtype=float)
    for i in range(1, n):
        if pd.isna(sign.iloc[i]) or pd.isna(sign.iloc[i-1]):
            streak.iloc[i] = 0
        elif sign.iloc[i] == sign.iloc[i-1] and sign.iloc[i] != 0:
            streak.iloc[i] = streak.iloc[i-1] + sign.iloc[i]
        else:
            streak.iloc[i] = sign.iloc[i] if sign.iloc[i] != 0 else 0
    streak = streak.clip(-10, 10)

    # Cyclical time features
    hour = idx.hour
    dow = idx.dayofweek
    hour_sin = np.sin(2 * np.pi * hour / 24.0)
    hour_cos = np.cos(2 * np.pi * hour / 24.0)
    dow_sin = np.sin(2 * np.pi * dow / 7.0)
    dow_cos = np.cos(2 * np.pi * dow / 7.0)

    out = pd.DataFrame({
        "ret_3b": ret_3b,
        "ret_12b": ret_12b,
        "zscore_20": zscore_20,
        "rsi_slope_3": rsi_slope_3,
        "accel_6b": accel_6b,
        "streak_10": streak,
        "hour_sin": hour_sin,
        "hour_cos": hour_cos,
        "dow_sin": dow_sin,
        "dow_cos": dow_cos,
    }, index=idx)

    return out[MOMENTUM_FEATURE_NAMES]