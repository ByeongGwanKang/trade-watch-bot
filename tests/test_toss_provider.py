from decimal import Decimal

import pytest

from trade_watch_bot.providers.factory import create_market_data_provider
from trade_watch_bot.providers.mock import MockMarketDataProvider
from trade_watch_bot.providers.toss import (
    TossMarketDataProvider,
    parse_toss_quote_response,
)
from trade_watch_bot.settings import Settings


class StubHttpClient:
    def __init__(self, payload):
        self.payload = payload
        self.requests = []

    def get(self, url, *, headers, params, timeout):
        self.requests.append(
            {
                "url": url,
                "headers": headers,
                "params": params,
                "timeout": timeout,
            }
        )
        return StubResponse(self.payload)


class StubResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_factory_uses_market_data_provider_setting() -> None:
    mock_settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="mock",
    )
    toss_settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="toss",
        toss_api_token="token",
    )

    assert isinstance(create_market_data_provider(mock_settings), MockMarketDataProvider)
    assert isinstance(create_market_data_provider(toss_settings), TossMarketDataProvider)


def test_parse_toss_quote_response_accepts_flat_payload() -> None:
    quote = parse_toss_quote_response(
        "US",
        "AAPL",
        {
            "symbol": "AAPL",
            "name": "Apple Inc.",
            "price": "212.34",
        },
    )

    assert quote.market == "US"
    assert quote.symbol == "AAPL"
    assert quote.name == "Apple Inc."
    assert quote.current_price == Decimal("212.34")
    assert quote.provider == "toss"


def test_parse_toss_quote_response_accepts_nested_payload() -> None:
    quote = parse_toss_quote_response(
        "KR",
        "005930",
        {
            "data": {
                "code": "005930",
                "stockName": "Samsung Electronics",
                "currentPrice": 72000,
            }
        },
    )

    assert quote.market == "KR"
    assert quote.symbol == "005930"
    assert quote.name == "Samsung Electronics"
    assert quote.current_price == Decimal("72000")


def test_parse_toss_quote_response_rejects_missing_price() -> None:
    with pytest.raises(ValueError, match="price"):
        parse_toss_quote_response("US", "AAPL", {"symbol": "AAPL"})


def test_toss_provider_builds_authenticated_quote_request() -> None:
    client = StubHttpClient(
        {
            "data": {
                "symbol": "AAPL",
                "name": "Apple Inc.",
                "currentPrice": "212.34",
            }
        }
    )
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="toss",
        toss_api_base_url="https://example.toss.test",
        toss_api_token="secret-token",
        toss_quote_path="/v1/quotes",
    )

    provider = TossMarketDataProvider(settings=settings, http_client=client)
    quote = provider.get_price("US", "aapl")

    assert quote.current_price == Decimal("212.34")
    assert client.requests == [
        {
            "url": "https://example.toss.test/v1/quotes",
            "headers": {"Authorization": "Bearer secret-token"},
            "params": {"market": "US", "symbol": "AAPL"},
            "timeout": 10.0,
        }
    ]


def test_toss_provider_requires_api_token() -> None:
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="toss",
        toss_api_base_url="https://example.toss.test",
        toss_api_token=None,
    )
    provider = TossMarketDataProvider(settings=settings, http_client=StubHttpClient({}))

    with pytest.raises(RuntimeError, match="TOSS_API_TOKEN"):
        provider.get_price("US", "AAPL")
