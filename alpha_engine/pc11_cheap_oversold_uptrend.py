"""
PC-11: Cheap Oversold Uptrend Sub-$5
Penny strategy: price < $5, above 50d MA, RSI(14) < 40 -> long 5d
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
    StatisticalValidator,


)


class PC11CheapOversoldUptrendStrategy(BaseStrategy, IndicatorMixin):
    """
    PC-11: Cheap Oversold Uptrend Sub-$5
    
    Rule: Price < $5, above 50d MA, RSI(14) < 40 -> long 5d
    
    From registry: "Price < $5, above 50d MA, RSI(14) < 40 -\u003e long 5d"
    - asset_class: PENNY
    - hold: 5d
    - required_n: 100
    - cost_bps_rt: 30
    """
    
    def __init__(self) -> None:
        super().__init__(
            name="pc11_cheap_oversold_uptrend",
            strategy_type=StrategyType.MEAN_REVERSION,  # Reusing existing type; could add new one
            params={},
        )
        
    def generate_signal(
        self, ticker: str, df: pd.DataFrame, context: Dict[str, Any]
    ) -> Optional[Signal]:
        """
        Generate signal when:
        1. Price < $5 (verified from data)
        2. Close above 50-day moving average
        3. RSI(14) < 40 (oversold condition)
        
        If all conditions met, generate LONG signal with 5-day hold.
        """
        if len(df) < 60:
            return None
        
        current_price = df["close"].iloc[-1]
        
        # Filter: price must be < $5
        if current_price >= 5.0:
            return None
        
        # Condition 1: Close above 50-day moving average
        sma_50 = df["close"].rolling(50).mean().iloc[-1]
        if pd.isna(sma_50):
            return None
        
        if current_price <= sma_50:
            return None
        
        # Condition 2: RSI(14) < 40 (oversold)
        rsi = self.rsi(df["close"], 14)
        current_rsi = rsi.iloc[-1]
        
        if pd.isna(current_rsi) or current_rsi >= 40:
            return None
        
        # All conditions met - generate LONG signal
        # 5-day hold - use time-based exit
        risk = RiskManager()
        stop = risk.compute_stop(current_price, SignalDirection.LONG)
        tp = risk.compute_take_profit(current_price, SignalDirection.LONG, ratio=2.0)
        
        # Calculate position size based on typical penny stock risk
        max_position_pct = 0.02  # 2% max
        
        return Signal(
            ticker=ticker,
            direction=SignalDirection.LONG,
            strategy_name=self.name,
            strategy_type=self.strategy_type,
            timestamp=df.index[-1],
            entry_price=current_price,
            stop_loss=stop,
            take_profit=tp,
            confidence=min((40 - current_rsi) / 40.0, 1.0),  # More oversold = higher confidence
            time_of_day=self._get_time_of_day(df.index[-1]),
            metadata={
                "rsi": current_rsi,
                "sma_50": sma_50,
                "distance_above_sma": (current_price - sma_50) / sma_50,
                "strategy_pc": "PC-11",
                "hold_days": 5,
            },
        )


# Register the strategy class for dynamic loading
STRATEGY_REGISTRY = {
    "pc11_cheap_oversold_uptrend": PC11CheapOversoldUptrendStrategy,
}
