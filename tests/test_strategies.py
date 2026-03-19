"""Tests for trading strategies."""

import numpy as np
import pandas as pd
from datetime import datetime, timezone, timedelta

from crypto_bot.core.models import Candle, SignalType
from crypto_bot.indicators.technical import candles_to_dataframe
from crypto_bot.strategies.bollinger_strategy import BollingerStrategy
from crypto_bot.strategies.combined_strategy import CombinedStrategy
from crypto_bot.strategies.macd_strategy import MACDStrategy
from crypto_bot.strategies.rsi_strategy import RSIStrategy


def _make_candles(n: int = 250, base_price: float = 100.0) -> list[Candle]:
    """Generate enough candles for all strategies."""
    np.random.seed(42)
    candles = []
    price = base_price
    for i in range(n):
        change = np.random.normal(0, 1.5)
        price = max(10.0, price + change)
        o = price
        h = price * (1 + abs(np.random.normal(0, 0.005)))
        l = price * (1 - abs(np.random.normal(0, 0.005)))
        c = price + np.random.normal(0, 0.3)
        candles.append(Candle(
            timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i),
            open=o, high=h, low=l, close=max(l, c), volume=float(np.random.randint(100, 10000)),
        ))
    return candles


def _make_df(n: int = 250) -> pd.DataFrame:
    return candles_to_dataframe(_make_candles(n))


class TestRSIStrategy:
    def test_signal_returned(self):
        strategy = RSIStrategy()
        df = _make_df(100)
        signal = strategy.analyze(df, "BTC/USDT")
        assert signal.symbol == "BTC/USDT"
        assert signal.strategy_name == "RSI Strategy"
        assert signal.signal_type in (SignalType.BUY, SignalType.SELL, SignalType.HOLD)

    def test_required_candles(self):
        strategy = RSIStrategy()
        assert strategy.required_candles() >= 50

    def test_insufficient_data(self):
        strategy = RSIStrategy()
        df = _make_df(5)
        signal = strategy.analyze(df, "BTC/USDT")
        assert signal.signal_type == SignalType.HOLD
        assert signal.confidence == 0.0


class TestMACDStrategy:
    def test_signal_returned(self):
        strategy = MACDStrategy()
        df = _make_df(250)
        signal = strategy.analyze(df, "ETH/USDT")
        assert signal.symbol == "ETH/USDT"
        assert signal.strategy_name == "MACD Strategy"

    def test_required_candles(self):
        strategy = MACDStrategy()
        assert strategy.required_candles() >= 200

    def test_insufficient_data(self):
        strategy = MACDStrategy()
        df = _make_df(10)
        signal = strategy.analyze(df, "ETH/USDT")
        assert signal.signal_type == SignalType.HOLD


class TestBollingerStrategy:
    def test_signal_returned(self):
        strategy = BollingerStrategy()
        df = _make_df(100)
        signal = strategy.analyze(df, "BTC/USDT")
        assert signal.symbol == "BTC/USDT"
        assert signal.strategy_name == "Bollinger Bands Strategy"

    def test_required_candles(self):
        strategy = BollingerStrategy()
        assert strategy.required_candles() >= 20

    def test_insufficient_data(self):
        strategy = BollingerStrategy()
        df = _make_df(5)
        signal = strategy.analyze(df, "BTC/USDT")
        assert signal.signal_type == SignalType.HOLD


class TestCombinedStrategy:
    def test_signal_returned(self):
        strategy = CombinedStrategy()
        df = _make_df(250)
        signal = strategy.analyze(df, "BTC/USDT")
        assert signal.symbol == "BTC/USDT"
        assert signal.strategy_name == "Combined Strategy"

    def test_metadata_has_scores(self):
        strategy = CombinedStrategy()
        df = _make_df(250)
        signal = strategy.analyze(df, "BTC/USDT")
        assert "buy_score" in signal.metadata
        assert "sell_score" in signal.metadata

    def test_required_candles(self):
        strategy = CombinedStrategy()
        assert strategy.required_candles() >= 200
