"""Technical analysis indicators implemented with pandas and numpy (no external ta lib)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from crypto_bot.core.models import Candle


def candles_to_dataframe(candles: list[Candle]) -> pd.DataFrame:
    """Convert candle list to pandas DataFrame."""
    if not candles:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])

    data = {
        "timestamp": [c.timestamp for c in candles],
        "open": [c.open for c in candles],
        "high": [c.high for c in candles],
        "low": [c.low for c in candles],
        "close": [c.close for c in candles],
        "volume": [c.volume for c in candles],
    }
    df = pd.DataFrame(data)
    df.set_index("timestamp", inplace=True)
    df = df.astype(float)
    return df


def _ewm(series: pd.Series, span: int) -> pd.Series:
    """Exponential weighted moving average."""
    return series.ewm(span=span, adjust=False).mean()


def add_rsi(df: pd.DataFrame, period: int = 14, column: str = "close") -> pd.DataFrame:
    """Add RSI (Relative Strength Index)."""
    delta = df[column].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(alpha=1 / period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    df[f"rsi_{period}"] = 100 - (100 / (1 + rs))
    return df


def add_macd(
    df: pd.DataFrame,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
    column: str = "close",
) -> pd.DataFrame:
    """Add MACD (Moving Average Convergence Divergence)."""
    ema_fast = _ewm(df[column], fast)
    ema_slow = _ewm(df[column], slow)
    df["macd"] = ema_fast - ema_slow
    df["macd_signal"] = _ewm(df["macd"], signal)
    df["macd_histogram"] = df["macd"] - df["macd_signal"]
    return df


def add_bollinger_bands(
    df: pd.DataFrame, period: int = 20, std_dev: float = 2.0, column: str = "close"
) -> pd.DataFrame:
    """Add Bollinger Bands."""
    sma = df[column].rolling(window=period).mean()
    std = df[column].rolling(window=period).std()

    df["bb_upper"] = sma + std_dev * std
    df["bb_middle"] = sma
    df["bb_lower"] = sma - std_dev * std
    df["bb_width"] = (df["bb_upper"] - df["bb_lower"]) / df["bb_middle"]
    df["bb_pct"] = (df[column] - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"])
    return df


def add_ema(df: pd.DataFrame, period: int = 20, column: str = "close") -> pd.DataFrame:
    """Add Exponential Moving Average."""
    df[f"ema_{period}"] = _ewm(df[column], period)
    return df


def add_sma(df: pd.DataFrame, period: int = 20, column: str = "close") -> pd.DataFrame:
    """Add Simple Moving Average."""
    df[f"sma_{period}"] = df[column].rolling(window=period).mean()
    return df


def add_atr(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Add Average True Range."""
    high_low = df["high"] - df["low"]
    high_close = (df["high"] - df["close"].shift(1)).abs()
    low_close = (df["low"] - df["close"].shift(1)).abs()

    true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    df[f"atr_{period}"] = true_range.rolling(window=period).mean()
    return df


def add_stochastic(
    df: pd.DataFrame, k_period: int = 14, d_period: int = 3
) -> pd.DataFrame:
    """Add Stochastic Oscillator."""
    lowest_low = df["low"].rolling(window=k_period).min()
    highest_high = df["high"].rolling(window=k_period).max()

    denom = highest_high - lowest_low
    df["stoch_k"] = 100 * (df["close"] - lowest_low) / denom.replace(0, np.nan)
    df["stoch_d"] = df["stoch_k"].rolling(window=d_period).mean()
    return df


