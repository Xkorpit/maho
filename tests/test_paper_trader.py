from paper_trader import PaperTrader


def test_initial_state():
    trader = PaperTrader(10000)
    assert trader.balance == 10000
    assert trader.position == 0
    assert trader.trades == []


def test_buy():
    trader = PaperTrader(10000)
    trade = trader.buy(price=50000, amount_usdt=1000)
    assert trade is not None
    assert trade["side"] == "buy"
    assert trader.balance == 9000
    assert trader.position == 1000 / 50000


def test_buy_insufficient_balance():
    trader = PaperTrader(500)
    trade = trader.buy(price=50000, amount_usdt=1000)
    # Bakiye kadar alım yapmalı
    assert trade is not None
    assert trader.balance == 0


def test_sell():
    trader = PaperTrader(10000)
    trader.buy(price=50000, amount_usdt=5000)
    trade = trader.sell(price=55000)
    assert trade is not None
    assert trade["side"] == "sell"
    assert trader.position == 0
    # Kar etmiş olmalı
    assert trader.balance > 10000


def test_sell_no_position():
    trader = PaperTrader(10000)
    trade = trader.sell(price=50000)
    assert trade is None


def test_portfolio_value():
    trader = PaperTrader(10000)
    trader.buy(price=50000, amount_usdt=5000)
    # 5000 USDT bakiye + 0.1 BTC * 60000 = 5000 + 6000 = 11000
    assert trader.portfolio_value(60000) == 11000


def test_summary():
    trader = PaperTrader(10000)
    trader.buy(price=50000, amount_usdt=2000)
    info = trader.summary(50000)
    assert info["balance_usdt"] == 8000
    assert info["total_trades"] == 1
    assert info["portfolio_value"] == 10000
