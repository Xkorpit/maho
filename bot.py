#!/usr/bin/env python3
"""Kripto Trading Bot - Ana çalıştırma dosyası."""

import time
import sys
from config import SYMBOL, TIMEFRAME, TRADE_AMOUNT, MODE
from exchange_client import create_exchange, fetch_ohlcv
from strategy import compute_sma, generate_signal
from paper_trader import PaperTrader


def run_once(exchange, symbol, timeframe, trade_amount, trader):
    """Tek bir döngü çalıştırır: veri çek -> analiz et -> işlem yap."""
    df = fetch_ohlcv(exchange, symbol, timeframe)
    df = compute_sma(df)
    signal = generate_signal(df)

    current_price = df.iloc[-1]["close"]
    print(f"\n[{symbol}] Fiyat: {current_price:.2f} | Sinyal: {signal.upper()}")

    trade = None
    if signal == "buy":
        if MODE == "paper":
            trade = trader.buy(current_price, trade_amount)
        else:
            # Gerçek alım (dikkatli kullan!)
            trade = exchange.create_market_buy_order(symbol, trade_amount / current_price)
        if trade:
            print(f"  -> ALIM yapıldı: {trade}")

    elif signal == "sell":
        if MODE == "paper":
            trade = trader.sell(current_price)
        else:
            # Gerçek satım
            balance = exchange.fetch_balance()
            coin = symbol.split("/")[0]
            amount = balance.get(coin, {}).get("free", 0)
            if amount > 0:
                trade = exchange.create_market_sell_order(symbol, amount)
        if trade:
            print(f"  -> SATIM yapıldı: {trade}")

    else:
        print("  -> Beklemede (HOLD)")

    if MODE == "paper":
        info = trader.summary(current_price)
        print(f"  -> Portföy: {info}")

    return signal


def main():
    print("=" * 50)
    print(f"Kripto Trading Bot Başlatılıyor")
    print(f"Mod: {MODE.upper()} | Sembol: {SYMBOL} | Zaman: {TIMEFRAME}")
    print("=" * 50)

    exchange = create_exchange()
    trader = PaperTrader() if MODE == "paper" else None

    if "--once" in sys.argv:
        # Tek sefer çalıştır (test için)
        run_once(exchange, SYMBOL, TIMEFRAME, TRADE_AMOUNT, trader)
        return

    # Sürekli çalışma döngüsü
    interval_map = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
    sleep_seconds = interval_map.get(TIMEFRAME, 3600)

    print(f"Her {sleep_seconds} saniyede bir kontrol edilecek. Durdurmak için Ctrl+C")

    try:
        while True:
            run_once(exchange, SYMBOL, TIMEFRAME, TRADE_AMOUNT, trader)
            time.sleep(sleep_seconds)
    except KeyboardInterrupt:
        print("\nBot durduruldu.")
        if trader:
            price = fetch_ohlcv(exchange, SYMBOL, TIMEFRAME).iloc[-1]["close"]
            print(f"Son durum: {trader.summary(price)}")


if __name__ == "__main__":
    main()
