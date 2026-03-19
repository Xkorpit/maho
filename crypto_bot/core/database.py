"""Database layer for persisting trades and portfolio data."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from crypto_bot.core.models import Order, OrderStatus, OrderType, Side, Trade, TradeStatus


class Base(DeclarativeBase):
    pass


class TradeRecord(Base):
    """SQLAlchemy model for trades."""

    __tablename__ = "trades"

    id = Column(String, primary_key=True)
    symbol = Column(String, nullable=False, index=True)
    side = Column(String, nullable=False)
    status = Column(String, nullable=False, index=True)
    entry_price = Column(Float, nullable=False)
    exit_price = Column(Float, nullable=True)
    amount = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    trailing_stop_pct = Column(Float, nullable=True)
    entry_time = Column(DateTime, nullable=False)
    exit_time = Column(DateTime, nullable=True)
    entry_order_id = Column(String, nullable=True)
    exit_order_id = Column(String, nullable=True)
    strategy_name = Column(String, nullable=True)
    fee_total = Column(Float, default=0.0)
    metadata_json = Column(Text, default="{}")


class OrderRecord(Base):
    """SQLAlchemy model for orders."""

    __tablename__ = "orders"

    id = Column(String, primary_key=True)
    symbol = Column(String, nullable=False, index=True)
    side = Column(String, nullable=False)
    order_type = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    price = Column(Float, nullable=True)
    status = Column(String, nullable=False)
    filled_amount = Column(Float, default=0.0)
    filled_price = Column(Float, nullable=True)
    fee = Column(Float, default=0.0)
    timestamp = Column(DateTime, nullable=False)
    exchange_order_id = Column(String, nullable=True)


class PortfolioRecord(Base):
    """SQLAlchemy model for portfolio snapshots."""

    __tablename__ = "portfolio_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    total_value_usdt = Column(Float, nullable=False)
    open_trades = Column(Integer, default=0)
    total_trades = Column(Integer, default=0)
    win_rate = Column(Float, default=0.0)
    total_profit_pct = Column(Float, default=0.0)
    max_drawdown_pct = Column(Float, default=0.0)


class Database:
    """Synchronous database interface."""

    def __init__(self, db_url: str = "sqlite:///data/trading.db") -> None:
        # Ensure data directory exists
        if db_url.startswith("sqlite:///"):
            db_path = db_url.replace("sqlite:///", "").replace("sqlite+aiosqlite:///", "")
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)

        # Use sync sqlite for simplicity
        clean_url = db_url.replace("sqlite+aiosqlite:///", "sqlite:///")
        self._engine = create_engine(clean_url, echo=False)
        Base.metadata.create_all(self._engine)
        self._session_factory = sessionmaker(bind=self._engine)

    def _get_session(self) -> Session:
        return self._session_factory()

    def save_trade(self, trade: Trade) -> None:
        """Save or update a trade."""
        with self._get_session() as session:
            record = session.get(TradeRecord, trade.id)
            if record is None:
                record = TradeRecord(
                    id=trade.id,
                    symbol=trade.symbol,
                    side=trade.side.value,
                    status=trade.status.value,
                    entry_price=trade.entry_price,
                    exit_price=trade.exit_price,
                    amount=trade.amount,
                    stop_loss=trade.stop_loss,
                    take_profit=trade.take_profit,
                    trailing_stop_pct=trade.trailing_stop_pct,
                    entry_time=trade.entry_time,
                    exit_time=trade.exit_time,
                    entry_order_id=trade.entry_order_id,
                    exit_order_id=trade.exit_order_id,
                    strategy_name=trade.strategy_name,
                    fee_total=trade.fee_total,
                    metadata_json=json.dumps(trade.metadata),
                )
                session.add(record)
            else:
                record.status = trade.status.value
                record.exit_price = trade.exit_price
                record.exit_time = trade.exit_time
                record.exit_order_id = trade.exit_order_id
                record.fee_total = trade.fee_total
                record.metadata_json = json.dumps(trade.metadata)
            session.commit()

    def save_order(self, order: Order) -> None:
        """Save an order."""
        with self._get_session() as session:
            record = OrderRecord(
                id=order.id,
                symbol=order.symbol,
                side=order.side.value,
                order_type=order.order_type.value,
                amount=order.amount,
                price=order.price,
                status=order.status.value,
                filled_amount=order.filled_amount,
                filled_price=order.filled_price,
                fee=order.fee,
                timestamp=order.timestamp,
                exchange_order_id=order.exchange_order_id,
            )
            session.merge(record)
            session.commit()

    def get_open_trades(self) -> list[Trade]:
        """Get all open trades."""
        with self._get_session() as session:
            records = (
                session.query(TradeRecord)
                .filter(TradeRecord.status == TradeStatus.OPEN.value)
                .all()
            )
            return [self._record_to_trade(r) for r in records]

    def get_all_trades(self) -> list[Trade]:
        """Get all trades."""
        with self._get_session() as session:
            records = session.query(TradeRecord).order_by(TradeRecord.entry_time.desc()).all()
            return [self._record_to_trade(r) for r in records]

    def get_closed_trades(self) -> list[Trade]:
        """Get all closed trades."""
        with self._get_session() as session:
            records = (
                session.query(TradeRecord)
                .filter(TradeRecord.status == TradeStatus.CLOSED.value)
                .order_by(TradeRecord.exit_time.desc())
                .all()
            )
            return [self._record_to_trade(r) for r in records]

    def save_portfolio_snapshot(
        self,
        total_value: float,
        open_trades: int,
        total_trades: int,
        win_rate: float,
        profit_pct: float,
        drawdown_pct: float,
    ) -> None:
        """Save a portfolio snapshot."""
        with self._get_session() as session:
            record = PortfolioRecord(
                timestamp=datetime.now(timezone.utc),
                total_value_usdt=total_value,
                open_trades=open_trades,
                total_trades=total_trades,
                win_rate=win_rate,
                total_profit_pct=profit_pct,
                max_drawdown_pct=drawdown_pct,
            )
            session.add(record)
            session.commit()

    def get_portfolio_history(self, limit: int = 1000) -> list[dict]:
        """Get portfolio value history."""
        with self._get_session() as session:
            records = (
                session.query(PortfolioRecord)
                .order_by(PortfolioRecord.timestamp.desc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "timestamp": r.timestamp.isoformat() if r.timestamp else "",
                    "total_value_usdt": r.total_value_usdt,
                    "open_trades": r.open_trades,
                    "total_trades": r.total_trades,
                    "win_rate": r.win_rate,
                    "total_profit_pct": r.total_profit_pct,
                    "max_drawdown_pct": r.max_drawdown_pct,
                }
                for r in reversed(records)
            ]

    @staticmethod
    def _record_to_trade(record: TradeRecord) -> Trade:
        """Convert a database record to a Trade model."""
        return Trade(
            id=record.id,
            symbol=record.symbol,
            side=Side(record.side),
            status=TradeStatus(record.status),
            entry_price=record.entry_price or 0.0,
            exit_price=record.exit_price,
            amount=record.amount or 0.0,
            stop_loss=record.stop_loss,
            take_profit=record.take_profit,
            trailing_stop_pct=record.trailing_stop_pct,
            entry_time=record.entry_time or datetime.now(timezone.utc),
            exit_time=record.exit_time,
            entry_order_id=record.entry_order_id,
            exit_order_id=record.exit_order_id,
            strategy_name=record.strategy_name or "",
            fee_total=record.fee_total or 0.0,
            metadata=json.loads(record.metadata_json) if record.metadata_json else {},
        )
