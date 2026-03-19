"""Main trading engine that orchestrates strategies, risk management, and execution."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Protocol

from loguru import logger

from config.settings import AppSettings, get_settings
from crypto_bot.core.database import Database
from crypto_bot.core.exceptions import (
    BotError,
    MaxDrawdownExceededError,
    MaxOpenTradesError,
)
from crypto_bot.core.exchange import BinanceExchange, PaperExchange
from crypto_bot.core.models import (
    Balance,
    Order,
    Side,
    Signal,
    SignalType,
    Ticker,
    Trade,
    TradeStatus,
)
from crypto_bot.core.risk_manager import RiskManager
from crypto_bot.indicators.technical import candles_to_dataframe
from crypto_bot.strategies.base import BaseStrategy


class NotificationSender(Protocol):
    """Protocol for notification senders."""

    async def send_signal(self, signal: Signal) -> None: ...
    async def send_trade_open(self, trade: Trade, order: Order) -> None: ...
    async def send_trade_close(self, trade: Trade) -> None: ...
    async def send_error(self, error: str) -> None: ...


class TradingEngine:
    """Core trading engine."""

    def __init__(
        self,
        strategies: list[BaseStrategy],
        symbols: list[str],
        timeframe: str = "1h",
        settings: AppSettings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._strategies = strategies
        self._symbols = symbols
        self._timeframe = timeframe
        self._risk_manager = RiskManager(self._settings)
        self._db = Database(self._settings.database_url)
        self._exchange: BinanceExchange | PaperExchange | None = None
        self._notifiers: list[NotificationSender] = []
        self._running = False
        self._open_trades: dict[str, Trade] = {}  # keyed by symbol
        self._stats = {
            "total_signals": 0,
            "total_trades": 0,
            "errors": 0,
            "start_time": None,
        }

    def add_notifier(self, notifier: NotificationSender) -> None:
        self._notifiers.append(notifier)

    async def start(self) -> None:
        """Initialize and start the trading engine."""
        logger.info("Starting trading engine...")

        # Setup exchange
        if self._settings.trading.mode == "live":
            self._exchange = BinanceExchange(self._settings)
            await self._exchange.connect()
            logger.info("Connected to Binance (LIVE mode)")
        else:
            real_exchange = BinanceExchange(self._settings)
            try:
                await real_exchange.connect()
            except BotError:
                logger.warning("Could not connect to Binance for price feed, using standalone paper mode")
                real_exchange = None

            paper = PaperExchange(
                initial_balance=self._settings.stake_amount * self._settings.max_open_trades * 2,
                quote_currency=self._settings.default_quote_currency,
            )
            await paper.connect(real_exchange)
            self._exchange = paper
            logger.info("Paper trading mode active")

        # Load open trades from DB
        for trade in self._db.get_open_trades():
            self._open_trades[trade.symbol] = trade

        # Set initial portfolio value
        balance = await self._exchange.get_balance(self._settings.default_quote_currency)
        self._risk_manager.set_initial_value(balance.total)

        self._running = True
        self._stats["start_time"] = datetime.now(timezone.utc).isoformat()
        logger.info(
            "Trading engine started | Symbols: {} | Strategies: {} | Timeframe: {}",
            self._symbols,
            [s.name for s in self._strategies],
            self._timeframe,
        )

    async def stop(self) -> None:
        """Stop the trading engine."""
        self._running = False
        if self._exchange:
            await self._exchange.disconnect()
        logger.info("Trading engine stopped")

    async def run_cycle(self) -> list[Signal]:
        """Run one complete trading cycle for all symbols and strategies."""
        if not self._running or not self._exchange:
            return []

        all_signals: list[Signal] = []

        for symbol in self._symbols:
            try:
                signals = await self._process_symbol(symbol)
                all_signals.extend(signals)
            except BotError as e:
                logger.error("Error processing {}: {}", symbol, e)
                self._stats["errors"] += 1
                await self._notify_error(f"Error processing {symbol}: {e}")
            except Exception as e:
                logger.exception("Unexpected error processing {}: {}", symbol, e)
                self._stats["errors"] += 1

        # Update portfolio snapshot
        await self._update_portfolio_snapshot()

        return all_signals

    async def _process_symbol(self, symbol: str) -> list[Signal]:
        """Process a single symbol through all strategies."""
        candles = await self._exchange.get_candles(
            symbol, timeframe=self._timeframe, limit=300
        )
        if not candles:
            return []

        df = candles_to_dataframe(candles)
        signals: list[Signal] = []

        for strategy in self._strategies:
            if not strategy.validate_data(df):
                continue

            signal = strategy.analyze(df.copy(), symbol)
            self._stats["total_signals"] += 1
            signals.append(signal)

            if signal.is_actionable:
                await self._handle_signal(signal)
                for notifier in self._notifiers:
                    try:
                        await notifier.send_signal(signal)
                    except Exception as e:
                        logger.warning("Failed to send notification: {}", e)

        # Check stop loss / take profit for open trades
        if symbol in self._open_trades:
            await self._check_exit_conditions(symbol)

        return signals

    async def _handle_signal(self, signal: Signal) -> None:
        """Handle an actionable signal."""
        symbol = signal.symbol

        if signal.signal_type == SignalType.BUY:
            # Don't open if already in a trade for this symbol
            if symbol in self._open_trades:
                return
            await self._open_trade(signal)

        elif signal.signal_type == SignalType.SELL:
            if symbol in self._open_trades:
                await self._close_trade(symbol, reason="signal")

    async def _open_trade(self, signal: Signal) -> None:
        """Open a new trade based on signal."""
        try:
            open_trades = list(self._open_trades.values())
            self._risk_manager.check_can_open_trade(open_trades)
        except (MaxOpenTradesError, MaxDrawdownExceededError) as e:
            logger.warning("Cannot open trade: {}", e)
            return

        quote = self._settings.default_quote_currency
        balance = await self._exchange.get_balance(quote)
        ticker = await self._exchange.get_ticker(signal.symbol)

        amount = self._risk_manager.calculate_position_size(balance, ticker, signal)
        if amount <= 0:
            logger.warning("Position size too small for {}", signal.symbol)
            return

        # Place order
        order = await self._exchange.place_market_order(signal.symbol, Side.BUY, amount)

        entry_price = order.filled_price or ticker.last
        stop_loss = self._risk_manager.calculate_stop_loss(entry_price, Side.BUY)
        take_profit = self._risk_manager.calculate_take_profit(entry_price, Side.BUY)

        trade = Trade(
            id=str(uuid.uuid4()),
            symbol=signal.symbol,
            side=Side.BUY,
            status=TradeStatus.OPEN,
            entry_price=entry_price,
            amount=order.filled_amount or amount,
            stop_loss=stop_loss,
            take_profit=take_profit,
            trailing_stop_pct=self._settings.risk.trailing_stop_pct,
            entry_order_id=order.id,
            strategy_name=signal.strategy_name,
            fee_total=order.fee,
        )

        self._open_trades[signal.symbol] = trade
        self._db.save_trade(trade)
        self._db.save_order(order)
        self._stats["total_trades"] += 1

        logger.info(
            "OPENED {} | {} @ {:.2f} | SL: {:.2f} | TP: {:.2f} | Amount: {:.6f}",
            signal.symbol,
            signal.strategy_name,
            entry_price,
            stop_loss,
            take_profit,
            trade.amount,
        )

        for notifier in self._notifiers:
            try:
                await notifier.send_trade_open(trade, order)
            except Exception as e:
                logger.warning("Notification error: {}", e)

    async def _close_trade(self, symbol: str, reason: str = "signal") -> None:
        """Close an open trade."""
        trade = self._open_trades.get(symbol)
        if not trade:
            return

        order = await self._exchange.place_market_order(symbol, Side.SELL, trade.amount)

        trade.exit_price = order.filled_price or 0.0
        trade.exit_time = datetime.now(timezone.utc)
        trade.status = TradeStatus.CLOSED
        trade.exit_order_id = order.id
        trade.fee_total += order.fee
        trade.metadata["close_reason"] = reason

        del self._open_trades[symbol]
        self._db.save_trade(trade)
        self._db.save_order(order)

        logger.info(
            "CLOSED {} | {} | Entry: {:.2f} | Exit: {:.2f} | PnL: {:.2f}% | Reason: {}",
            symbol,
            trade.strategy_name,
            trade.entry_price,
            trade.exit_price,
            trade.profit_pct or 0,
            reason,
        )

        for notifier in self._notifiers:
            try:
                await notifier.send_trade_close(trade)
            except Exception as e:
                logger.warning("Notification error: {}", e)

    async def _check_exit_conditions(self, symbol: str) -> None:
        """Check stop loss, take profit, and trailing stop."""
        trade = self._open_trades.get(symbol)
        if not trade:
            return

        ticker = await self._exchange.get_ticker(symbol)
        current_price = ticker.last

        # Check stop loss
        if self._risk_manager.check_stop_loss(trade, current_price):
            await self._close_trade(symbol, reason="stop_loss")
            return

        # Check take profit
        if self._risk_manager.check_take_profit(trade, current_price):
            await self._close_trade(symbol, reason="take_profit")
            return

        # Update trailing stop
        new_stop = self._risk_manager.update_trailing_stop(trade, current_price)
        if new_stop is not None:
            trade.stop_loss = new_stop
            self._db.save_trade(trade)

    async def _update_portfolio_snapshot(self) -> None:
        """Save current portfolio state."""
        if not self._exchange:
            return

        quote = self._settings.default_quote_currency
        balance = await self._exchange.get_balance(quote)

        # Add unrealized PnL from open trades
        total_value = balance.total
        for trade in self._open_trades.values():
            try:
                ticker = await self._exchange.get_ticker(trade.symbol)
                unrealized = (ticker.last - trade.entry_price) * trade.amount
                total_value += unrealized
            except BotError:
                pass

        drawdown = self._risk_manager.update_portfolio_value(total_value)

        all_trades = self._db.get_all_trades()
        closed = [t for t in all_trades if t.status == TradeStatus.CLOSED]
        winners = [t for t in closed if t.profit_pct and t.profit_pct > 0]
        win_rate = (len(winners) / len(closed) * 100) if closed else 0.0
        total_profit = ((total_value - self._risk_manager._initial_portfolio_value) /
                        self._risk_manager._initial_portfolio_value * 100
                        if self._risk_manager._initial_portfolio_value else 0.0)

        self._db.save_portfolio_snapshot(
            total_value=total_value,
            open_trades=len(self._open_trades),
            total_trades=len(all_trades),
            win_rate=win_rate,
            profit_pct=total_profit,
            drawdown_pct=drawdown,
        )

    async def _notify_error(self, message: str) -> None:
        for notifier in self._notifiers:
            try:
                await notifier.send_error(message)
            except Exception:
                pass

    def get_status(self) -> dict[str, Any]:
        """Get current engine status."""
        return {
            "running": self._running,
            "mode": self._settings.trading.mode,
            "symbols": self._symbols,
            "strategies": [s.name for s in self._strategies],
            "timeframe": self._timeframe,
            "open_trades": len(self._open_trades),
            "stats": self._stats,
            "risk": self._risk_manager.get_risk_summary(list(self._open_trades.values())),
        }

    def get_open_trades(self) -> list[Trade]:
        return list(self._open_trades.values())

    def get_trade_history(self) -> list[Trade]:
        return self._db.get_all_trades()

    def get_portfolio_history(self) -> list[dict]:
        return self._db.get_portfolio_history()
