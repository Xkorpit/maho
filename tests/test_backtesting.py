"""Tests for backtesting engine."""

import numpy as np
from datetime import datetime, timezone, timedelta

from crypto_bot.backtesting.engine import BacktestEngine, BacktestResult
from crypto_bot.core.models import Candle
from crypto_bot.strategies.rsi_strategy import RSIStrategy


def _make_trending_candles(n: int = 200, direction: str = "up") -> list[Candle]:
    """Generate trending candle data."""
    np.random.seed(42)
    candles = []
    price = 100.0
    for i in range(n):
        if direction == "up":
            trend = 0.3
        elif direction == "down":
            trend = -0.3
        else:
            trend = 0.0
        change = trend + np.random.normal(0, 1)
        price = max(10.0, price + change)
        candles.append(Candle(
            timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i),
            open=price,
            high=price * 1.01,
            low=price * 0.99,
            close=max(price * 0.99, price + np.random.normal(0, 0.3)),
            volume=float(np.random.randint(100, 10000)),
        ))
    return candles


class TestBacktestEngine:
    def test_basic_backtest(self):
        engine = BacktestEngine(initial_balance=10000.0)
        strategy = RSIStrategy()
        candles = _make_trending_candles(200)
        result = engine.run(strategy, candles, symbol="BTC/USDT", timeframe="1h")

        assert isinstance(result, BacktestResult)
        assert result.initial_balance == 10000.0
        assert result.strategy_name == "RSI Strategy"
        assert result.symbol == "BTC/USDT"

    def test_insufficient_data(self):
        engine = BacktestEngine()
        strategy = RSIStrategy()
        candles = _make_trending_candles(10)
        result = engine.run(strategy, candles)

        assert result.total_trades == 0
        assert result.final_balance == result.initial_balance

    def test_equity_curve_generated(self):
        engine = BacktestEngine()
        strategy = RSIStrategy()
        candles = _make_trending_candles(200)
        result = engine.run(strategy, candles)

        assert len(result.equity_curve) > 0

    def test_win_rate_range(self):
        engine = BacktestEngine()
        strategy = RSIStrategy()
        candles = _make_trending_candles(200)
        result = engine.run(strategy, candles)

        assert 0 <= result.win_rate <= 100

    def test_summary_string(self):
        engine = BacktestEngine()
        strategy = RSIStrategy()
        candles = _make_trending_candles(200)
        result = engine.run(strategy, candles)
        summary = result.summary()

        assert "BACKTEST RESULTS" in summary
        assert "RSI Strategy" in summary


class TestBacktestWithDifferentParams:
    def test_different_commission(self):
        engine_low = BacktestEngine(commission_pct=0.01)
        engine_high = BacktestEngine(commission_pct=1.0)
        strategy = RSIStrategy()
        candles = _make_trending_candles(200)

        result_low = engine_low.run(strategy, candles)
        result_high = engine_high.run(strategy, candles)

        # Higher commission should result in lower final balance (if trades occurred)
        if result_low.total_trades > 0 and result_high.total_trades > 0:
            assert result_low.final_balance >= result_high.final_balance

    def test_different_stake(self):
        engine = BacktestEngine(stake_pct=5.0)
        strategy = RSIStrategy()
        candles = _make_trending_candles(200)
        result = engine.run(strategy, candles)

        assert isinstance(result, BacktestResult)
