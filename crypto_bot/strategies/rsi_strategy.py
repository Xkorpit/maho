"""RSI-based trading strategy."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from crypto_bot.core.models import Signal, SignalType
from crypto_bot.indicators.technical import add_rsi, add_sma
from crypto_bot.strategies.base import BaseStrategy


class RSIStrategy(BaseStrategy):
    """RSI strategy with trend filter.

    Buys when RSI is oversold and price is above SMA trend filter.
    Sells when RSI is overbought or price drops below SMA.
    """

    def __init__(self, params: dict | None = None) -> None:
        defaults = {
            "rsi_period": 14,
            "rsi_oversold": 30,
            "rsi_overbought": 70,
            "sma_period": 50,
            "use_trend_filter": True,
        }
        merged = {**defaults, **(params or {})}
        super().__init__(name="RSI Strategy", params=merged)

    def required_candles(self) -> int:
        return max(self.params["rsi_period"], self.params["sma_period"]) + 10

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if not self.validate_data(df):
            return Signal(
                signal_type=SignalType.HOLD,
                symbol=symbol,
                strategy_name=self.name,
                confidence=0.0,
                price=float(df["close"].iloc[-1]) if len(df) > 0 else 0.0,
            )

        df = add_rsi(df.copy(), period=self.params["rsi_period"])
        df = add_sma(df.copy(), period=self.params["sma_period"])

        current = df.iloc[-1]
        prev = df.iloc[-2]
        price = float(current["close"])
        rsi = float(current[f"rsi_{self.params['rsi_period']}"])
        prev_rsi = float(prev[f"rsi_{self.params['rsi_period']}"])
        sma = float(current[f"sma_{self.params['sma_period']}"])

        signal_type = SignalType.HOLD
        confidence = 0.0

        # BUY: RSI crosses above oversold + optional trend filter
        if rsi < self.params["rsi_oversold"]:
            if not self.params["use_trend_filter"] or price > sma:
                # Deeper oversold = higher confidence
                confidence = min(1.0, (self.params["rsi_oversold"] - rsi) / 30 + 0.5)
                signal_type = SignalType.BUY
        elif prev_rsi < self.params["rsi_oversold"] and rsi >= self.params["rsi_oversold"]:
            # RSI just crossed above oversold
            if not self.params["use_trend_filter"] or price > sma:
                confidence = 0.65
                signal_type = SignalType.BUY

        # SELL: RSI is overbought
        if rsi > self.params["rsi_overbought"]:
            confidence = min(1.0, (rsi - self.params["rsi_overbought"]) / 30 + 0.5)
            signal_type = SignalType.SELL
        elif prev_rsi > self.params["rsi_overbought"] and rsi <= self.params["rsi_overbought"]:
            confidence = 0.65
            signal_type = SignalType.SELL

        # Trend filter: sell if below SMA
        if self.params["use_trend_filter"] and price < sma * 0.98:
            if signal_type != SignalType.SELL:
                signal_type = SignalType.SELL
                confidence = 0.55

        return Signal(
            signal_type=signal_type,
            symbol=symbol,
            strategy_name=self.name,
            confidence=confidence,
            price=price,
            timestamp=datetime.now(timezone.utc),
            metadata={"rsi": rsi, "sma": sma, "prev_rsi": prev_rsi},
        )
