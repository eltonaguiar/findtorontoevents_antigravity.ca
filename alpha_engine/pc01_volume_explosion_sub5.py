"""
PC-01: Volume Explosion Sub-$5
Penny strategy: price < $5, volume > 10x 20d avg, close in top third of range -> long to next close
"""
from __future__ import annotations

import pandas as pd
from typing import Dict, Any, Optional

from dataclasses import dataclass, field, asdict

from enum import Enum, auto

from alpha_engine.penny_stock_strategy_harness import (
    BaseStrategy,
    SignalDirection,
    StrategyType,
    IndicatorMixin,
    OHLCV,
    Signal,
    RiskManager,
)


class PC01VolumeExplosionSub5Strategy(BaseStrategy, IndicatorMixin):
    """
    PC-01: Volume Explosion Sub-$5
    
    Rule: Price < $5, volume > 10x 20d avg, close in top third of range -> long to next close
    
    From registry: "Price < $5, volume > 10x 20d avg, close in top third of range -\u003e long to next close"
    - asset_class: PENNY
    - hold: 1d
    - required_n: 150
    - cost_bps_rt: 30
    """
    
    def __init__(self) -> None:
        super().__init__(
            name="pc01_vol_explosion_sub5",
            strategy_type=StrategyType.VOLUME_SPIKE,  # Reusing existing type; could add new one
            params={},
        )
        self.rv_threshold = 10.0  # 10x average volume
        
    def generate_signal(
        self, ticker: str, df: pd.DataFrame, context: Dict[str, Any]
    ) -> Optional[Signal]:
        """
        Generate signal when:
        1. Price < $5 (verified from context or data)
        2. Current volume > 10x 20-day average volume
        3. Close is in top third of recent price range
        
        If all conditions met, generate LONG signal for next close.
        """
        if len(df) < 30:
            return None
        
        current_price = df["close"].iloc[-1]
        current_volume = df["volume"].iloc[-1]
        
        # Filter: price must be < $5
        if current_price >= 5.0:
            return None
        
        # Calculate 20-day average volume
        avg_vol_20 = df["volume"].rolling(20).mean().iloc[-1]
        if pd.isna(avg_vol_20) or avg_vol_20 == 0:
            return None
        
        # Condition 2: volume > 10x 20d avg
        rv = current_volume / avg_vol_20
        if rv <= self.rv_threshold:
            return None
        
        # Condition 3: close in top third of range (lookback ~20 days)
        recent_high = df["high"].rolling(20).max().iloc[-1]
        recent_low = df["low"].rolling(20).min().iloc[-1]
        
        if recent_high == recent_low:
            return None
        
        # Position within range: (close - low) / (high - low)
        range_pct = (current_price - recent_low) / (recent_high - recent_low)
        
        # Close must be in top third of range (> 2/3 = ~0.67)
        if range_pct <= 2/3:
            return None
        
        # All conditions met - generate LONG signal
        risk = RiskManager()
        stop = risk.compute_stop(current_price, SignalDirection.LONG)
        tp = risk.compute_take_profit(current_price, SignalDirection.LONG, ratio=2.0)
        
        return Signal(
            ticker=ticker,
            direction=SignalDirection.LONG,
            strategy_name=self.name,
            strategy_type=self.strategy_type,
            timestamp=df.index[-1],
            entry_price=current_price,
            stop_loss=stop,
            take_profit=tp,
            confidence=min(rv / 20.0, 1.0),  # Higher RV = higher confidence
            time_of_day=self._get_time_of_day(df.index[-1]),
            metadata={
                "rv": rv,
                "range_pct": range_pct,
                "recent_high": recent_high,
                "recent_low": recent_low,
                "strategy_pc": "PC-01",
            },
        )


# Register the strategy class for dynamic loading
STRATEGY_REGISTRY = {
    "pc01_vol_explosion_sub5": PC01VolumeExplosionSub5Strategy,
}
