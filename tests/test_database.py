"""Tests for database operations."""

import os
import tempfile

import pytest
from datetime import datetime, timezone

from crypto_bot.core.database import Database
from crypto_bot.core.models import (
    Order, OrderStatus, OrderType, Side, Trade, TradeStatus,
)


@pytest.fixture
def db():
    """Create a temporary database for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_url = f"sqlite:///{tmpdir}/test.db"
        yield Database(db_url)


class TestDatabase:
    def test_save_and_get_trade(self, db):
        trade = Trade(
            id="test-trade-1",
            symbol="BTC/USDT",
            side=Side.BUY,
            status=TradeStatus.OPEN,
            entry_price=50000.0,
            amount=0.1,
            stop_loss=49000.0,
            take_profit=52000.0,
            strategy_name="RSI Strategy",
        )
        db.save_trade(trade)

        open_trades = db.get_open_trades()
        assert len(open_trades) == 1
        assert open_trades[0].id == "test-trade-1"
        assert open_trades[0].symbol == "BTC/USDT"
        assert open_trades[0].entry_price == 50000.0

    def test_update_trade(self, db):
        trade = Trade(
            id="test-trade-2",
            symbol="ETH/USDT",
            side=Side.BUY,
            status=TradeStatus.OPEN,
            entry_price=3000.0,
            amount=1.0,
        )
        db.save_trade(trade)

        # Close the trade
        trade.status = TradeStatus.CLOSED
        trade.exit_price = 3200.0
        trade.exit_time = datetime.now(timezone.utc)
        db.save_trade(trade)

        open_trades = db.get_open_trades()
        assert len(open_trades) == 0

        closed = db.get_closed_trades()
        assert len(closed) == 1
        assert closed[0].exit_price == 3200.0

    def test_save_order(self, db):
        order = Order(
            id="order-1",
            symbol="BTC/USDT",
            side=Side.BUY,
            order_type=OrderType.MARKET,
            amount=0.1,
            status=OrderStatus.FILLED,
            filled_amount=0.1,
            filled_price=50000.0,
            fee=5.0,
        )
        db.save_order(order)
        # No assertion needed - just verify no error

    def test_portfolio_snapshot(self, db):
        db.save_portfolio_snapshot(
            total_value=10500.0,
            open_trades=2,
            total_trades=10,
            win_rate=60.0,
            profit_pct=5.0,
            drawdown_pct=1.5,
        )
        history = db.get_portfolio_history()
        assert len(history) == 1
        assert history[0]["total_value_usdt"] == 10500.0
        assert history[0]["win_rate"] == 60.0

    def test_get_all_trades(self, db):
        for i in range(5):
            trade = Trade(
                id=f"trade-{i}",
                symbol="BTC/USDT",
                side=Side.BUY,
                status=TradeStatus.CLOSED if i < 3 else TradeStatus.OPEN,
                entry_price=50000.0 + i * 100,
                amount=0.1,
            )
            db.save_trade(trade)

        all_trades = db.get_all_trades()
        assert len(all_trades) == 5

        open_trades = db.get_open_trades()
        assert len(open_trades) == 2

        closed_trades = db.get_closed_trades()
        assert len(closed_trades) == 3
