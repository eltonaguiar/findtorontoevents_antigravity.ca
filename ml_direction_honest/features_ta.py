"""
TA / technical features — REUSE alpha_engine.technical_features.compute_technical_features.

- Calls per-anchor on windows of ~40 bars (needs 30+).
- Prefix all cols with ``ta_``.
- Also hand-write optional ADX(14), MFI(14), CMF(20) in this file.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from alpha_engine.technical_features import compute_technical_features


# Feature names from compute_technical_features (10 features) + optional 3
TA_FEATURE_NAMES: list[str] = [
    "ta_mom30", "ta_rsi30", "ta_macd_hist_norm", "ta_stoch_k30", "ta_stoch_d30",
    "ta_cci20_norm", "ta_williams_r", "ta_vol_ratio", "ta_pv_corr30", "ta_realized_vol30",
    # Optional hand-written
    "ta_adx14", "ta_mfi14", "ta_cmf20",
]


def _build_ta_from_window(
    closes: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    volumes: np.ndarray,
) -> dict:
    """Call the stdlib compute_technical_features on Python lists."""
    # The function expects lists
    feats = compute_technical_features(
        closes=closes.tolist(),
        highs=highs.tolist(),
        lows=lows.tolist(),
        volumes=volumes.tolist(),
    )
    # Prefix
    return {f"ta_{k}": v for k, v in feats.items()}


def _wilder_adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    """Wilder ADX(14) - hand-written, no lookahead."""
    # +DM, -DM, TR
    up = high.diff()
    down = -low.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)

    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)

    # Wilder smoothing
    alpha = 1.0 / period
    tr_smooth = tr.ewm(alpha=alpha, min_periods=period, adjust=False).mean()
    plus_dm_smooth = pd.Series(plus_dm, index=close.index).ewm(alpha=alpha, min_periods=period, adjust=False).mean()
    minus_dm_smooth = pd.Series(minus_dm, index=close.index).ewm(alpha=alpha, min_periods=period, adjust=False).mean()

    plus_di = 100 * plus_dm_smooth / (tr_smooth + 1e-10)
    minus_di = 100 * minus_dm_smooth / (tr_smooth + 1e-10)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di + 1e-10)
    adx = dx.ewm(alpha=alpha, min_periods=period, adjust=False).mean()
    return adx / 100.0  # normalize to ~[0,1]


def _mfi(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, period: int = 14) -> pd.Series:
    """Money Flow Index (14) - hand-written."""
    typical = (high + low + close) / 3.0
    money_flow = typical * volume
    positive_flow = money_flow.where(typical > typical.shift(1), 0.0)
    negative_flow = money_flow.where(typical < typical.shift(1), 0.0)

    pos_sum = positive_flow.rolling(period, min_periods=period).sum()
    neg_sum = negative_flow.rolling(period, min_periods=period).sum()
    mfi = 100.0 - (100.0 / (1.0 + pos_sum / (neg_sum + 1e-10)))
    return mfi / 100.0  # normalize to [0,1]


def _cmf(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, period: int = 20) -> pd.Series:
    """Chaikin Money Flow (20) - hand-written."""
    mfm = ((close - low) - (high - close)) / (high - low + 1e-10)
    mfv = mfm * volume
    cmf = mfv.rolling(period, min_periods=period).sum() / volume.rolling(period, min_periods=period).sum()
    return cmf.clip(-1, 1)  # already bounded


def build_ta_features(
    ohlcv: pd.DataFrame,
    ta_lookback: int = 40,
    include_optional: bool = True,
) -> pd.DataFrame:
    """Compute TA features for each anchor bar i.

    Uses a sliding window of ``ta_lookback`` bars ending at i (inclusive).
    For i < ta_lookback-1, returns NaN rows.
    """
    n = len(ohlcv)
    min_rows = ta_lookback
    if n < min_rows:
        return pd.DataFrame(index=ohlcv.index, columns=TA_FEATURE_NAMES, dtype=float)

    c = ohlcv["close"].values
    h = ohlcv["high"].values
    lo = ohlcv["low"].values
    v = ohlcv["volume"].values

    rows = []
    for i in range(n):
        if i < min_rows - 1:
            rows.append({name: np.nan for name in TA_FEATURE_NAMES})
            continue
        start = i - min_rows + 1
        feats = _build_ta_from_window(c[start:i+1], h[start:i+1], lo[start:i+1], v[start:i+1])
        if include_optional:
            # Optional ADX/MFI/CMF computed on the same window
            hh = pd.Series(h[start:i+1])
            ll = pd.Series(lo[start:i+1])
            cc = pd.Series(c[start:i+1])
            vv = pd.Series(v[start:i+1])
            feats["ta_adx14"] = float(_wilder_adx(hh, ll, cc).iloc[-1])
            feats["ta_mfi14"] = float(_mfi(hh, ll, cc, vv).iloc[-1])
            feats["ta_cmf20"] = float(_cmf(hh, ll, cc, vv).iloc[-1])
        rows.append({name: feats.get(name, np.nan) for name in TA_FEATURE_NAMES})

    return pd.DataFrame(rows, index=ohlcv.index)