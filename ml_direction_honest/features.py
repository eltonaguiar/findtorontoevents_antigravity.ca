"""
Feature orchestrator — combines engine.build_features + candles + TA + momentum + regime.

Produces the ~95-100 column matrix with versioned feature list.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from crypto_ml_edge.features.engine import build_features as engine_build_features
from crypto_ml_edge.config import FRAC_DIFF_D, FRAC_DIFF_THRESHOLD

from ml_direction_honest.features_candles import build_candle_features, ALL_CANDLE_NAMES
from ml_direction_honest.features_ta import build_ta_features, TA_FEATURE_NAMES
from ml_direction_honest.features_momentum import build_momentum_features, MOMENTUM_FEATURE_NAMES

logger = logging.getLogger(__name__)


# Versioned feature list (train == inference contract)
FEATURE_VERSION = "1.0"
FEATURE_NAMES: list[str] = []


def _build_regime_features(
    ohlcv: pd.DataFrame,
    funding_df: Optional[pd.DataFrame],
    btc_close: Optional[pd.Series] = None,
) -> pd.DataFrame:
    """Build regime/context features (realized-vol pct, ATR pct, time cyclical, funding, BTC-dom proxy)."""
    c = ohlcv["close"]
    h = ohlcv["high"]
    lo = ohlcv["low"]
    v = ohlcv["volume"]
    idx = ohlcv.index

    # Realized-vol percentile (reuse logic from engine.py)
    log_ret = np.log(c / c.shift(1))
    rv = log_ret.rolling(20, min_periods=20).std()
    vol_pct_90 = rv.rolling(90, min_periods=90).apply(
        lambda x: float(pd.Series(x).rank(pct=True).iloc[-1]), raw=False
    )

    # ATR percentile
    from ml_direction_honest.labels import compute_atr_abs
    atr_abs = compute_atr_abs(h, lo, c, 14)
    atr_pct = atr_abs / (c + 1e-10)
    atr_pct_rank = atr_pct.rolling(252, min_periods=252).apply(
        lambda x: float(pd.Series(x).rank(pct=True).iloc[-1]), raw=False
    )

    # Funding features (from engine._merge_funding pattern)
    if funding_df is not None:
        fr = funding_df["funding_rate"] if isinstance(funding_df, pd.DataFrame) else funding_df
        fr_aligned = fr.reindex(idx.union(fr.index)).sort_index().ffill().reindex(idx)
        funding_rate = fr_aligned
        fr_mean = funding_rate.rolling(20, min_periods=20).mean()
        fr_std = funding_rate.rolling(20, min_periods=20).std()
        funding_zscore = (funding_rate - fr_mean) / (fr_std + 1e-10)
        funding_momentum = funding_rate.diff(3)
    else:
        funding_rate = pd.Series(0.0, index=idx)
        funding_zscore = pd.Series(0.0, index=idx)
        funding_momentum = pd.Series(0.0, index=idx)

    # BTC dominance proxy (if btc_close provided)
    if btc_close is not None and btc_close.index.equals(idx):
        btc_dom_proxy = btc_close / c.replace(0, np.nan)
        btc_dom_proxy = btc_dom_proxy.rolling(20, min_periods=20).mean()  # smooth
    else:
        btc_dom_proxy = pd.Series(0.0, index=idx)

    # VIX / Fear-Greed: MISSING - all zero + logged
    vix_proxy = pd.Series(0.0, index=idx)
    fg_proxy = pd.Series(0.0, index=idx)

    out = pd.DataFrame({
        "vol_pct_90": vol_pct_90,
        "atr_pct_rank": atr_pct_rank,
        "funding_rate": funding_rate,
        "funding_zscore": funding_zscore,
        "funding_momentum": funding_momentum,
        "btc_dom_proxy": btc_dom_proxy,
        "vix_proxy": vix_proxy,
        "fear_greed_proxy": fg_proxy,
    }, index=idx)

    return out


def build_all_features(
    ohlcv: pd.DataFrame,
    funding_df: Optional[pd.DataFrame] = None,
    btc_close: Optional[pd.Series] = None,
) -> pd.DataFrame:
    """Orchestrator: engine + candles + TA + momentum + regime.

    Parameters
    ----------
    ohlcv : pd.DataFrame
        Columns [open, high, low, close, volume], tz-aware DatetimeIndex.
    funding_df : pd.DataFrame, optional
        Funding rates with DatetimeIndex and 'funding_rate' column.
    btc_close : pd.Series, optional
        BTC close prices aligned to same index (for BTC-dom proxy).

    Returns
    -------
    pd.DataFrame
        Feature matrix with versioned column order. Rows before warmup are NaN.
    """
    # 1. Engine features (includes fracdiff, momentum, vol, S/R, RSI, BB, OBV, OI)
    engine_feat = engine_build_features(ohlcv, funding_df=funding_df, timeframe="4h")
    engine_names = list(engine_feat.columns)

    # 2. Candle pattern features
    candle_feat = build_candle_features(ohlcv, window=20)

    # 3. TA features
    ta_feat = build_ta_features(ohlcv, ta_lookback=40, include_optional=True)

    # 4. Momentum add-ons (needs rsi_14 from engine)
    rsi_14 = engine_feat["rsi_14"] if "rsi_14" in engine_feat.columns else None
    momentum_feat = build_momentum_features(ohlcv, rsi_14=rsi_14)

    # 5. Regime features
    regime_feat = _build_regime_features(ohlcv, funding_df, btc_close)

    # Concatenate all
    all_blocks = [engine_feat, candle_feat, ta_feat, momentum_feat, regime_feat]
    X = pd.concat(all_blocks, axis=1)

    # De-duplicate column labels. The engine block already emits rsi_14 and the
    # funding_* trio, and the momentum/regime blocks emit them again; duplicate
    # labels make XGBoost raise ("DataFrame object has no attribute dtype") and
    # would silently duplicate features in the logistic path too. Keep the first
    # occurrence (engine version) so train == inference stays deterministic.
    if X.columns.duplicated().any():
        dups = sorted(set(X.columns[X.columns.duplicated()]))
        logger.info("Dropping %d duplicate feature columns: %s", len(dups), dups)
        X = X.loc[:, ~X.columns.duplicated()]

    # Lock feature list order
    global FEATURE_NAMES
    FEATURE_NAMES = list(X.columns)
    logger.info("Built feature matrix: %d cols (engine=%d, candle=%d, ta=%d, momentum=%d, regime=%d)",
                len(FEATURE_NAMES), len(engine_names), len(candle_feat.columns),
                len(ta_feat.columns), len(momentum_feat.columns), len(regime_feat.columns))

    return X


def save_feature_list(path: Path) -> None:
    """Persist feature names + version for inference contract."""
    payload = {"version": FEATURE_VERSION, "features": FEATURE_NAMES}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)


def load_feature_list(path: Path) -> list[str]:
    with open(path) as f:
        return json.load(f)["features"]