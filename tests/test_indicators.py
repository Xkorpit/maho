"""Tests for technical indicators."""

import numpy as np
import pandas as pd
from datetime import datetime, timezone, timedelta

from crypto_bot.core.models import Candle
from crypto_bot.indicators.technical import (
    add_all_indicators,
    add_bollinger_bands,
    add_ema,
    add_macd,
    add_rsi,
    add_sma,
    candles_to_dataframe,
    calculate_trend_strength,
)


def _make_candles(n: int = 100, base_price: float = 100.0) -> list[Candle]:
    """Generate synthetic candle data."""
    candles = []
    price = base_price
    for i in range(n):
        change = np.random.normal(0, 2)
        price = max(1.0, price + change)
        candles.append(Candle(
            timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i),
            open=price,
            high=price * 1.01,
            low=price * 0.99,
            close=price + np.random.normal(0, 0.5),
            volume=float(np.random.randint(100, 10000)),
        ))
    return candles


def _make_df(n: int = 100) -> pd.DataFrame:
    return candles_to_dataframe(_make_candles(n))


class TestCandlesToDataframe:
    def test_empty_candles(self):
        df = candles_to_dataframe([])
        assert len(df) == 0

    def test_correct_columns(self):
        df = _make_df(10)
        assert "open" in df.columns
        assert "close" in df.columns
        assert "volume" in df.columns

    def test_correct_length(self):
        df = _make_df(50)
        assert len(df) == 50


class TestRSI:
    def test_rsi_added(self):
        df = _make_df(50)
        df = add_rsi(df, period=14)
        assert "rsi_14" in df.columns

    def test_rsi_range(self):
        df = _make_df(100)
        df = add_rsi(df, period=14)
        valid = df["rsi_14"].dropna()
        assert all(0 <= v <= 100 for v in valid)


class TestMACD:
    def test_macd_columns(self):
        df = _make_df(50)
        df = add_macd(df)
        assert "macd" in df.columns
        assert "macd_signal" in df.columns
        assert "macd_histogram" in df.columns


class TestBollingerBands:
    def test_bb_columns(self):
        df = _make_df(50)
        df = add_bollinger_bands(df)
        assert "bb_upper" in df.columns
        assert "bb_lower" in df.columns
        assert "bb_middle" in df.columns

    def test_bb_upper_above_lower(self):
        df = _make_df(100)
        df = add_bollinger_bands(df)
        valid = df.dropna()
        assert all(valid["bb_upper"] >= valid["bb_lower"])


class TestMovingAverages:
    def test_ema(self):
        df = _make_df(50)
        df = add_ema(df, period=20)
        assert "ema_20" in df.columns

    def test_sma(self):
        df = _make_df(50)
        df = add_sma(df, period=20)
        assert "sma_20" in df.columns


class TestAllIndicators:
    def test_add_all(self):
        df = _make_df(200)
        df = add_all_indicators(df)
        assert "rsi_14" in df.columns
        assert "macd" in df.columns
        assert "bb_upper" in df.columns
        assert "ema_9" in df.columns

    def test_insufficient_data(self):
        df = _make_df(10)
        result = add_all_indicators(df)
        # Should return unchanged df
        assert "rsi_14" not in result.columns


class TestTrendStrength:
    def test_trend_strength_range(self):
        df = _make_df(50)
        strength = calculate_trend_strength(df)
        assert -1.0 <= strength <= 1.0

    def test_insufficient_data(self):
        df = _make_df(5)
        strength = calculate_trend_strength(df, period=20)
        assert strength == 0.0
