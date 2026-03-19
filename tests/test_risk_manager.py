"""Tests for risk management."""

import pytest
from datetime import datetime, timezone

from config.settings import AppSettings
from crypto_bot.core.exceptions import MaxDrawdownExceededError, MaxOpenTradesError
from crypto_bot.core.models import Balance, Side, Signal, SignalType, Ticker, Trade, TradeStatus
from crypto_bot.core.risk_manager import RiskManager


def _make_settings(**kwargs) -> AppSettings:
    return AppSettings(**kwargs)


def _make_risk_manager(**kwargs) -> RiskManager:
    settings = _make_settings(**kwargs)
    rm = RiskManager(settings)
    rm.set_initial_value(10000.0)
    return rm


class TestPositionSizing:
    def test_basic_position_size(self):
        rm = _make_risk_manager(stake_amount=100.0)
        balance = Balance(asset="USDT", free=1000.0, locked=0.0)
        ticker = Ticker(
            symbol="BTC/USDT", bid=50000.0, ask=50010.0,
            last=50000.0, volume_24h=1000.0, change_24h_pct=0.0,
        )
        signal = Signal(
            signal_type=SignalType.BUY, symbol="BTC/USDT",
            strategy_name="test", confidence=1.0, price=50000.0,
        )
        amount = rm.calculate_position_size(balance, ticker, signal)
        assert amount > 0
        assert amount * 50000 <= 100.0  # Should not exceed stake

    def test_insufficient_balance(self):
        rm = _make_risk_manager(stake_amount=1000.0)
        balance = Balance(asset="USDT", free=10.0, locked=0.0)
        ticker = Ticker(
            symbol="BTC/USDT", bid=50000.0, ask=50010.0,
            last=50000.0, volume_24h=1000.0, change_24h_pct=0.0,
        )
        signal = Signal(
            signal_type=SignalType.BUY, symbol="BTC/USDT",
            strategy_name="test", confidence=1.0, price=50000.0,
        )
        amount = rm.calculate_position_size(balance, ticker, signal)
        assert amount * 50000 <= 10.0


class TestStopLoss:
    def test_buy_stop_loss(self):
        rm = _make_risk_manager()
        sl = rm.calculate_stop_loss(100.0, Side.BUY)
        assert sl < 100.0

    def test_sell_stop_loss(self):
        rm = _make_risk_manager()
        sl = rm.calculate_stop_loss(100.0, Side.SELL)
        assert sl > 100.0

    def test_stop_loss_triggered(self):
        rm = _make_risk_manager()
        trade = Trade(
            id="t1", symbol="BTC/USDT", side=Side.BUY,
            entry_price=100.0, stop_loss=95.0, amount=1.0,
        )
        assert rm.check_stop_loss(trade, 94.0) is True
        assert rm.check_stop_loss(trade, 96.0) is False


class TestTakeProfit:
    def test_buy_take_profit(self):
        rm = _make_risk_manager()
        tp = rm.calculate_take_profit(100.0, Side.BUY)
        assert tp > 100.0

    def test_take_profit_triggered(self):
        rm = _make_risk_manager()
        trade = Trade(
            id="t1", symbol="BTC/USDT", side=Side.BUY,
            entry_price=100.0, take_profit=110.0, amount=1.0,
        )
        assert rm.check_take_profit(trade, 111.0) is True
        assert rm.check_take_profit(trade, 109.0) is False


class TestDrawdown:
    def test_drawdown_calculation(self):
        rm = _make_risk_manager()
        rm.update_portfolio_value(9000.0)
        assert rm.current_drawdown == 10.0  # 10% drawdown

    def test_max_drawdown_blocks_trading(self):
        rm = _make_risk_manager()
        rm.update_portfolio_value(8000.0)  # 20% drawdown
        with pytest.raises(MaxDrawdownExceededError):
            rm.check_can_open_trade([])


class TestMaxTrades:
    def test_max_trades_reached(self):
        rm = _make_risk_manager(max_open_trades=2)
        open_trades = [
            Trade(id="t1", symbol="BTC/USDT", side=Side.BUY, amount=1.0),
            Trade(id="t2", symbol="ETH/USDT", side=Side.BUY, amount=1.0),
        ]
        with pytest.raises(MaxOpenTradesError):
            rm.check_can_open_trade(open_trades)

    def test_can_open_when_below_limit(self):
        rm = _make_risk_manager(max_open_trades=5)
        open_trades = [
            Trade(id="t1", symbol="BTC/USDT", side=Side.BUY, amount=1.0),
        ]
        rm.check_can_open_trade(open_trades)  # Should not raise


class TestTrailingStop:
    def test_trailing_stop_update(self):
        rm = _make_risk_manager()
        trade = Trade(
            id="t1", symbol="BTC/USDT", side=Side.BUY,
            entry_price=100.0, stop_loss=95.0, amount=1.0,
            trailing_stop_pct=2.0,
        )
        # Price goes up, trailing stop should move up
        new_stop = rm.update_trailing_stop(trade, 110.0)
        assert new_stop is not None
        assert new_stop > 95.0

    def test_trailing_stop_no_update_on_drop(self):
        rm = _make_risk_manager()
        trade = Trade(
            id="t1", symbol="BTC/USDT", side=Side.BUY,
            entry_price=100.0, stop_loss=95.0, amount=1.0,
            trailing_stop_pct=2.0,
        )
        # Price goes down, trailing stop should not move
        new_stop = rm.update_trailing_stop(trade, 94.0)
        assert new_stop is None


class TestRiskReward:
    def test_risk_reward_ratio(self):
        rm = _make_risk_manager()
        rr = rm.assess_risk_reward(100.0, 95.0, 115.0)
        assert rr == 3.0  # 15/5 = 3:1

    def test_zero_risk(self):
        rm = _make_risk_manager()
        rr = rm.assess_risk_reward(100.0, 100.0, 110.0)
        assert rr == 0.0
