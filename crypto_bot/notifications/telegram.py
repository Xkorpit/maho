"""Telegram notification sender."""

from __future__ import annotations

import aiohttp
from loguru import logger

from crypto_bot.core.models import Order, Signal, Trade


class TelegramNotifier:
    """Send trading notifications via Telegram bot."""

    def __init__(self, bot_token: str, chat_id: str) -> None:
        self._bot_token = bot_token
        self._chat_id = chat_id
        self._base_url = f"https://api.telegram.org/bot{bot_token}"

    async def _send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        """Send a message via Telegram."""
        url = f"{self._base_url}/sendMessage"
        payload = {
            "chat_id": self._chat_id,
            "text": text,
            "parse_mode": parse_mode,
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload) as resp:
                    if resp.status == 200:
                        return True
                    body = await resp.text()
                    logger.warning("Telegram API error {}: {}", resp.status, body)
                    return False
        except aiohttp.ClientError as e:
            logger.warning("Telegram send failed: {}", e)
            return False

    async def send_signal(self, signal: Signal) -> None:
        emoji = {"buy": "\U0001f7e2", "sell": "\U0001f534", "hold": "\u26aa"}.get(
            signal.signal_type.value, ""
        )
        text = (
            f"{emoji} <b>Signal: {signal.signal_type.value.upper()}</b>\n"
            f"\U0001f4b1 Symbol: <code>{signal.symbol}</code>\n"
            f"\U0001f4ca Strategy: {signal.strategy_name}\n"
            f"\U0001f4b0 Price: <code>${signal.price:,.2f}</code>\n"
            f"\U0001f3af Confidence: {signal.confidence:.0%}\n"
            f"\U0001f552 {signal.timestamp.strftime('%Y-%m-%d %H:%M UTC')}"
        )
        await self._send_message(text)

    async def send_trade_open(self, trade: Trade, order: Order) -> None:
        text = (
            f"\U0001f7e2 <b>Trade Opened</b>\n"
            f"\U0001f4b1 {trade.symbol}\n"
            f"\U0001f4b0 Entry: <code>${trade.entry_price:,.2f}</code>\n"
            f"\U0001f6d1 Stop Loss: <code>${trade.stop_loss:,.2f}</code>\n"
            f"\U0001f3af Take Profit: <code>${trade.take_profit:,.2f}</code>\n"
            f"\U0001f4e6 Amount: <code>{trade.amount:.6f}</code>\n"
            f"\U0001f4ca Strategy: {trade.strategy_name}"
        )
        await self._send_message(text)

    async def send_trade_close(self, trade: Trade) -> None:
        pnl = trade.profit_pct or 0
        emoji = "\U0001f4b0" if pnl > 0 else "\U0001f4b8"
        text = (
            f"{emoji} <b>Trade Closed</b>\n"
            f"\U0001f4b1 {trade.symbol}\n"
            f"\U0001f4b0 Entry: <code>${trade.entry_price:,.2f}</code>\n"
            f"\U0001f4b0 Exit: <code>${trade.exit_price:,.2f}</code>\n"
            f"\U0001f4c8 PnL: <code>{pnl:+.2f}%</code>\n"
            f"\U0001f4ca Strategy: {trade.strategy_name}\n"
            f"\U0001f4dd Reason: {trade.metadata.get('close_reason', 'unknown')}"
        )
        await self._send_message(text)

    async def send_error(self, error: str) -> None:
        text = f"\u26a0\ufe0f <b>Bot Error</b>\n<code>{error}</code>"
        await self._send_message(text)
