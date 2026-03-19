"""Base strategy interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from crypto_bot.core.models import Signal


class BaseStrategy(ABC):
    """Abstract base class for all trading strategies."""

    def __init__(self, name: str, params: dict | None = None) -> None:
        self.name = name
        self.params = params or {}

    @abstractmethod
    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        """Analyze market data and produce a signal.

        Args:
            df: DataFrame with OHLCV data and indicators.
            symbol: Trading symbol (e.g. 'BTC/USDT').

        Returns:
            Signal with buy/sell/hold recommendation.
        """

    @abstractmethod
    def required_candles(self) -> int:
        """Minimum number of candles needed for analysis."""

    def validate_data(self, df: pd.DataFrame) -> bool:
        """Check if DataFrame has enough data."""
        return len(df) >= self.required_candles()
