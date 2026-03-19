"""Risk management module."""

from __future__ import annotations

from datetime import datetime, timezone

from loguru import logger

from config.settings import AppSettings, get_settings
from crypto_bot.core.exceptions import (
    MaxDrawdownExceededError,
    MaxOpenTradesError,
    PositionSizeTooLargeError,
)
from crypto_bot.core.models import Balance, Side, Signal, Ticker, Trade, TradeStatus


class RiskManager:
    """Manages trading risk including position sizing, stop losses, and drawdown limits."""

    def __init__(self, settings: AppSettings | None = None) -> None:
        self._settings = settings or get_settings()
        self._initial_portfolio_value: float | None = None
        self._peak_portfolio_value: float = 0.0
        self._current_drawdown_pct: float = 0.0

    def set_initial_value(self, value: float) -> None:
        """Set initial portfolio value for drawdown calculation."""
        self._initial_portfolio_value = value
        self._peak_portfolio_value = value

    def update_portfolio_value(self, current_value: float) -> float:
        """Update portfolio value and return current drawdown percentage."""
        if current_value > self._peak_portfolio_value:
            self._peak_portfolio_value = current_value

        if self._peak_portfolio_value > 0:
            self._current_drawdown_pct = (
                (self._peak_portfolio_value - current_value) / self._peak_portfolio_value
            ) * 100
        else:
            self._current_drawdown_pct = 0.0

        return self._current_drawdown_pct

    @property
    def current_drawdown(self) -> float:
        return self._current_drawdown_pct

    def check_can_open_trade(self, open_trades: list[Trade]) -> None:
        """Check if we can open a new trade based on risk limits."""
        # Check max open trades
        active = [t for t in open_trades if t.is_open]
        if len(active) >= self._settings.max_open_trades:
            raise MaxOpenTradesError(
                f"Max open trades ({self._settings.max_open_trades}) reached. "
                f"Currently have {len(active)} open trades."
            )

        # Check max drawdown
        if self._current_drawdown_pct >= self._settings.risk.max_drawdown_pct:
            raise MaxDrawdownExceededError(
                f"Max drawdown ({self._settings.risk.max_drawdown_pct}%) exceeded. "
                f"Current drawdown: {self._current_drawdown_pct:.2f}%"
            )

    def calculate_position_size(
        self,
        balance: Balance,
        ticker: Ticker,
        signal: Signal,
    ) -> float:
        """Calculate position size based on risk parameters.

        Uses fixed stake amount with confidence-based scaling.
        """
        stake = self._settings.stake_amount
        price = ticker.last if ticker.last > 0 else ticker.ask

        if price <= 0:
            return 0.0

        # Scale by signal confidence
        scaled_stake = stake * signal.confidence

        # Check we have enough balance
        if scaled_stake > balance.free:
            scaled_stake = balance.free * 0.95  # Keep 5% reserve

        if scaled_stake <= 0:
            return 0.0

        # Calculate amount in base currency
        amount = scaled_stake / price

        return amount

    def calculate_stop_loss(self, entry_price: float, side: Side) -> float:
        """Calculate stop loss price."""
        sl_pct = self._settings.risk.stop_loss_pct / 100
        if side == Side.BUY:
            return entry_price * (1 - sl_pct)
        return entry_price * (1 + sl_pct)

    def calculate_take_profit(self, entry_price: float, side: Side) -> float:
        """Calculate take profit price."""
        tp_pct = self._settings.risk.take_profit_pct / 100
        if side == Side.BUY:
            return entry_price * (1 + tp_pct)
        return entry_price * (1 - tp_pct)

    def check_stop_loss(self, trade: Trade, current_price: float) -> bool:
        """Check if stop loss should be triggered."""
        if trade.stop_loss is None:
            return False

        if trade.side == Side.BUY:
            return current_price <= trade.stop_loss
        return current_price >= trade.stop_loss

    def check_take_profit(self, trade: Trade, current_price: float) -> bool:
        """Check if take profit should be triggered."""
        if trade.take_profit is None:
            return False

        if trade.side == Side.BUY:
            return current_price >= trade.take_profit
        return current_price <= trade.take_profit

    def update_trailing_stop(self, trade: Trade, current_price: float) -> float | None:
        """Update trailing stop loss and return new stop loss price."""
        if trade.trailing_stop_pct is None or trade.stop_loss is None:
            return None

        trail_pct = trade.trailing_stop_pct / 100

        if trade.side == Side.BUY:
            new_stop = current_price * (1 - trail_pct)
            if new_stop > trade.stop_loss:
                logger.debug(
                    "Trailing stop updated for {}: {:.2f} -> {:.2f}",
                    trade.symbol,
                    trade.stop_loss,
                    new_stop,
                )
                return new_stop
        else:
            new_stop = current_price * (1 + trail_pct)
            if new_stop < trade.stop_loss:
                return new_stop

        return None

    def assess_risk_reward(
        self, entry_price: float, stop_loss: float, take_profit: float
    ) -> float:
        """Calculate risk/reward ratio. Returns ratio (e.g., 2.0 = 2:1 reward:risk)."""
        risk = abs(entry_price - stop_loss)
        reward = abs(take_profit - entry_price)

        if risk == 0:
            return 0.0

        return reward / risk

    def get_risk_summary(self, open_trades: list[Trade]) -> dict:
        """Get summary of current risk exposure."""
        active = [t for t in open_trades if t.is_open]
        total_exposure = sum(t.entry_price * t.amount for t in active)

        return {
            "open_trades": len(active),
            "max_open_trades": self._settings.max_open_trades,
            "total_exposure_usdt": total_exposure,
            "current_drawdown_pct": self._current_drawdown_pct,
            "max_drawdown_pct": self._settings.risk.max_drawdown_pct,
            "stop_loss_pct": self._settings.risk.stop_loss_pct,
            "take_profit_pct": self._settings.risk.take_profit_pct,
            "trailing_stop_pct": self._settings.risk.trailing_stop_pct,
        }
