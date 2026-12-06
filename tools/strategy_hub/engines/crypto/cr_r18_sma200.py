#!/usr/bin/env python3
"""
R18 Crypto SMA200 Overlay — stub engine.

Placeholder implementation for the R18 overlay row in the strategy hub.
This strategy goes long BTC when price > SMA200 and exits when price < SMA200.
Intended as a CANDIDATE placeholder until real evidence is gathered.

Author: eltonaguiar
Created: 2026-12-05
"""

from __future__ import annotations

import pandas as pd
from typing import Dict, Any, Optional


@dataclass
class SMA200Config:
    fast_period: int = 200
    symbol: str = "BTCUSD"
    timeframe: str = "1d"


def generate_signals(data: pd.DataFrame, config: SMA200Config = SMA200Config()) -> pd.DataFrame:
    """Generate SMA200 overlay signals.

    Logic:
    - Enter LONG when close > SMA200
    - Exit LONG (or enter SHORT) when close < SMA200
    """
    if data.empty:
        return data.copy()

    out = data.copy()
    # Calculate SMA200 on close prices
    out["sma200"] = out["close"].rolling(window=config.fast_period).mean()

    # Signal column: 1 = LONG (price above SMA), 0 = FLAT, -1 = OUT
    out["signal"] = 0
    out.loc[out["close"] > out["sma200"], "signal"] = 1
    out.loc[out["close"] < out["sma200"], "signal"] = -1

    # Add a regime column for downstream consumers
    out["regime"] = ["SMA200_LONG", "SMA200_FLAT", "SMA200_OUT"][out["signal"] + 1]

    return out


if __name__ == "__main__":
    # Minimal smoke test
    import numpy as np
    np.random.seed(42)
    dates = pd.date_range("2020-01-01", periods=100, freq="D")
    close = 20000 + np.cumsum(np.random.randn(100) * 100)
    data = pd.DataFrame({"close": close}, index=dates)
    result = generate_signals(data)
    print(f"Generated {len(result)} rows with SMA200 signals")
    print(f"Signal distribution: {result['signal'].value_counts().to_dict()}")
