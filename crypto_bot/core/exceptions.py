"""Custom exceptions for the trading bot."""


class BotError(Exception):
    """Base exception for all bot errors."""


class ExchangeError(BotError):
    """Exchange-related errors."""


class ExchangeConnectionError(ExchangeError):
    """Cannot connect to exchange."""


class InsufficientBalanceError(ExchangeError):
    """Not enough balance to place order."""


class OrderError(ExchangeError):
    """Order placement/management error."""


class InvalidSymbolError(ExchangeError):
    """Invalid trading symbol."""


class StrategyError(BotError):
    """Strategy-related errors."""


class InsufficientDataError(StrategyError):
    """Not enough data to generate signals."""


class RiskError(BotError):
    """Risk management errors."""


class MaxDrawdownExceededError(RiskError):
    """Maximum drawdown limit exceeded."""


class MaxOpenTradesError(RiskError):
    """Maximum open trades limit reached."""


class PositionSizeTooLargeError(RiskError):
    """Position size exceeds risk limits."""


class ConfigError(BotError):
    """Configuration errors."""


class BacktestError(BotError):
    """Backtesting errors."""
