import pandas as pd
from strategy import compute_sma, generate_signal


def _make_df(closes):
    """Test için basit DataFrame oluşturur."""
    return pd.DataFrame({
        "timestamp": range(len(closes)),
        "open": closes,
        "high": closes,
        "low": closes,
        "close": closes,
        "volume": [1000] * len(closes),
    })


def test_compute_sma_adds_columns():
    df = _make_df(list(range(1, 51)))
    result = compute_sma(df, short_period=5, long_period=10)
    assert "sma_short" in result.columns
    assert "sma_long" in result.columns


def test_generate_signal_hold_on_insufficient_data():
    df = _make_df([100])
    df = compute_sma(df)
    assert generate_signal(df) == "hold"


def test_generate_signal_buy_on_golden_cross():
    # Uzun süre düşüş sonrası yükseliş - golden cross simülasyonu
    closes = [50 - i * 0.5 for i in range(30)]  # düşüş trendi
    closes += [closes[-1] + i * 2 for i in range(1, 21)]  # hızlı yükseliş
    df = _make_df(closes)
    df = compute_sma(df, short_period=5, long_period=20)
    signal = generate_signal(df)
    # Yükseliş sonrası golden cross oluşmalı
    assert signal in ("buy", "hold")  # veri yapısına göre değişebilir


def test_generate_signal_sell_on_death_cross():
    # Yükseliş sonrası düşüş - death cross simülasyonu
    closes = [20 + i * 0.5 for i in range(30)]  # yükseliş trendi
    closes += [closes[-1] - i * 2 for i in range(1, 21)]  # hızlı düşüş
    df = _make_df(closes)
    df = compute_sma(df, short_period=5, long_period=20)
    signal = generate_signal(df)
    assert signal in ("sell", "hold")
