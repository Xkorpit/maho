import ccxt
import pandas as pd
from config import EXCHANGE_NAME, API_KEY, API_SECRET


def create_exchange(name=None, api_key=None, api_secret=None):
    """Borsa bağlantısı oluşturur."""
    name = name or EXCHANGE_NAME
    exchange_class = getattr(ccxt, name)
    exchange = exchange_class({
        "apiKey": api_key or API_KEY,
        "secret": api_secret or API_SECRET,
        "enableRateLimit": True,
    })
    return exchange


def fetch_ohlcv(exchange, symbol, timeframe="1h", limit=100):
    """Mum verilerini çeker ve DataFrame olarak döner."""
    raw = exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
    df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
    return df
