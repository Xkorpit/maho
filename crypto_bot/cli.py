"""Command-line interface for the crypto trading bot."""

from __future__ import annotations

import asyncio
import signal
import sys
from pathlib import Path

import click
from loguru import logger
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from config.settings import get_settings, reset_settings
from crypto_bot.utils.logger import setup_logger

console = Console()


@click.group()
@click.option("--env-file", default=".env", help="Path to .env file")
def cli(env_file: str) -> None:
    """Crypto Trading Bot - Professional cryptocurrency trading solution."""
    if Path(env_file).exists():
        import dotenv
        dotenv.load_dotenv(env_file)
    reset_settings()


@cli.command()
@click.option("--symbols", "-s", multiple=True, default=["BTC/USDT", "ETH/USDT"])
@click.option("--timeframe", "-t", default="1h", help="Candle timeframe")
@click.option("--strategy", "-S", default="combined",
              type=click.Choice(["rsi", "macd", "bollinger", "combined"]))
@click.option("--interval", "-i", default=60, help="Trading cycle interval in seconds")
def trade(symbols: tuple[str, ...], timeframe: str, strategy: str, interval: int) -> None:
    """Start the trading bot."""
    settings = get_settings()
    setup_logger(settings.log_level)

    console.print(Panel.fit(
        "[bold cyan]Crypto Trading Bot[/bold cyan]\n"
        f"Mode: [yellow]{settings.trading.mode}[/yellow]\n"
        f"Symbols: [green]{', '.join(symbols)}[/green]\n"
        f"Strategy: [green]{strategy}[/green]\n"
        f"Timeframe: [green]{timeframe}[/green]\n"
        f"Interval: [green]{interval}s[/green]",
        title="Starting Bot",
        border_style="cyan",
    ))

    strategies = _get_strategies(strategy)
    asyncio.run(_run_trading(list(symbols), strategies, timeframe, interval, settings))


async def _run_trading(
    symbols: list[str],
    strategies: list,
    timeframe: str,
    interval: int,
    settings: object,
) -> None:
    """Run the trading loop."""
    from crypto_bot.core.trading_engine import TradingEngine

    engine = TradingEngine(
        strategies=strategies,
        symbols=symbols,
        timeframe=timeframe,
    )

    # Setup notifications
    _setup_notifications(engine)

    stop_event = asyncio.Event()

    def signal_handler() -> None:
        console.print("\n[yellow]Shutting down gracefully...[/yellow]")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, signal_handler)
        except NotImplementedError:
            pass  # Windows

    try:
        await engine.start()
        console.print("[green]Bot is running! Press Ctrl+C to stop.[/green]\n")

        while not stop_event.is_set():
            try:
                signals = await engine.run_cycle()
                for sig in signals:
                    if sig.is_actionable:
                        emoji = "\U0001f7e2" if sig.signal_type.value == "buy" else "\U0001f534"
                        console.print(
                            f"  {emoji} {sig.signal_type.value.upper()} {sig.symbol} "
                            f"@ ${sig.price:,.2f} ({sig.strategy_name}, "
                            f"confidence: {sig.confidence:.0%})"
                        )
            except Exception as e:
                logger.error("Cycle error: {}", e)

            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass
    finally:
        await engine.stop()
        console.print("[green]Bot stopped.[/green]")


@cli.command()
@click.option("--symbols", "-s", multiple=True, default=["BTC/USDT"])
@click.option("--timeframe", "-t", default="1h")
@click.option("--strategy", "-S", default="combined",
              type=click.Choice(["rsi", "macd", "bollinger", "combined"]))
@click.option("--days", "-d", default=30, help="Number of days for backtest")
@click.option("--initial-balance", default=10000.0, help="Initial balance for backtest")
@click.option("--stake-pct", default=10.0, help="Percentage of balance per trade")
def backtest(
    symbols: tuple[str, ...],
    timeframe: str,
    strategy: str,
    days: int,
    initial_balance: float,
    stake_pct: float,
) -> None:
    """Run a backtest on historical data."""
    settings = get_settings()
    setup_logger(settings.log_level)

    console.print(Panel.fit(
        f"Strategy: [green]{strategy}[/green]\n"
        f"Symbols: [green]{', '.join(symbols)}[/green]\n"
        f"Period: [green]{days} days[/green]\n"
        f"Balance: [green]${initial_balance:,.2f}[/green]",
        title="Backtesting",
        border_style="cyan",
    ))

    strategies_list = _get_strategies(strategy)
    asyncio.run(_run_backtest(
        list(symbols), strategies_list, timeframe, days, initial_balance, stake_pct, settings
    ))


