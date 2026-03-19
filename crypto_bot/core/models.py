"""Data models for the trading bot."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class Side(str, Enum):
    """Order side."""
    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    """Order type."""
    MARKET = "market"
    LIMIT = "limit"
    STOP_LOSS = "stop_loss"
    TAKE_PROFIT = "take_profit"


class OrderStatus(str, Enum):
    """Order status."""
    PENDING = "pending"
    OPEN = "open"
    FILLED = "filled"
    PARTIALLY_FILLED = "partially_filled"
    CANCELLED = "cancelled"
    FAILED = "failed"


class TradeStatus(str, Enum):
    """Trade status."""
    OPEN = "open"
    CLOSED = "closed"


class SignalType(str, Enum):
    """Signal type."""
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


@dataclass
class Candle:
    """OHLCV candle data."""
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
        }


@dataclass
class Signal:
    """Trading signal produced by a strategy."""
    signal_type: SignalType
    symbol: str
    strategy_name: str
    confidence: float  # 0.0 - 1.0
    price: float
    timestamp: datetime = field(default_factory=datetime.utcnow)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_actionable(self) -> bool:
        return self.signal_type != SignalType.HOLD and self.confidence >= 0.5


@dataclass
class Order:
    """Exchange order."""
    id: str
    symbol: str
    side: Side
    order_type: OrderType
    amount: float
    price: float | None = None
    status: OrderStatus = OrderStatus.PENDING
    filled_amount: float = 0.0
    filled_price: float | None = None
    fee: float = 0.0
    timestamp: datetime = field(default_factory=datetime.utcnow)
    exchange_order_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Trade:
    """A complete trade (entry + exit)."""
    id: str
    symbol: str
    side: Side
    status: TradeStatus = TradeStatus.OPEN
    entry_price: float = 0.0
    exit_price: float | None = None
    amount: float = 0.0
    stop_loss: float | None = None
    take_profit: float | None = None
    trailing_stop_pct: float | None = None
    entry_time: datetime = field(default_factory=datetime.utcnow)
    exit_time: datetime | None = None
    entry_order_id: str | None = None
    exit_order_id: str | None = None
    strategy_name: str = ""
    fee_total: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_open(self) -> bool:
        return self.status == TradeStatus.OPEN

    @property
    def profit_pct(self) -> float | None:
        if self.exit_price is None:
            return None
        if self.side == Side.BUY:
            return ((self.exit_price - self.entry_price) / self.entry_price) * 100
        return ((self.entry_price - self.exit_price) / self.entry_price) * 100

    @property
    def profit_amount(self) -> float | None:
        if self.exit_price is None:
            return None
        if self.side == Side.BUY:
            return (self.exit_price - self.entry_price) * self.amount - self.fee_total
        return (self.entry_price - self.exit_price) * self.amount - self.fee_total


@dataclass
class Balance:
    """Account balance for a single asset."""
    asset: str
    free: float
    locked: float

    @property
    def total(self) -> float:
        return self.free + self.locked


@dataclass
class Ticker:
    """Current price ticker."""
    symbol: str
    bid: float
    ask: float
    last: float
    volume_24h: float
    change_24h_pct: float
    timestamp: datetime = field(default_factory=datetime.utcnow)

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2

    @property
    def spread_pct(self) -> float:
        if self.bid == 0:
            return 0.0
        return ((self.ask - self.bid) / self.bid) * 100


@dataclass
class PortfolioSnapshot:
    """Snapshot of portfolio state."""
    timestamp: datetime
    total_value_usdt: float
    balances: list[Balance]
    open_trades: int
    total_trades: int
    win_rate: float
    total_profit_pct: float
    max_drawdown_pct: float
