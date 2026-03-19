"""FastAPI web dashboard for the trading bot."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path

from crypto_bot.core.database import Database
from crypto_bot.core.models import TradeStatus


def create_app(db: Database, engine_status_fn: Any = None) -> FastAPI:
    """Create the FastAPI dashboard application."""
    app = FastAPI(title="Crypto Trading Bot Dashboard", version="1.0.0")

    base_dir = Path(__file__).parent
    templates_dir = base_dir / "templates"
    static_dir = base_dir / "static"

    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    templates = Jinja2Templates(directory=str(templates_dir))

    @app.get("/", response_class=HTMLResponse)
    async def dashboard(request: Request) -> HTMLResponse:
        """Main dashboard page."""
        trades = db.get_all_trades()
        open_trades = [t for t in trades if t.status == TradeStatus.OPEN]
        closed_trades = [t for t in trades if t.status == TradeStatus.CLOSED]

        winners = [t for t in closed_trades if t.profit_pct and t.profit_pct > 0]
        win_rate = (len(winners) / len(closed_trades) * 100) if closed_trades else 0

        total_pnl = sum(t.profit_pct or 0 for t in closed_trades)

        portfolio = db.get_portfolio_history(limit=100)
        equity_values = [p["total_value_usdt"] for p in portfolio]
        equity_labels = [p["timestamp"][:16] for p in portfolio]

        status = engine_status_fn() if engine_status_fn else {"running": False}

        return templates.TemplateResponse(
            "dashboard.html",
            {
                "request": request,
                "open_trades": open_trades,
                "closed_trades": closed_trades[:50],
                "win_rate": win_rate,
                "total_pnl": total_pnl,
                "total_trades": len(closed_trades),
                "equity_values": equity_values,
                "equity_labels": equity_labels,
                "status": status,
            },
        )

    @app.get("/api/status")
    async def api_status() -> JSONResponse:
        """Get bot status as JSON."""
        status = engine_status_fn() if engine_status_fn else {"running": False}
        return JSONResponse(content=status)

    @app.get("/api/trades")
    async def api_trades() -> JSONResponse:
        """Get recent trades."""
        trades = db.get_all_trades()
        return JSONResponse(
            content=[
                {
                    "id": t.id,
                    "symbol": t.symbol,
                    "side": t.side.value,
                    "status": t.status.value,
                    "entry_price": t.entry_price,
                    "exit_price": t.exit_price,
                    "amount": t.amount,
                    "profit_pct": t.profit_pct,
                    "strategy": t.strategy_name,
                    "entry_time": t.entry_time.isoformat() if t.entry_time else None,
                    "exit_time": t.exit_time.isoformat() if t.exit_time else None,
                    "close_reason": t.metadata.get("close_reason", ""),
                }
                for t in trades[:100]
            ]
        )

    @app.get("/api/portfolio")
    async def api_portfolio() -> JSONResponse:
        """Get portfolio history."""
        history = db.get_portfolio_history()
        return JSONResponse(content=history)

    @app.get("/api/open-trades")
    async def api_open_trades() -> JSONResponse:
        """Get open trades."""
        trades = db.get_open_trades()
        return JSONResponse(
            content=[
                {
                    "id": t.id,
                    "symbol": t.symbol,
                    "entry_price": t.entry_price,
                    "amount": t.amount,
                    "stop_loss": t.stop_loss,
                    "take_profit": t.take_profit,
                    "strategy": t.strategy_name,
                    "entry_time": t.entry_time.isoformat() if t.entry_time else None,
                }
                for t in trades
            ]
        )

    return app
