"""Binance exchange interface using ccxt."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

import ccxt.async_support as ccxt
from loguru import logger

from config.settings import AppSettings, get_settings
from crypto_bot.core.exceptions import (
    ExchangeConnectionError,
    InsufficientBalanceError,
    InvalidSymbolError,
    OrderError,
)
from crypto_bot.core.models import (
    Balance,
    Candle,
    Order,
    OrderStatus,
    OrderType,
    Side,
    Ticker,
)


class BinanceExchange:
    """Async Binance exchange wrapper."""

    def __init__(self, settings: AppSettings | None = None) -> None:
        self._settings = settings or get_settings()
        self._exchange: ccxt.binance | None = None
        self._markets_loaded = False

    async def connect(self) -> None:
        """Initialize connection to Binance."""
        try:
            config: dict[str, Any] = {
                "apiKey": self._settings.binance.api_key,
                "secret": self._settings.binance.api_secret,
                "enableRateLimit": True,
                "options": {
                    "defaultType": "spot",
                    "adjustForTimeDifference": True,
                },
            }

            if self._settings.binance.testnet:
                config["sandbox"] = True

            self._exchange = ccxt.binance(config)

            await self._exchange.load_markets()
            self._markets_loaded = True
            logger.info(
                "Connected to Binance{}", " (testnet)" if self._settings.binance.testnet else ""
            )
        except ccxt.NetworkError as e:
            raise ExchangeConnectionError(f"Network error connecting to Binance: {e}") from e
        except ccxt.ExchangeError as e:
            raise ExchangeConnectionError(f"Exchange error connecting to Binance: {e}") from e

    async def disconnect(self) -> None:
        """Close exchange connection."""
        if self._exchange:
            await self._exchange.close()
            self._exchange = None
            self._markets_loaded = False
            logger.info("Disconnected from Binance")

    @property
    def exchange(self) -> ccxt.binance:
        if self._exchange is None:
            raise ExchangeConnectionError("Not connected to exchange. Call connect() first.")
        return self._exchange

    def _validate_symbol(self, symbol: str) -> None:
        """Validate that a symbol exists on the exchange."""
        if not self._markets_loaded:
            raise ExchangeConnectionError("Markets not loaded. Call connect() first.")
        if symbol not in self.exchange.markets:
            raise InvalidSymbolError(f"Symbol {symbol} not found on Binance")

    async def get_ticker(self, symbol: str) -> Ticker:
        """Get current ticker for a symbol."""
        self._validate_symbol(symbol)
        try:
            data = await self.exchange.fetch_ticker(symbol)
            return Ticker(
                symbol=symbol,
                bid=float(data.get("bid", 0) or 0),
                ask=float(data.get("ask", 0) or 0),
                last=float(data.get("last", 0) or 0),
                volume_24h=float(data.get("baseVolume", 0) or 0),
                change_24h_pct=float(data.get("percentage", 0) or 0),
                timestamp=datetime.now(timezone.utc),
            )
        except ccxt.BaseError as e:
            raise OrderError(f"Failed to fetch ticker for {symbol}: {e}") from e

    async def get_candles(
        self,
        symbol: str,
        timeframe: str = "1h",
        limit: int = 100,
        since: int | None = None,
    ) -> list[Candle]:
        """Fetch OHLCV candles."""
        self._validate_symbol(symbol)
        try:
            ohlcv = await self.exchange.fetch_ohlcv(
                symbol, timeframe=timeframe, limit=limit, since=since
            )
            candles = []
            for row in ohlcv:
                candles.append(
                    Candle(
                        timestamp=datetime.fromtimestamp(row[0] / 1000, tz=timezone.utc),
                        open=float(row[1]),
                        high=float(row[2]),
                        low=float(row[3]),
                        close=float(row[4]),
                        volume=float(row[5]),
                    )
                )
            return candles
        except ccxt.BaseError as e:
            raise OrderError(f"Failed to fetch candles for {symbol}: {e}") from e

    async def get_balances(self) -> list[Balance]:
        """Fetch account balances."""
        try:
            data = await self.exchange.fetch_balance()
            balances = []
            for asset, info in data.get("total", {}).items():
                total = float(info) if info else 0.0
                if total > 0:
                    free = float(data.get("free", {}).get(asset, 0) or 0)
                    locked = float(data.get("used", {}).get(asset, 0) or 0)
                    balances.append(Balance(asset=asset, free=free, locked=locked))
            return balances
        except ccxt.BaseError as e:
            raise OrderError(f"Failed to fetch balances: {e}") from e

    async def get_balance(self, asset: str) -> Balance:
        """Get balance for a specific asset."""
        balances = await self.get_balances()
        for b in balances:
            if b.asset == asset:
                return b
        return Balance(asset=asset, free=0.0, locked=0.0)

    async def place_market_order(self, symbol: str, side: Side, amount: float) -> Order:
        """Place a market order."""
        self._validate_symbol(symbol)
        order_id = str(uuid.uuid4())

        try:
            if side == Side.BUY:
                result = await self.exchange.create_market_buy_order(symbol, amount)
            else:
                result = await self.exchange.create_market_sell_order(symbol, amount)

            return Order(
                id=order_id,
                symbol=symbol,
                side=side,
                order_type=OrderType.MARKET,
                amount=amount,
                status=OrderStatus.FILLED,
                filled_amount=float(result.get("filled", amount)),
                filled_price=float(result.get("average", 0) or result.get("price", 0) or 0),
                fee=self._extract_fee(result),
                exchange_order_id=str(result.get("id", "")),
                timestamp=datetime.now(timezone.utc),
            )
        except ccxt.InsufficientFunds as e:
            raise InsufficientBalanceError(f"Insufficient balance for {side.value} {symbol}: {e}") from e
        except ccxt.BaseError as e:
            raise OrderError(f"Failed to place market order: {e}") from e

    async def place_limit_order(
        self, symbol: str, side: Side, amount: float, price: float
    ) -> Order:
        """Place a limit order."""
        self._validate_symbol(symbol)
        order_id = str(uuid.uuid4())

        try:
            if side == Side.BUY:
                result = await self.exchange.create_limit_buy_order(symbol, amount, price)
            else:
                result = await self.exchange.create_limit_sell_order(symbol, amount, price)

            return Order(
                id=order_id,
                symbol=symbol,
                side=side,
                order_type=OrderType.LIMIT,
                amount=amount,
                price=price,
                status=OrderStatus.OPEN,
                exchange_order_id=str(result.get("id", "")),
                timestamp=datetime.now(timezone.utc),
            )
        except ccxt.InsufficientFunds as e:
            raise InsufficientBalanceError(f"Insufficient balance: {e}") from e
        except ccxt.BaseError as e:
            raise OrderError(f"Failed to place limit order: {e}") from e

    async def cancel_order(self, symbol: str, exchange_order_id: str) -> bool:
        """Cancel an open order."""
        try:
            await self.exchange.cancel_order(exchange_order_id, symbol)
            logger.info("Cancelled order {} on {}", exchange_order_id, symbol)
            return True
        except ccxt.OrderNotFound:
            logger.warning("Order {} not found for cancellation", exchange_order_id)
            return False
        except ccxt.BaseError as e:
            raise OrderError(f"Failed to cancel order: {e}") from e

    async def get_order_status(self, symbol: str, exchange_order_id: str) -> OrderStatus:
        """Check the status of an order."""
        try:
            result = await self.exchange.fetch_order(exchange_order_id, symbol)
            status_map = {
                "open": OrderStatus.OPEN,
                "closed": OrderStatus.FILLED,
                "canceled": OrderStatus.CANCELLED,
                "cancelled": OrderStatus.CANCELLED,
                "expired": OrderStatus.CANCELLED,
            }
            return status_map.get(result.get("status", ""), OrderStatus.PENDING)
        except ccxt.BaseError as e:
            raise OrderError(f"Failed to fetch order status: {e}") from e

    async def get_available_symbols(self) -> list[str]:
        """Get list of available trading symbols."""
        if not self._markets_loaded:
            raise ExchangeConnectionError("Markets not loaded.")
        return list(self.exchange.markets.keys())

    def _extract_fee(self, order_result: dict[str, Any]) -> float:
        """Extract fee from order result."""
        fee_info = order_result.get("fee")
        if fee_info and fee_info.get("cost"):
            return float(fee_info["cost"])
        fees = order_result.get("fees", [])
        total_fee = 0.0
        for f in fees:
            if f.get("cost"):
                total_fee += float(f["cost"])
        return total_fee


class PaperExchange:
    """Simulated exchange for paper trading."""

    def __init__(self, initial_balance: float = 10000.0, quote_currency: str = "USDT") -> None:
        self._balances: dict[str, Balance] = {
            quote_currency: Balance(asset=quote_currency, free=initial_balance, locked=0.0)
        }
        self._quote = quote_currency
        self._orders: list[Order] = []
        self._last_prices: dict[str, float] = {}
        self._real_exchange: BinanceExchange | None = None

    async def connect(self, real_exchange: BinanceExchange | None = None) -> None:
        """Connect paper exchange, optionally with real price feed."""
        self._real_exchange = real_exchange
        if real_exchange:
            logger.info("Paper exchange connected with live price feed")
        else:
            logger.info("Paper exchange connected (standalone mode)")

    async def disconnect(self) -> None:
        """Disconnect paper exchange."""
        logger.info("Paper exchange disconnected")

    async def get_ticker(self, symbol: str) -> Ticker:
        """Get ticker - uses real exchange if available."""
        if self._real_exchange:
            return await self._real_exchange.get_ticker(symbol)
        price = self._last_prices.get(symbol, 0.0)
        return Ticker(
            symbol=symbol,
            bid=price * 0.999,
            ask=price * 1.001,
            last=price,
            volume_24h=0.0,
            change_24h_pct=0.0,
        )

    async def get_candles(
        self,
        symbol: str,
        timeframe: str = "1h",
        limit: int = 100,
        since: int | None = None,
    ) -> list[Candle]:
        """Get candles from real exchange."""
        if self._real_exchange:
            return await self._real_exchange.get_candles(symbol, timeframe, limit, since)
        return []

    async def get_balances(self) -> list[Balance]:
        return list(self._balances.values())

    async def get_balance(self, asset: str) -> Balance:
        return self._balances.get(asset, Balance(asset=asset, free=0.0, locked=0.0))

    async def place_market_order(self, symbol: str, side: Side, amount: float) -> Order:
        """Simulate a market order."""
        ticker = await self.get_ticker(symbol)
        price = ticker.last if ticker.last > 0 else ticker.ask

        base, quote = symbol.split("/")
        cost = amount * price
        fee = cost * 0.001  # 0.1% fee simulation

        if side == Side.BUY:
            quote_balance = self._balances.get(quote, Balance(asset=quote, free=0.0, locked=0.0))
            if quote_balance.free < cost + fee:
                raise InsufficientBalanceError(
                    f"Need {cost + fee:.2f} {quote} but only have {quote_balance.free:.2f}"
                )
            quote_balance.free -= cost + fee
            self._balances[quote] = quote_balance

            base_balance = self._balances.get(base, Balance(asset=base, free=0.0, locked=0.0))
            base_balance = Balance(
                asset=base, free=base_balance.free + amount, locked=base_balance.locked
            )
            self._balances[base] = base_balance
        else:
            base_balance = self._balances.get(base, Balance(asset=base, free=0.0, locked=0.0))
            if base_balance.free < amount:
                raise InsufficientBalanceError(
                    f"Need {amount} {base} but only have {base_balance.free}"
                )
            base_balance = Balance(
                asset=base, free=base_balance.free - amount, locked=base_balance.locked
            )
            self._balances[base] = base_balance

            quote_balance = self._balances.get(quote, Balance(asset=quote, free=0.0, locked=0.0))
            quote_balance = Balance(
                asset=quote, free=quote_balance.free + cost - fee, locked=quote_balance.locked
            )
            self._balances[quote] = quote_balance

        self._last_prices[symbol] = price

        order = Order(
            id=str(uuid.uuid4()),
            symbol=symbol,
            side=side,
            order_type=OrderType.MARKET,
            amount=amount,
            price=price,
            status=OrderStatus.FILLED,
            filled_amount=amount,
            filled_price=price,
            fee=fee,
            timestamp=datetime.now(timezone.utc),
        )
        self._orders.append(order)
        logger.info(
            "Paper {} {} {} @ {:.2f} (fee: {:.4f})",
            side.value.upper(),
            amount,
            symbol,
            price,
            fee,
        )
        return order

    async def place_limit_order(
        self, symbol: str, side: Side, amount: float, price: float
    ) -> Order:
        """Simulate limit order (fills immediately at given price for simplicity)."""
        self._last_prices[symbol] = price
        return await self.place_market_order(symbol, side, amount)

    async def cancel_order(self, symbol: str, exchange_order_id: str) -> bool:
        return True

    async def get_order_status(self, symbol: str, exchange_order_id: str) -> OrderStatus:
        return OrderStatus.FILLED
