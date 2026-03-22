import pandas as pd


def compute_sma(df, short_period=10, long_period=30):
    """Kısa ve uzun SMA hesaplar."""
    df = df.copy()
    df["sma_short"] = df["close"].rolling(window=short_period).mean()
    df["sma_long"] = df["close"].rolling(window=long_period).mean()
    return df


def generate_signal(df):
    """SMA kesişimine göre sinyal üretir.

    Returns:
        "buy"  - kısa SMA, uzun SMA'yı yukarı kesti
        "sell" - kısa SMA, uzun SMA'yı aşağı kesti
        "hold" - sinyal yok
    """
    if len(df) < 2:
        return "hold"

    prev = df.iloc[-2]
    curr = df.iloc[-1]

    if pd.isna(prev["sma_short"]) or pd.isna(curr["sma_short"]):
        return "hold"

    # Golden cross: kısa SMA uzun SMA'yı yukarı kesiyor
    if prev["sma_short"] <= prev["sma_long"] and curr["sma_short"] > curr["sma_long"]:
        return "buy"

    # Death cross: kısa SMA uzun SMA'yı aşağı kesiyor
    if prev["sma_short"] >= prev["sma_long"] and curr["sma_short"] < curr["sma_long"]:
        return "sell"

    return "hold"
