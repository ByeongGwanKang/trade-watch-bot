from decimal import Decimal

import pytest

from trade_watch_bot.providers.factory import create_market_data_provider
from trade_watch_bot.providers.mock import MockMarketDataProvider
from trade_watch_bot.providers.toss import (
    TossMarketDataProvider,
    parse_toss_prices_response,
    parse_toss_quote_response,
)
from trade_watch_bot.settings import Settings


class StubHttpClient:
    def __init__(self, get_payload=None, post_payload=None):
        self.get_payload = get_payload
        self.post_payload = post_payload
        self.requests = []

    def get(self, url, *, headers, params, timeout):
        self.requests.append(
            {
                "method": "GET",
                "url": url,
                "headers": headers,
                "params": params,
                "timeout": timeout,
            }
        )
        return StubResponse(self.get_payload)

    def post(self, url, *, data, headers, timeout):
        self.requests.append(
            {
                "method": "POST",
                "url": url,
                "data": data,
                "headers": headers,
                "timeout": timeout,
            }
        )
        return StubResponse(self.post_payload)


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
        toss_client_id="client-id",
        toss_client_secret="client-secret",
    )

    assert isinstance(create_market_data_provider(mock_settings), MockMarketDataProvider)
    assert isinstance(create_market_data_provider(toss_settings), TossMarketDataProvider)


def test_parse_toss_prices_response_accepts_official_payload() -> None:
    quotes = parse_toss_prices_response(
        {
            "result": [
                {
                    "symbol": "AAPL",
                    "timestamp": "2026-03-25T22:30:00.456+09:00",
                    "lastPrice": "185.70",
                    "currency": "USD",
                },
                {
                    "symbol": "005930",
                    "timestamp": "2026-03-25T09:30:00.123+09:00",
                    "lastPrice": "72000",
                    "currency": "KRW",
                },
            ]
        }
    )

    assert quotes[("US", "AAPL")].current_price == Decimal("185.70")
    assert quotes[("KR", "005930")].current_price == Decimal("72000")
    assert quotes[("US", "AAPL")].provider == "toss"


def test_parse_toss_quote_response_selects_one_symbol_from_official_payload() -> None:
    quote = parse_toss_quote_response(
        "KR",
        "005930",
        {
            "result": [
                {
                    "symbol": "005930",
                    "timestamp": "2026-03-25T09:30:00.123+09:00",
                    "lastPrice": "72000",
                    "currency": "KRW",
                }
            ]
        },
    )

    assert quote.market == "KR"
    assert quote.symbol == "005930"
    assert quote.name == "005930"
    assert quote.current_price == Decimal("72000")


def test_parse_toss_quote_response_rejects_missing_price() -> None:
    with pytest.raises(ValueError, match="price"):
        parse_toss_quote_response("US", "AAPL", {"result": [{"symbol": "AAPL"}]})


def test_toss_provider_issues_oauth_token_and_requests_official_prices_endpoint() -> None:
    client = StubHttpClient(
        post_payload={
            "access_token": "issued-access-token",
            "token_type": "Bearer",
            "expires_in": 86400,
        },
        get_payload={
            "result": [
                {
                    "symbol": "AAPL",
                    "timestamp": "2026-03-25T22:30:00.456+09:00",
                    "lastPrice": "212.34",
                    "currency": "USD",
                }
            ]
        },
    )
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="toss",
        toss_api_base_url="https://openapi.tossinvest.com",
        toss_client_id="client-id",
        toss_client_secret="client-secret",
    )

    provider = TossMarketDataProvider(settings=settings, http_client=client)
    quote = provider.get_price("US", "aapl")

    assert quote.current_price == Decimal("212.34")
    assert client.requests == [
        {
            "method": "POST",
            "url": "https://openapi.tossinvest.com/oauth2/token",
            "data": {
                "grant_type": "client_credentials",
                "client_id": "client-id",
                "client_secret": "client-secret",
            },
            "headers": {"Content-Type": "application/x-www-form-urlencoded"},
            "timeout": 10.0,
        },
        {
            "method": "GET",
            "url": "https://openapi.tossinvest.com/api/v1/prices",
            "headers": {"Authorization": "Bearer issued-access-token"},
            "params": {"symbols": "AAPL"},
            "timeout": 10.0,
        },
    ]


