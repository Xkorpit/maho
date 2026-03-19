"""Combined multi-indicator strategy using weighted voting."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from crypto_bot.core.models import Signal, SignalType
from crypto_bot.strategies.base import BaseStrategy
from crypto_bot.strategies.bollinger_strategy import BollingerStrategy
from crypto_bot.strategies.macd_strategy import MACDStrategy
from crypto_bot.strategies.rsi_strategy import RSIStrategy


class CombinedStrategy(BaseStrategy):
    """Multi-strategy voting system.

    Combines RSI, MACD, and Bollinger Bands strategies with weighted voting.
    A trade signal is only generated when multiple strategies agree.
    """

    def __init__(self, params: dict | None = None) -> None:
        defaults = {
            "rsi_weight": 0.35,
            "macd_weight": 0.35,
            "bollinger_weight": 0.30,
            "min_agreement": 0.6,  # Minimum weighted agreement to trigger signal
        }
        merged = {**defaults, **(params or {})}
        super().__init__(name="Combined Strategy", params=merged)

        self._strategies: list[tuple[BaseStrategy, float]] = [
            (RSIStrategy(), merged["rsi_weight"]),
            (MACDStrategy(), merged["macd_weight"]),
            (BollingerStrategy(), merged["bollinger_weight"]),
        ]

    def required_candles(self) -> int:
        return max(s.required_candles() for s, _ in self._strategies)

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if not self.validate_data(df):
            return Signal(
                signal_type=SignalType.HOLD,
                symbol=symbol,
                strategy_name=self.name,
                confidence=0.0,
                price=float(df["close"].iloc[-1]) if len(df) > 0 else 0.0,
            )

        price = float(df["close"].iloc[-1])
        signals: list[tuple[Signal, float]] = []

        for strategy, weight in self._strategies:
            if strategy.validate_data(df):
                sig = strategy.analyze(df.copy(), symbol)
                signals.append((sig, weight))

        if not signals:
            return Signal(
                signal_type=SignalType.HOLD,
                symbol=symbol,
                strategy_name=self.name,
                confidence=0.0,
                price=price,
            )

        # Calculate weighted votes
        buy_score = 0.0
        sell_score = 0.0
        total_weight = sum(w for _, w in signals)

        strategy_details = {}
        for sig, weight in signals:
            normalized_weight = weight / total_weight if total_weight > 0 else 0
            if sig.signal_type == SignalType.BUY:
                buy_score += normalized_weight * sig.confidence
            elif sig.signal_type == SignalType.SELL:
                sell_score += normalized_weight * sig.confidence
            strategy_details[sig.strategy_name] = {
                "signal": sig.signal_type.value,
                "confidence": sig.confidence,
                "weight": weight,
            }

        # Determine final signal
        min_agreement = self.params["min_agreement"]
        signal_type = SignalType.HOLD
        confidence = 0.0

        if buy_score > sell_score and buy_score >= min_agreement:
            signal_type = SignalType.BUY
            confidence = buy_score
        elif sell_score > buy_score and sell_score >= min_agreement:
            signal_type = SignalType.SELL
            confidence = sell_score

        return Signal(
            signal_type=signal_type,
            symbol=symbol,
            strategy_name=self.name,
            confidence=confidence,
            price=price,
            timestamp=datetime.now(timezone.utc),
            metadata={
                "buy_score": buy_score,
                "sell_score": sell_score,
                "strategies": strategy_details,
            },
        )