async def _run_backtest(
    symbols: list[str],
    strategies: list,
    timeframe: str,
    days: int,
    initial_balance: float,
    stake_pct: float,
    settings: object,
) -> None:
    """Run backtest."""
    from crypto_bot.backtesting.engine import BacktestEngine
    from crypto_bot.core.exchange import BinanceExchange

    exchange = BinanceExchange()
    try:
        await exchange.connect()
    except Exception as e:
        console.print(f"[red]Cannot connect to Binance: {e}[/red]")
        return

    # Calculate 'since' timestamp
    import time
    since = int((time.time() - days * 86400) * 1000)

    # Map timeframe to candle limit
    tf_hours = {"1m": 1/60, "5m": 5/60, "15m": 0.25, "1h": 1, "4h": 4, "1d": 24}
    hours_per_candle = tf_hours.get(timeframe, 1)
    limit = min(int(days * 24 / hours_per_candle), 1000)

    bt_engine = BacktestEngine(
        initial_balance=initial_balance,
        commission_pct=0.1,
        stop_loss_pct=settings.risk.stop_loss_pct if hasattr(settings, 'risk') else 2.0,
        take_profit_pct=settings.risk.take_profit_pct if hasattr(settings, 'risk') else 5.0,
        stake_pct=stake_pct,
    )

    for symbol in symbols:
        console.print(f"\n[cyan]Backtesting {symbol}...[/cyan]")
        try:
            candles = await exchange.get_candles(symbol, timeframe=timeframe, limit=limit, since=since)
            if not candles:
                console.print(f"[yellow]No data for {symbol}[/yellow]")
                continue

            console.print(f"  Loaded {len(candles)} candles")

            for strat in strategies:
                result = bt_engine.run(strat, candles, symbol=symbol, timeframe=timeframe)
                console.print(result.summary())

        except Exception as e:
            console.print(f"[red]Error backtesting {symbol}: {e}[/red]")

    await exchange.disconnect()


@cli.command()
@click.option("--host", default="127.0.0.1")
@click.option("--port", default=8080)
def dashboard(host: str, port: int) -> None:
    """Launch the web dashboard."""
    import uvicorn

    from crypto_bot.core.database import Database
    from crypto_bot.dashboard.app import create_app

    settings = get_settings()
    setup_logger(settings.log_level)

    db = Database(settings.database_url)
    app = create_app(db)

    console.print(Panel.fit(
        f"URL: [cyan]http://{host}:{port}[/cyan]",
        title="Dashboard",
        border_style="cyan",
    ))

    uvicorn.run(app, host=host, port=port, log_level="info")


@cli.command()
def status() -> None:
    """Show bot configuration and status."""
    settings = get_settings()

    table = Table(title="Bot Configuration", border_style="cyan")
    table.add_column("Setting", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Trading Mode", settings.trading.mode)
    table.add_row("Binance Testnet", str(settings.binance.testnet))
    table.add_row("API Key", settings.binance.api_key[:8] + "..." if settings.binance.api_key else "Not set")
    table.add_row("Quote Currency", settings.default_quote_currency)
    table.add_row("Max Open Trades", str(settings.max_open_trades))
    table.add_row("Stake Amount", f"${settings.stake_amount:,.2f}")
    table.add_row("Stop Loss", f"{settings.risk.stop_loss_pct}%")
    table.add_row("Take Profit", f"{settings.risk.take_profit_pct}%")
    table.add_row("Trailing Stop", f"{settings.risk.trailing_stop_pct}%")
    table.add_row("Max Drawdown", f"{settings.risk.max_drawdown_pct}%")
    table.add_row("Telegram", "Configured" if settings.notifications.telegram_bot_token else "Not set")
    table.add_row("Discord", "Configured" if settings.notifications.discord_webhook_url else "Not set")

    console.print(table)


def _get_strategies(name: str) -> list:
    """Get strategy instances by name."""
    from crypto_bot.strategies.bollinger_strategy import BollingerStrategy
    from crypto_bot.strategies.combined_strategy import CombinedStrategy
    from crypto_bot.strategies.macd_strategy import MACDStrategy
    from crypto_bot.strategies.rsi_strategy import RSIStrategy

    strategy_map = {
        "rsi": [RSIStrategy()],
        "macd": [MACDStrategy()],
        "bollinger": [BollingerStrategy()],
        "combined": [CombinedStrategy()],
    }
    return strategy_map.get(name, [CombinedStrategy()])


def _setup_notifications(engine: object) -> None:
    """Setup notification channels based on settings."""
    settings = get_settings()

    if settings.notifications.telegram_bot_token and settings.notifications.telegram_chat_id:
        from crypto_bot.notifications.telegram import TelegramNotifier
        notifier = TelegramNotifier(
            bot_token=settings.notifications.telegram_bot_token,
            chat_id=settings.notifications.telegram_chat_id,
        )
        engine.add_notifier(notifier)
        logger.info("Telegram notifications enabled")

    if settings.notifications.discord_webhook_url:
        from crypto_bot.notifications.discord import DiscordNotifier
        notifier = DiscordNotifier(webhook_url=settings.notifications.discord_webhook_url)
        engine.add_notifier(notifier)
        logger.info("Discord notifications enabled")


def main() -> None:
    """Entry point."""
    cli()


if __name__ == "__main__":
    main()
