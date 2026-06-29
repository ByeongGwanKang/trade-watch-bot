from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = Field(default="development")
    tz: str = Field(default="Asia/Seoul")
    telegram_bot_token: str = Field(default="")
    database_url: str = Field(default="sqlite:///./trade_watch.db")
    market_data_provider: Literal["mock", "toss"] = Field(default="mock")

    kr_market_timezone: str = Field(default="Asia/Seoul")
    us_market_timezone: str = Field(default="America/New_York")
    kr_open_hour: int = Field(default=9)
    kr_open_minute: int = Field(default=5)
    kr_close_hour: int = Field(default=15)
    kr_close_minute: int = Field(default=35)
    us_open_hour: int = Field(default=9)
    us_open_minute: int = Field(default=35)
    us_close_hour: int = Field(default=16)
    us_close_minute: int = Field(default=5)

    skip_weekends: bool = Field(default=True)
    price_retry_attempts: int = Field(default=2)
    price_retry_delay_seconds: float = Field(default=0.5)

    toss_api_base_url: str = Field(default="https://openapi.tossinvest.com")
    toss_client_id: str | None = Field(default=None)
    toss_client_secret: str | None = Field(default=None)
    toss_token_path: str = Field(default="/oauth2/token")
    toss_prices_path: str = Field(default="/api/v1/prices")
    toss_timeout_seconds: float = Field(default=10.0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator(
        "toss_client_id",
        "toss_client_secret",
        mode="before",
    )
    @classmethod
    def blank_optional_values_are_unset(cls, value):
        if value == "":
            return None
        return value


def get_settings() -> Settings:
    return Settings()


def normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg2://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return database_url


def database_kind(database_url: str) -> str:
    normalized = normalize_database_url(database_url)
    if normalized.startswith("sqlite"):
        return "sqlite"
    if normalized.startswith("postgresql"):
        return "postgresql"
    return "other"


def validate_runtime_settings(settings: Settings) -> None:
    if not settings.telegram_bot_token or "replace-with" in settings.telegram_bot_token:
        raise ValueError("TELEGRAM_BOT_TOKEN must be set before starting the bot")
    if settings.market_data_provider == "toss" and (
        not settings.toss_client_id or not settings.toss_client_secret
    ):
        raise ValueError(
            "TOSS_CLIENT_ID and TOSS_CLIENT_SECRET are required when MARKET_DATA_PROVIDER=toss"
        )
