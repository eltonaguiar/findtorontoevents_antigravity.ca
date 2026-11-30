"""
Candlestick anatomy + named patterns — ADAPT from alpha_engine.pattern_cnn_lite.

- ``extract_visual_features`` expects capitalized OHLCV columns and >= window+10 rows.
- We call it per-anchor on a slice of length window+10 ending at anchor i.
- Add 6 new features: gap_up, gap_down, inside_bar, outside_bar, marubozu_bull, marubozu_bear.
- Total: ~49 (from function) + 6 = 55 columns.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

try:
    from alpha_engine.pattern_cnn_lite import extract_visual_features
except ImportError as exc:
    raise ImportError("alpha_engine.pattern_cnn_lite not importable") from exc


# --- Feature names in the exact order they appear in extract_visual_features ---
# Verified by reading the function source (189 feature lines)
CANVAS_FEATURE_NAMES: list[str] = [
    # Per-candle shape (last 5 bars, i=0 oldest of 5 ... 4 newest)
    "body_ratio_0", "upper_wick_ratio_0", "lower_wick_ratio_0", "is_bullish_0", "body_size_vs_avg_0",
    "body_ratio_1", "upper_wick_ratio_1", "lower_wick_ratio_1", "is_bullish_1", "body_size_vs_avg_1",
    "body_ratio_2", "upper_wick_ratio_2", "lower_wick_ratio_2", "is_bullish_2", "body_size_vs_avg_2",
    "body_ratio_3", "upper_wick_ratio_3", "lower_wick_ratio_3", "is_bullish_3", "body_size_vs_avg_3",
    "body_ratio_4", "upper_wick_ratio_4", "lower_wick_ratio_4", "is_bullish_4", "body_size_vs_avg_4",
    # Named patterns (13)
    "engulfing_bullish", "engulfing_bearish", "hammer", "shooting_star", "doji",
    "three_white_soldiers", "three_black_crows", "morning_star", "evening_star",
    "piercing_line", "dark_cloud_cover", "harami_bullish", "harami_bearish",
    # Trend/context (10)
    "trend_5", "trend_20", "volatility_ratio", "volume_climax", "rsi_14",
    "position_in_range", "bullish_pattern_count", "bearish_pattern_count",
    "pattern_strength", "near_support", "near_resistance",
]

# Add-on candle features (6)
ADDON_CANDLE_NAMES: list[str] = [
    "gap_up", "gap_down", "inside_bar", "outside_bar", "marubozu_bull", "marubozu_bear",
]

ALL_CANDLE_NAMES: list[str] = CANVAS_FEATURE_NAMES + ADDON_CANDLE_NAMES


def _build_addons(ohlcv: pd.DataFrame) -> pd.DataFrame:
    """Build the 6 add-on candle features (vectorized, no lookahead)."""
    o = ohlcv["open"]
    h = ohlcv["high"]
    lo = ohlcv["low"]
    c = ohlcv["close"]
    eps = 1e-10

    body = (c - o).abs()
    rng = h - lo + eps

    gap_up = (o > h.shift(1)).astype(float)
    gap_down = (o < lo.shift(1)).astype(float)
    inside_bar = ((h <= h.shift(1)) & (lo >= lo.shift(1))).astype(float)
    outside_bar = ((h > h.shift(1)) & (lo < lo.shift(1))).astype(float)
    is_bull = (c > o).astype(float)
    is_bear = (c < o).astype(float)
    marubozu_bull = ((body / rng > 0.9) & (is_bull == 1)).astype(float)
    marubozu_bear = ((body / rng > 0.9) & (is_bear == 1)).astype(float)

    add = pd.DataFrame({
        "gap_up": gap_up,
        "gap_down": gap_down,
        "inside_bar": inside_bar,
        "outside_bar": outside_bar,
        "marubozu_bull": marubozu_bull,
        "marubozu_bear": marubozu_bear,
    }, index=ohlcv.index)
    return add


def build_candle_features(ohlcv: pd.DataFrame, window: int = 20) -> pd.DataFrame:
    """Compute candle features for each anchor bar i.

    Uses a sliding window of ``window + 10`` bars ending at i (inclusive).
    For i < window+10-1, returns NaN rows.

    Parameters
    ----------
    ohlcv : pd.DataFrame
        Columns [open, high, low, close, volume], lowercase, tz-aware DatetimeIndex.
    window : int
        Context window for extract_visual_features (default 20 → needs 30 bars).

    Returns
    -------
    pd.DataFrame
        Shape (len(ohlcv), len(ALL_CANDLE_NAMES)). Rows before warmup are NaN.
    """
    n = len(ohlcv)
    min_rows = window + 10
    if n < min_rows:
        return pd.DataFrame(index=ohlcv.index, columns=ALL_CANDLE_NAMES, dtype=float)

    # Prepare capitalized columns for the function
    cap_df = pd.DataFrame({
        "Open": ohlcv["open"].astype(float),
        "High": ohlcv["high"].astype(float),
        "Low": ohlcv["low"].astype(float),
        "Close": ohlcv["close"].astype(float),
        "Volume": ohlcv["volume"].astype(float),
    }, index=ohlcv.index)

    canvas_rows = []
    for i in range(n):
        if i < min_rows - 1:
            canvas_rows.append({name: np.nan for name in CANVAS_FEATURE_NAMES})
            continue
        slice_df = cap_df.iloc[i - min_rows + 1 : i + 1]
        feats = extract_visual_features(slice_df, window=window)
        # Ensure all keys present (function may return subset if data edge cases)
        row = {name: feats.get(name, np.nan) for name in CANVAS_FEATURE_NAMES}
        canvas_rows.append(row)

    canvas = pd.DataFrame(canvas_rows, index=ohlcv.index)
    add = _build_addons(ohlcv)
    out = pd.concat([canvas, add], axis=1)[ALL_CANDLE_NAMES]
    return out