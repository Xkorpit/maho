"""Backtesting engine for strategy evaluation."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from loguru import logger

from crypto_bot.core.models import Candle, Side, Signal, SignalType, Trade, TradeStatus
from crypto_bot.indicators.technical import candles_to_dataframe
from crypto_bot.strategies.base import BaseStrategy


@dataclass
class BacktestResult:
    """Result of a backtest run."""

    strategy_name: str
    symbol: str
    timeframe: str
    start_date: str
    end_date: str
    initial_balance: float
    final_balance: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    total_profit_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float
    avg_trade_duration_hours: float
    best_trade_pct: float
    worst_trade_pct: float
    avg_win_pct: float
    avg_loss_pct: float
    profit_factor: float
    trades: list[Trade] = field(default_factory=list)
    equity_curve: list[float] = field(default_factory=list)

    def summary(self) -> str:
        """Return formatted summary string."""
        return (
            f"\n{'='*60}\n"
            f"  BACKTEST RESULTS: {self.strategy_name}\n"
            f"{'='*60}\n"
            f"  Symbol: {self.symbol} | Timeframe: {self.timeframe}\n"
            f"  Period: {self.start_date} -> {self.end_date}\n"
            f"{'─'*60}\n"
            f"  Initial Balance:   ${self.initial_balance:,.2f}\n"
            f"  Final Balance:     ${self.final_balance:,.2f}\n"
            f"  Total Profit:      {self.total_profit_pct:+.2f}%\n"
            f"{'─'*60}\n"
            f"  Total Trades:      {self.total_trades}\n"
            f"  Win Rate:          {self.win_rate:.1f}%\n"
            f"  Winning Trades:    {self.winning_trades}\n"
            f"  Losing Trades:     {self.losing_trades}\n"
            f"{'─'*60}\n"
            f"  Max Drawdown:      {self.max_drawdown_pct:.2f}%\n"
            f"  Sharpe Ratio:      {self.sharpe_ratio:.2f}\n"
            f"  Profit Factor:     {self.profit_factor:.2f}\n"
            f"{'─'*60}\n"
            f"  Best Trade:        {self.best_trade_pct:+.2f}%\n"
            f"  Worst Trade:       {self.worst_trade_pct:+.2f}%\n"
            f"  Avg Win:           {self.avg_win_pct:+.2f}%\n"
            f"  Avg Loss:          {self.avg_loss_pct:+.2f}%\n"
            f"{'='*60}\n"
        )


class BacktestEngine:
    """Run backtests on historical data."""

    def __init__(
        self,
        initial_balance: float = 10000.0,
        commission_pct: float = 0.1,
        stop_loss_pct: float = 2.0,
        take_profit_pct: float = 5.0,
        stake_pct: float = 10.0,
    ) -> None:
        self.initial_balance = initial_balance
        self.commission_pct = commission_pct / 100
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        self.stake_pct = stake_pct / 100

    def run(
        self,
        strategy: BaseStrategy,
        candles: list[Candle],
        symbol: str = "BTC/USDT",
        timeframe: str = "1h",
    ) -> BacktestResult:
        """Run backtest with given strategy and candle data."""
        df = candles_to_dataframe(candles)
        if len(df) < strategy.required_candles():
            logger.warning(
                "Not enough data for backtest. Need {} candles, got {}",
                strategy.required_candles(),
                len(df),
            )
            return self._empty_result(strategy.name, symbol, timeframe)

        balance = self.initial_balance
        equity_curve = [balance]
        trades: list[Trade] = []
        current_trade: Trade | None = None
        peak_balance = balance

        required = strategy.required_candles()

        for i in range(required, len(df)):
            window = df.iloc[:i + 1].copy()
            current_price = float(window["close"].iloc[-1])
            current_time = window.index[-1]

            # Check stop loss / take profit on open trade
            if current_trade is not None:
                should_close = False
                close_reason = ""

                if current_trade.stop_loss and current_price <= current_trade.stop_loss:
                    should_close = True
                    close_reason = "stop_loss"
                elif current_trade.take_profit and current_price >= current_trade.take_profit:
                    should_close = True
                    close_reason = "take_profit"

                if should_close:
                    # Close trade
                    commission = current_trade.amount * current_price * self.commission_pct
                    pnl = (current_price - current_trade.entry_price) * current_trade.amount
                    balance += pnl - commission

                    current_trade.exit_price = current_price
                    current_trade.exit_time = current_time if isinstance(current_time, datetime) else datetime.now(timezone.utc)
                    current_trade.status = TradeStatus.CLOSED
                    current_trade.fee_total += commission
                    current_trade.metadata["close_reason"] = close_reason
                    trades.append(current_trade)
                    current_trade = None

            # Get strategy signal
            signal = strategy.analyze(window, symbol)

            if signal.signal_type == SignalType.BUY and current_trade is None:
                # Open new trade
                stake = balance * self.stake_pct
                if stake < 1.0:
                    equity_curve.append(balance)
                    continue

                amount = stake / current_price
                commission = stake * self.commission_pct
                balance -= commission

                stop_loss = current_price * (1 - self.stop_loss_pct / 100)
                take_profit = current_price * (1 + self.take_profit_pct / 100)

                current_trade = Trade(
                    id=str(uuid.uuid4()),
                    symbol=symbol,
                    side=Side.BUY,
                    status=TradeStatus.OPEN,
                    entry_price=current_price,
                    amount=amount,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    entry_time=current_time if isinstance(current_time, datetime) else datetime.now(timezone.utc),
                    strategy_name=strategy.name,
                    fee_total=commission,
                )

            elif signal.signal_type == SignalType.SELL and current_trade is not None:
                # Close trade on sell signal
                commission = current_trade.amount * current_price * self.commission_pct
                pnl = (current_price - current_trade.entry_price) * current_trade.amount
                balance += pnl - commission

                current_trade.exit_price = current_price
                current_trade.exit_time = current_time if isinstance(current_time, datetime) else datetime.now(timezone.utc)
                current_trade.status = TradeStatus.CLOSED
                current_trade.fee_total += commission
                current_trade.metadata["close_reason"] = "signal"
                trades.append(current_trade)
                current_trade = None

            # Update equity curve
            if current_trade:
                unrealized = (current_price - current_trade.entry_price) * current_trade.amount
                equity_curve.append(balance + unrealized)
            else:
                equity_curve.append(balance)

        # Close any open trade at the end
        if current_trade is not None:
            final_price = float(df["close"].iloc[-1])
            pnl = (final_price - current_trade.entry_price) * current_trade.amount
            commission = current_trade.amount * final_price * self.commission_pct
            balance += pnl - commission

            current_trade.exit_price = final_price
            current_trade.exit_time = df.index[-1] if isinstance(df.index[-1], datetime) else datetime.now(timezone.utc)
            current_trade.status = TradeStatus.CLOSED
            current_trade.fee_total += commission
            current_trade.metadata["close_reason"] = "end_of_data"
            trades.append(current_trade)

        return self._compute_result(
            strategy.name, symbol, timeframe, df, trades, equity_curve, balance
        )

    def _compute_result(
        self,
        strategy_name: str,
        symbol: str,
        timeframe: str,
        df: pd.DataFrame,
        trades: list[Trade],
        equity_curve: list[float],
        final_balance: float,
    ) -> BacktestResult:
        """Compute backtest statistics."""
        winning = [t for t in trades if t.profit_pct is not None and t.profit_pct > 0]
        losing = [t for t in trades if t.profit_pct is not None and t.profit_pct <= 0]

        win_pcts = [t.profit_pct for t in winning if t.profit_pct is not None]
        loss_pcts = [t.profit_pct for t in losing if t.profit_pct is not None]
        all_pcts = [t.profit_pct for t in trades if t.profit_pct is not None]

        # Max drawdown from equity curve
        max_drawdown = 0.0
        peak = equity_curve[0] if equity_curve else self.initial_balance
        for val in equity_curve:
            if val > peak:
                peak = val
            dd = (peak - val) / peak * 100 if peak > 0 else 0
            max_drawdown = max(max_drawdown, dd)

        # Sharpe ratio (annualized, assuming hourly data)
        if len(equity_curve) > 1:
            returns = np.diff(equity_curve) / equity_curve[:-1]
            if np.std(returns) > 0:
                sharpe = np.mean(returns) / np.std(returns) * np.sqrt(8760)  # hourly -> annual
            else:
                sharpe = 0.0
        else:
            sharpe = 0.0

        # Profit factor
        total_gains = sum(win_pcts) if win_pcts else 0
        total_losses = abs(sum(loss_pcts)) if loss_pcts else 0
        profit_factor = total_gains / total_losses if total_losses > 0 else 0.0

        # Avg trade duration
        durations = []
        for t in trades:
            if t.entry_time and t.exit_time:
                dur = (t.exit_time - t.entry_time).total_seconds() / 3600
                durations.append(dur)

        start_date = str(df.index[0]) if len(df) > 0 else ""
        end_date = str(df.index[-1]) if len(df) > 0 else ""

        return BacktestResult(
            strategy_name=strategy_name,
            symbol=symbol,
            timeframe=timeframe,
            start_date=start_date,
            end_date=end_date,
            initial_balance=self.initial_balance,
            final_balance=final_balance,
            total_trades=len(trades),
            winning_trades=len(winning),
            losing_trades=len(losing),
            win_rate=(len(winning) / len(trades) * 100) if trades else 0.0,
            total_profit_pct=((final_balance - self.initial_balance) / self.initial_balance) * 100,
            max_drawdown_pct=max_drawdown,
            sharpe_ratio=float(sharpe),
            avg_trade_duration_hours=float(np.mean(durations)) if durations else 0.0,
            best_trade_pct=max(all_pcts) if all_pcts else 0.0,
            worst_trade_pct=min(all_pcts) if all_pcts else 0.0,
            avg_win_pct=float(np.mean(win_pcts)) if win_pcts else 0.0,
            avg_loss_pct=float(np.mean(loss_pcts)) if loss_pcts else 0.0,
            profit_factor=profit_factor,
            trades=trades,
            equity_curve=equity_curve,
        )

    def _empty_result(
        self, strategy_name: str, symbol: str, timeframe: str
    ) -> BacktestResult:
        return BacktestResult(
            strategy_name=strategy_name,
            symbol=symbol,
            timeframe=timeframe,
            start_date="",
            end_date="",
            initial_balance=self.initial_balance,
            final_balance=self.initial_balance,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0.0,
            total_profit_pct=0.0,
            max_drawdown_pct=0.0,
            sharpe_ratio=0.0,
            avg_trade_duration_hours=0.0,
            best_trade_pct=0.0,
            worst_trade_pct=0.0,
            avg_win_pct=0.0,
            avg_loss_pct=0.0,
            profit_factor=0.0,
        )
