"""Tests for data models."""

from datetime import datetime, timezone

from crypto_bot.core.models import (
    Balance,
    Candle,
    Order,
    OrderStatus,
    OrderType,
    Side,
    Signal,
    SignalType,
    Ticker,
    Trade,
    TradeStatus,
)


class TestCandle:
    def test_candle_creation(self):
        c = Candle(
            timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc),
            open=100.0, high=110.0, low=95.0, close=105.0, volume=1000.0,
        )
        assert c.open == 100.0
        assert c.close == 105.0

    def test_candle_to_dict(self):
        c = Candle(
            timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc),
            open=100.0, high=110.0, low=95.0, close=105.0, volume=1000.0,
        )
        d = c.to_dict()
        assert "timestamp" in d
        assert d["close"] == 105.0


class TestSignal:
    def test_buy_signal_is_actionable(self):
        s = Signal(
            signal_type=SignalType.BUY, symbol="BTC/USDT",
            strategy_name="test", confidence=0.8, price=50000.0,
        )
        assert s.is_actionable is True

    def test_hold_signal_not_actionable(self):
        s = Signal(
            signal_type=SignalType.HOLD, symbol="BTC/USDT",
            strategy_name="test", confidence=0.9, price=50000.0,
        )
        assert s.is_actionable is False

    def test_low_confidence_not_actionable(self):
        s = Signal(
            signal_type=SignalType.BUY, symbol="BTC/USDT",
            strategy_name="test", confidence=0.3, price=50000.0,
        )
        assert s.is_actionable is False


class TestTrade:
    def test_trade_profit_buy(self):
        t = Trade(
            id="test1", symbol="BTC/USDT", side=Side.BUY,
            status=TradeStatus.CLOSED,
            entry_price=100.0, exit_price=110.0, amount=1.0,
        )
        assert t.profit_pct == 10.0

    def test_trade_profit_loss(self):
        t = Trade(
            id="test2", symbol="BTC/USDT", side=Side.BUY,
            status=TradeStatus.CLOSED,
            entry_price=100.0, exit_price=90.0, amount=1.0,
        )
        assert t.profit_pct == -10.0

    def test_trade_open_no_profit(self):
        t = Trade(id="test3", symbol="BTC/USDT", side=Side.BUY)
        assert t.profit_pct is None
        assert t.is_open is True

    def test_trade_profit_amount(self):
        t = Trade(
            id="test4", symbol="BTC/USDT", side=Side.BUY,
            status=TradeStatus.CLOSED,
            entry_price=100.0, exit_price=110.0, amount=2.0, fee_total=1.0,
        )
        assert t.profit_amount == 19.0  # (110-100)*2 - 1


class TestBalance:
    def test_balance_total(self):
        b = Balance(asset="USDT", free=1000.0, locked=200.0)
        assert b.total == 1200.0


class TestTicker:
    def test_ticker_mid_and_spread(self):
        t = Ticker(
            symbol="BTC/USDT", bid=49990.0, ask=50010.0,
            last=50000.0, volume_24h=1000.0, change_24h_pct=2.5,
        )
        assert t.mid == 50000.0
        assert t.spread_pct > 0