def add_adx(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Add Average Directional Index."""
    plus_dm = df["high"].diff()
    minus_dm = -df["low"].diff()

    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

    # ATR for normalization
    high_low = df["high"] - df["low"]
    high_close = (df["high"] - df["close"].shift(1)).abs()
    low_close = (df["low"] - df["close"].shift(1)).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)

    atr = tr.ewm(alpha=1 / period, min_periods=period).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / period, min_periods=period).mean() / atr.replace(0, np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1 / period, min_periods=period).mean() / atr.replace(0, np.nan)

    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    df[f"adx_{period}"] = dx.ewm(alpha=1 / period, min_periods=period).mean()
    df["di_plus"] = plus_di
    df["di_minus"] = minus_di
    return df


def add_volume_profile(df: pd.DataFrame, period: int = 20) -> pd.DataFrame:
    """Add volume-based indicators."""
    df["volume_sma"] = df["volume"].rolling(window=period).mean()
    df["volume_ratio"] = df["volume"] / df["volume_sma"].replace(0, np.nan)

    # On-Balance Volume
    direction = np.sign(df["close"].diff())
    df["obv"] = (df["volume"] * direction).cumsum()
    return df


def add_ichimoku(df: pd.DataFrame) -> pd.DataFrame:
    """Add Ichimoku Cloud indicators."""
    high_9 = df["high"].rolling(window=9).max()
    low_9 = df["low"].rolling(window=9).min()
    high_26 = df["high"].rolling(window=26).max()
    low_26 = df["low"].rolling(window=26).min()
    high_52 = df["high"].rolling(window=52).max()
    low_52 = df["low"].rolling(window=52).min()

    df["ichimoku_conv"] = (high_9 + low_9) / 2
    df["ichimoku_base"] = (high_26 + low_26) / 2
    df["ichimoku_a"] = (df["ichimoku_conv"] + df["ichimoku_base"]) / 2
    df["ichimoku_b"] = (high_52 + low_52) / 2
    return df


def add_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Add all available indicators to the DataFrame."""
    if len(df) < 52:
        return df

    df = add_rsi(df)
    df = add_macd(df)
    df = add_bollinger_bands(df)
    df = add_ema(df, period=9)
    df = add_ema(df, period=21)
    df = add_ema(df, period=50)
    df = add_sma(df, period=20)
    df = add_sma(df, period=50)
    df = add_sma(df, period=200)
    df = add_atr(df)
    df = add_stochastic(df)
    df = add_adx(df)
    df = add_volume_profile(df)
    df = add_ichimoku(df)

    return df


def detect_support_resistance(
    df: pd.DataFrame, window: int = 20, num_levels: int = 5
) -> tuple[list[float], list[float]]:
    """Detect support and resistance levels using pivot points."""
    if len(df) < window * 2:
        return [], []

    highs = df["high"].values
    lows = df["low"].values

    resistance_levels: list[float] = []
    support_levels: list[float] = []

    for i in range(window, len(df) - window):
        if highs[i] == max(highs[i - window : i + window + 1]):
            resistance_levels.append(float(highs[i]))
        if lows[i] == min(lows[i - window : i + window + 1]):
            support_levels.append(float(lows[i]))

    resistance_levels = _cluster_levels(resistance_levels, num_levels)
    support_levels = _cluster_levels(support_levels, num_levels)

    return support_levels, resistance_levels


def _cluster_levels(levels: list[float], num_clusters: int) -> list[float]:
    """Cluster nearby price levels together."""
    if not levels:
        return []

    sorted_levels = sorted(levels)
    if len(sorted_levels) <= num_clusters:
        return sorted_levels

    bucket_size = len(sorted_levels) // num_clusters
    clustered = []
    for i in range(0, len(sorted_levels), bucket_size):
        bucket = sorted_levels[i : i + bucket_size]
        if bucket:
            clustered.append(float(np.median(bucket)))

    return clustered[:num_clusters]


def calculate_trend_strength(df: pd.DataFrame, period: int = 20) -> float:
    """Calculate overall trend strength from -1.0 (strong bearish) to 1.0 (strong bullish)."""
    if len(df) < period:
        return 0.0

    recent = df.tail(period)
    close = recent["close"].values

    x = np.arange(len(close))
    slope = np.polyfit(x, close, 1)[0]

    avg_price = np.mean(close)
    if avg_price == 0:
        return 0.0

    normalized_slope = slope / avg_price * 100
    return float(max(-1.0, min(1.0, normalized_slope)))
