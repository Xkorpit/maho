import os
from dotenv import load_dotenv

load_dotenv()

EXCHANGE_NAME = os.getenv("EXCHANGE_NAME", "binance")
API_KEY = os.getenv("API_KEY", "")
API_SECRET = os.getenv("API_SECRET", "")
SYMBOL = os.getenv("SYMBOL", "BTC/USDT")
TIMEFRAME = os.getenv("TIMEFRAME", "1h")
TRADE_AMOUNT = float(os.getenv("TRADE_AMOUNT", "100"))
MODE = os.getenv("MODE", "paper")  # "paper" veya "live"
