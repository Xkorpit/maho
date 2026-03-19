"""Tests for paper exchange."""

import pytest
from crypto_bot.core.exchange import PaperExchange
from crypto_bot.core.exceptions import InsufficientBalanceError
from crypto_bot.core.models import Balance, OrderStatus, Side


@pytest.fixture
def paper_exchange():
    return PaperExchange(initial_balance=10000.0, quote_currency="USDT")


class TestPaperExchange:
    @pytest.mark.asyncio
    async def test_initial_balance(self, paper_exchange):
        await paper_exchange.connect()
        balance = await paper_exchange.get_balance("USDT")
        assert balance.free == 10000.0
        await paper_exchange.disconnect()

    @pytest.mark.asyncio
    async def test_market_buy(self, paper_exchange):
        await paper_exchange.connect()
        # Set a price
        paper_exchange._last_prices["BTC/USDT"] = 50000.0
        order = await paper_exchange.place_market_order("BTC/USDT", Side.BUY, 0.1)

        assert order.status == OrderStatus.FILLED
        assert order.filled_amount == 0.1
        assert order.filled_price == 50000.0

        # Check balances
        btc = await paper_exchange.get_balance("BTC")
        assert btc.free == 0.1

        usdt = await paper_exchange.get_balance("USDT")
        assert usdt.free < 10000.0  # Reduced by cost + fee

    @pytest.mark.asyncio
    async def test_market_sell(self, paper_exchange):
        await paper_exchange.connect()
        paper_exchange._last_prices["BTC/USDT"] = 50000.0

        # First buy
        await paper_exchange.place_market_order("BTC/USDT", Side.BUY, 0.1)
        # Then sell
        order = await paper_exchange.place_market_order("BTC/USDT", Side.SELL, 0.1)

        assert order.status == OrderStatus.FILLED
        btc = await paper_exchange.get_balance("BTC")
        assert abs(btc.free) < 1e-10  # Should be approximately 0

    @pytest.mark.asyncio
    async def test_insufficient_balance(self, paper_exchange):
        await paper_exchange.connect()
        paper_exchange._last_prices["BTC/USDT"] = 50000.0

        with pytest.raises(InsufficientBalanceError):
            await paper_exchange.place_market_order("BTC/USDT", Side.BUY, 100.0)  # Too expensive

    @pytest.mark.asyncio
    async def test_get_balances(self, paper_exchange):
        await paper_exchange.connect()
        balances = await paper_exchange.get_balances()
        assert len(balances) >= 1
        assert any(b.asset == "USDT" for b in balances)

    @pytest.mark.asyncio
    async def test_cancel_order(self, paper_exchange):
        await paper_exchange.connect()
        result = await paper_exchange.cancel_order("BTC/USDT", "fake-id")
        assert result is True

    @pytest.mark.asyncio
    async def test_order_status(self, paper_exchange):
        await paper_exchange.connect()
        status = await paper_exchange.get_order_status("BTC/USDT", "fake-id")
        assert status == OrderStatus.FILLED
