"""Application settings loaded from environment variables."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BinanceSettings(BaseSettings):
    """Binance exchange configuration."""

    model_config = SettingsConfigDict(env_prefix="BINANCE_")

    api_key: str = ""
    api_secret: str = ""
    testnet: bool = True


class TradingSettings(BaseSettings):
    """Trading configuration."""

    model_config = SettingsConfigDict(env_prefix="TRADING_")

    mode: Literal["live", "paper"] = "paper"


class RiskSettings(BaseSettings):
    """Risk management configuration."""

    max_drawdown_pct: float = Field(default=10.0, ge=0.1, le=50.0)
    stop_loss_pct: float = Field(default=2.0, ge=0.1, le=20.0)
    take_profit_pct: float = Field(default=5.0, ge=0.5, le=100.0)
    trailing_stop_pct: float = Field(default=1.0, ge=0.1, le=10.0)


class NotificationSettings(BaseSettings):
    """Notification configuration."""

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    discord_webhook_url: str = ""


class DashboardSettings(BaseSettings):
    """Dashboard configuration."""

    model_config = SettingsConfigDict(env_prefix="DASHBOARD_")

    host: str = "127.0.0.1"
    port: int = 8080
    secret_key: str = "change_this_to_a_random_string"


class AppSettings(BaseSettings):
    """Main application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Sub-settings
    binance: BinanceSettings = Field(default_factory=BinanceSettings)
    trading: TradingSettings = Field(default_factory=TradingSettings)
    risk: RiskSettings = Field(default_factory=RiskSettings)
    notifications: NotificationSettings = Field(default_factory=NotificationSettings)
    dashboard: DashboardSettings = Field(default_factory=DashboardSettings)

    # General
    default_quote_currency: str = "USDT"
    max_open_trades: int = Field(default=5, ge=1, le=50)
    stake_amount: float = Field(default=100.0, ge=1.0)
    database_url: str = "sqlite+aiosqlite:///data/trading.db"
    log_level: str = "INFO"

    # Paths
    base_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent)


_settings: AppSettings | None = None


def get_settings() -> AppSettings:
    """Get or create application settings (singleton)."""
    global _settings
    if _settings is None:
        _settings = AppSettings()
    return _settings


def reset_settings() -> None:
    """Reset settings (useful for testing)."""
    global _settings
    _settings = None
