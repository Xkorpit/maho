"""Bollinger Bands trading strategy."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from crypto_bot.core.models import Signal, SignalType
from crypto_bot.indicators.technical import add_bollinger_bands, add_rsi
from crypto_bot.strategies.base import BaseStrategy


class BollingerStrategy(BaseStrategy):
    """Bollinger Bands mean-reversion strategy.

    Buys when price touches/crosses below lower band (oversold).
    Sells when price touches/crosses above upper band (overbought).
    Uses RSI for confirmation.
    """

    def __init__(self, params: dict | None = None) -> None:
        defaults = {
            "bb_period": 20,
            "bb_std_dev": 2.0,
            "rsi_period": 14,
            "rsi_confirm_buy": 40,
            "rsi_confirm_sell": 60,
            "use_rsi_confirmation": True,
        }
        merged = {**defaults, **(params or {})}
        super().__init__(name="Bollinger Bands Strategy", params=merged)

    def required_candles(self) -> int:
        return max(self.params["bb_period"], self.params["rsi_period"]) + 10

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if not self.validate_data(df):
            return Signal(
                signal_type=SignalType.HOLD,
                symbol=symbol,
                strategy_name=self.name,
                confidence=0.0,
                price=float(df["close"].iloc[-1]) if len(df) > 0 else 0.0,
            )

        df = add_bollinger_bands(
            df.copy(),
            period=self.params["bb_period"],
            std_dev=self.params["bb_std_dev"],
        )
        df = add_rsi(df, period=self.params["rsi_period"])

        current = df.iloc[-1]
        price = float(current["close"])
        upper = float(current["bb_upper"])
        lower = float(current["bb_lower"])
        middle = float(current["bb_middle"])
        bb_pct = float(current["bb_pct"])
        rsi = float(current[f"rsi_{self.params['rsi_period']}"])

        signal_type = SignalType.HOLD
        confidence = 0.0

        # BUY: Price at or below lower band
        if price <= lower:
            confidence = min(1.0, (1 - bb_pct) * 0.8 + 0.3)
            rsi_ok = not self.params["use_rsi_confirmation"] or rsi < self.params["rsi_confirm_buy"]
            if rsi_ok:
                signal_type = SignalType.BUY
            else:
                confidence *= 0.5

        # SELL: Price at or above upper band
        elif price >= upper:
            confidence = min(1.0, bb_pct * 0.8 + 0.3)
            rsi_ok = (
                not self.params["use_rsi_confirmation"] or rsi > self.params["rsi_confirm_sell"]
            )
            if rsi_ok:
                signal_type = SignalType.SELL
            else:
                confidence *= 0.5

        # Near bands (within 2% of band)
        elif price < lower * 1.02:
            confidence = 0.4
            if not self.params["use_rsi_confirmation"] or rsi < self.params["rsi_confirm_buy"]:
                signal_type = SignalType.BUY

        elif price > upper * 0.98:
            confidence = 0.4
            if not self.params["use_rsi_confirmation"] or rsi > self.params["rsi_confirm_sell"]:
                signal_type = SignalType.SELL

        return Signal(
            signal_type=signal_type,
            symbol=symbol,
            strategy_name=self.name,
            confidence=confidence,
            price=price,
            timestamp=datetime.now(timezone.utc),
            metadata={
                "bb_upper": upper,
                "bb_lower": lower,
                "bb_middle": middle,
                "bb_pct": bb_pct,
                "rsi": rsi,
            },
        )
