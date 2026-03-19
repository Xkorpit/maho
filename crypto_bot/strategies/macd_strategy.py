"""MACD-based trading strategy."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from crypto_bot.core.models import Signal, SignalType
from crypto_bot.indicators.technical import add_ema, add_macd
from crypto_bot.strategies.base import BaseStrategy


class MACDStrategy(BaseStrategy):
    """MACD crossover strategy with EMA trend confirmation.

    Buys on bullish MACD crossover (MACD crosses above signal line).
    Sells on bearish MACD crossover (MACD crosses below signal line).
    Uses EMA as trend filter.
    """

    def __init__(self, params: dict | None = None) -> None:
        defaults = {
            "macd_fast": 12,
            "macd_slow": 26,
            "macd_signal": 9,
            "ema_period": 200,
            "use_trend_filter": True,
            "histogram_threshold": 0.0,
        }
        merged = {**defaults, **(params or {})}
        super().__init__(name="MACD Strategy", params=merged)

    def required_candles(self) -> int:
        return max(self.params["macd_slow"], self.params["ema_period"]) + 10

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if not self.validate_data(df):
            return Signal(
                signal_type=SignalType.HOLD,
                symbol=symbol,
                strategy_name=self.name,
                confidence=0.0,
                price=float(df["close"].iloc[-1]) if len(df) > 0 else 0.0,
            )

        df = add_macd(
            df.copy(),
            fast=self.params["macd_fast"],
            slow=self.params["macd_slow"],
            signal=self.params["macd_signal"],
        )
        df = add_ema(df, period=self.params["ema_period"])

        current = df.iloc[-1]
        prev = df.iloc[-2]
        price = float(current["close"])
        macd = float(current["macd"])
        macd_signal = float(current["macd_signal"])
        macd_hist = float(current["macd_histogram"])
        prev_macd = float(prev["macd"])
        prev_signal = float(prev["macd_signal"])
        ema = float(current[f"ema_{self.params['ema_period']}"])

        signal_type = SignalType.HOLD
        confidence = 0.0

        # Bullish crossover: MACD crosses above signal
        if prev_macd <= prev_signal and macd > macd_signal:
            if not self.params["use_trend_filter"] or price > ema:
                confidence = min(1.0, abs(macd_hist) / price * 1000 + 0.5)
                signal_type = SignalType.BUY

        # Bearish crossover: MACD crosses below signal
        elif prev_macd >= prev_signal and macd < macd_signal:
            confidence = min(1.0, abs(macd_hist) / price * 1000 + 0.5)
            signal_type = SignalType.SELL

        # Strong momentum confirmation
        if signal_type == SignalType.BUY and macd_hist > 0:
            confidence = min(1.0, confidence + 0.1)
        elif signal_type == SignalType.SELL and macd_hist < 0:
            confidence = min(1.0, confidence + 0.1)

        return Signal(
            signal_type=signal_type,
            symbol=symbol,
            strategy_name=self.name,
            confidence=confidence,
            price=price,
            timestamp=datetime.now(timezone.utc),
            metadata={
                "macd": macd,
                "macd_signal": macd_signal,
                "macd_histogram": macd_hist,
                "ema": ema,
            },
        )
