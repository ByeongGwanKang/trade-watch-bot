import pytest

from trade_watch_bot.settings import (
    Settings,
    normalize_database_url,
    validate_runtime_settings,
)


def test_blank_optional_toss_values_are_treated_as_unset() -> None:
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        toss_client_id="",
        toss_client_secret="",
    )

    assert settings.toss_client_id is None
    assert settings.toss_client_secret is None


def test_market_data_provider_defaults_to_mock() -> None:
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="mock",
    )

    assert settings.market_data_provider == "mock"


def test_app_env_and_timezone_defaults_are_explicit() -> None:
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
    )

    assert settings.app_env == "development"
    assert settings.tz == "Asia/Seoul"


def test_postgres_url_alias_is_normalized_for_sqlalchemy() -> None:
    assert (
        normalize_database_url("postgres://user:pass@example.supabase.co:5432/postgres")
        == "postgresql+psycopg2://user:pass@example.supabase.co:5432/postgres"
    )
    assert (
        normalize_database_url("postgresql://user:pass@example.supabase.co:5432/postgres")
        == "postgresql+psycopg2://user:pass@example.supabase.co:5432/postgres"
    )


def test_runtime_settings_require_telegram_token() -> None:
    settings = Settings(
        telegram_bot_token="",
        database_url="sqlite:///./test.db",
    )

    with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
        validate_runtime_settings(settings)


def test_runtime_settings_require_toss_client_credentials_when_toss_provider_is_selected() -> None:
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="toss",
        toss_client_id=None,
        toss_client_secret=None,
    )

    with pytest.raises(ValueError, match="TOSS_CLIENT_ID"):
        validate_runtime_settings(settings)
