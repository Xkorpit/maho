"""Discord webhook notification sender."""

from __future__ import annotations

import aiohttp
from loguru import logger

from crypto_bot.core.models import Order, Signal, Trade


class DiscordNotifier:
    """Send trading notifications via Discord webhook."""

    def __init__(self, webhook_url: str) -> None:
        self._webhook_url = webhook_url

    async def _send_message(self, content: str | None = None, embed: dict | None = None) -> bool:
        """Send a message via Discord webhook."""
        payload: dict = {}
        if content:
            payload["content"] = content
        if embed:
            payload["embeds"] = [embed]

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(self._webhook_url, json=payload) as resp:
                    if resp.status in (200, 204):
                        return True
                    body = await resp.text()
                    logger.warning("Discord API error {}: {}", resp.status, body)
                    return False
        except aiohttp.ClientError as e:
            logger.warning("Discord send failed: {}", e)
            return False

    async def send_signal(self, signal: Signal) -> None:
        color = {"buy": 0x00FF00, "sell": 0xFF0000, "hold": 0x808080}.get(
            signal.signal_type.value, 0x808080
        )
        embed = {
            "title": f"Signal: {signal.signal_type.value.upper()}",
            "color": color,
            "fields": [
                {"name": "Symbol", "value": signal.symbol, "inline": True},
                {"name": "Strategy", "value": signal.strategy_name, "inline": True},
                {"name": "Price", "value": f"${signal.price:,.2f}", "inline": True},
                {"name": "Confidence", "value": f"{signal.confidence:.0%}", "inline": True},
            ],
            "timestamp": signal.timestamp.isoformat(),
        }
        await self._send_message(embed=embed)

    async def send_trade_open(self, trade: Trade, order: Order) -> None:
        embed = {
            "title": "Trade Opened",
            "color": 0x00FF00,
            "fields": [
                {"name": "Symbol", "value": trade.symbol, "inline": True},
                {"name": "Entry Price", "value": f"${trade.entry_price:,.2f}", "inline": True},
                {"name": "Amount", "value": f"{trade.amount:.6f}", "inline": True},
                {"name": "Stop Loss", "value": f"${trade.stop_loss:,.2f}" if trade.stop_loss else "N/A", "inline": True},
                {"name": "Take Profit", "value": f"${trade.take_profit:,.2f}" if trade.take_profit else "N/A", "inline": True},
                {"name": "Strategy", "value": trade.strategy_name, "inline": True},
            ],
        }
        await self._send_message(embed=embed)

    async def send_trade_close(self, trade: Trade) -> None:
        pnl = trade.profit_pct or 0
        color = 0x00FF00 if pnl > 0 else 0xFF0000
        embed = {
            "title": "Trade Closed",
            "color": color,
            "fields": [
                {"name": "Symbol", "value": trade.symbol, "inline": True},
                {"name": "Entry", "value": f"${trade.entry_price:,.2f}", "inline": True},
                {"name": "Exit", "value": f"${trade.exit_price:,.2f}" if trade.exit_price else "N/A", "inline": True},
                {"name": "PnL", "value": f"{pnl:+.2f}%", "inline": True},
                {"name": "Reason", "value": trade.metadata.get("close_reason", "unknown"), "inline": True},
            ],
        }
        await self._send_message(embed=embed)

    async def send_error(self, error: str) -> None:
        embed = {
            "title": "Bot Error",
            "color": 0xFF8C00,
            "description": f"```{error}```",
        }
        await self._send_message(embed=embed)