def test_toss_provider_reuses_cached_oauth_token() -> None:
    client = StubHttpClient(
        post_payload={
            "access_token": "issued-access-token",
            "token_type": "Bearer",
            "expires_in": 86400,
        },
        get_payload={
            "result": [
                {
                    "symbol": "AAPL",
                    "timestamp": "2026-03-25T22:30:00.456+09:00",
                    "lastPrice": "212.34",
                    "currency": "USD",
                }
            ]
        },
    )
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="toss",
        toss_api_base_url="https://openapi.tossinvest.com",
        toss_client_id="client-id",
        toss_client_secret="client-secret",
    )

    provider = TossMarketDataProvider(settings=settings, http_client=client)
    provider.get_price("US", "AAPL")
    provider.get_price("US", "AAPL")

    assert [request["method"] for request in client.requests].count("POST") == 1


def test_toss_provider_can_batch_request_up_to_official_prices_endpoint() -> None:
    client = StubHttpClient(
        post_payload={
            "access_token": "issued-access-token",
            "token_type": "Bearer",
            "expires_in": 86400,
        },
        get_payload={
            "result": [
                {
                    "symbol": "AAPL",
                    "timestamp": "2026-03-25T22:30:00.456+09:00",
                    "lastPrice": "212.34",
                    "currency": "USD",
                },
                {
                    "symbol": "MSFT",
                    "timestamp": "2026-03-25T22:30:00.456+09:00",
                    "lastPrice": "415.00",
                    "currency": "USD",
                },
            ]
        },
    )
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="toss",
        toss_api_base_url="https://openapi.tossinvest.com",
        toss_client_id="client-id",
        toss_client_secret="client-secret",
    )

    provider = TossMarketDataProvider(settings=settings, http_client=client)
    quotes = provider.get_prices({("US", "AAPL"), ("US", "MSFT")})

    assert quotes[("US", "AAPL")].current_price == Decimal("212.34")
    assert quotes[("US", "MSFT")].current_price == Decimal("415.00")
    assert client.requests[-1]["params"] == {"symbols": "AAPL,MSFT"}


def test_toss_provider_requires_client_credentials() -> None:
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="toss",
        toss_api_base_url="https://openapi.tossinvest.com",
        toss_client_id=None,
        toss_client_secret=None,
    )
    provider = TossMarketDataProvider(settings=settings, http_client=StubHttpClient({}))

    with pytest.raises(RuntimeError, match="TOSS_CLIENT_ID"):
        provider.get_price("US", "AAPL")


def test_toss_provider_rejects_invalid_token_response() -> None:
    client = StubHttpClient(post_payload={"token_type": "Bearer", "expires_in": 86400})
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="toss",
        toss_api_base_url="https://openapi.tossinvest.com",
        toss_client_id="client-id",
        toss_client_secret="client-secret",
    )
    provider = TossMarketDataProvider(settings=settings, http_client=client)

    with pytest.raises(ValueError, match="access_token"):
        provider.get_price("US", "AAPL")


def test_toss_provider_rejects_too_many_batch_symbols() -> None:
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
        market_data_provider="toss",
        toss_api_base_url="https://openapi.tossinvest.com",
        toss_client_id="client-id",
        toss_client_secret="client-secret",
    )
    provider = TossMarketDataProvider(settings=settings, http_client=StubHttpClient({}))

    symbols = {("US", f"A{i}") for i in range(201)}
    with pytest.raises(ValueError, match="200"):
        provider.get_prices(symbols)
