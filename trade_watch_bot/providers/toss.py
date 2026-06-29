from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from trade_watch_bot.providers.base import MarketDataProvider, MarketQuote
from trade_watch_bot.settings import Settings
from trade_watch_bot.validation import normalize_market, normalize_symbol


@dataclass
class TossAccessToken:
    value: str
    expires_at: datetime

    def is_valid(self, now: datetime | None = None) -> bool:
        current_time = now or datetime.now(timezone.utc)
        return current_time < self.expires_at - timedelta(seconds=60)


class TossMarketDataProvider(MarketDataProvider):
    """HTTP provider for Toss market data.

    The provider keeps authentication, request construction, and response
    parsing separate so it can be unit-tested without live credentials.
    """

    def __init__(
        self,
        settings: Settings,
        http_client: Any | None = None,
    ) -> None:
        self.base_url = settings.toss_api_base_url.rstrip("/")
        self.client_id = settings.toss_client_id
        self.client_secret = settings.toss_client_secret
        self.token_path = settings.toss_token_path
        self.prices_path = settings.toss_prices_path
        self.timeout_seconds = settings.toss_timeout_seconds
        self.http_client = http_client or httpx.Client()
        self._access_token: TossAccessToken | None = None

    def get_price(self, market: str, symbol: str) -> MarketQuote:
        normalized_market = normalize_market(market)
        normalized_symbol = normalize_symbol(normalized_market, symbol)
        quotes = self.get_prices({(normalized_market, normalized_symbol)})
        quote = quotes.get((normalized_market, normalized_symbol))
        if quote is None:
            raise ValueError(f"Toss prices response did not include {normalized_symbol}")
        return quote

    def get_prices(self, market_symbols: set[tuple[str, str]]) -> dict[tuple[str, str], MarketQuote]:
        normalized_symbols = [
            (
                normalize_market(market),
                normalize_symbol(normalize_market(market), symbol),
            )
            for market, symbol in sorted(market_symbols)
        ]
        if not normalized_symbols:
            return {}
        if len(normalized_symbols) > 200:
            raise ValueError("Toss /api/v1/prices supports up to 200 symbols per request")

        response = self.http_client.get(
            self._prices_url(),
            headers={"Authorization": f"Bearer {self._get_access_token()}"},
            params={"symbols": ",".join(symbol for _, symbol in normalized_symbols)},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        return parse_toss_prices_response(response.json())

    def _token_url(self) -> str:
        path = self.token_path if self.token_path.startswith("/") else f"/{self.token_path}"
        return f"{self.base_url}{path}"

    def _prices_url(self) -> str:
        path = self.prices_path if self.prices_path.startswith("/") else f"/{self.prices_path}"
        return f"{self.base_url}{path}"

    def _get_access_token(self) -> str:
        if self._access_token and self._access_token.is_valid():
            return self._access_token.value
        self._access_token = self._issue_access_token()
        return self._access_token.value

    def _issue_access_token(self) -> TossAccessToken:
        if not self.client_id or not self.client_secret:
            raise RuntimeError(
                "TOSS_CLIENT_ID and TOSS_CLIENT_SECRET are required for TossMarketDataProvider"
            )

        response = self.http_client.post(
            self._token_url(),
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        return parse_toss_token_response(response.json())


def parse_toss_token_response(payload: Mapping[str, Any]) -> TossAccessToken:
    access_token = payload.get("access_token")
    token_type = payload.get("token_type")
    expires_in = payload.get("expires_in")
    if not access_token:
        raise ValueError("Toss token response did not include access_token")
    if token_type != "Bearer":
        raise ValueError("Toss token response token_type must be Bearer")
    try:
        expires_in_seconds = int(expires_in)
    except (TypeError, ValueError):
        raise ValueError("Toss token response did not include numeric expires_in") from None
    return TossAccessToken(
        value=str(access_token),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds),
    )


def parse_toss_prices_response(payload: Mapping[str, Any]) -> dict[tuple[str, str], MarketQuote]:
    result = payload.get("result")
    if not isinstance(result, list):
        raise ValueError("Toss prices response did not include result list")

    quotes: dict[tuple[str, str], MarketQuote] = {}
    for item in result:
        if not isinstance(item, Mapping):
            continue
        quote = _parse_price_item(item)
        quotes[(quote.market, quote.symbol)] = quote
    return quotes


def parse_toss_quote_response(
    market: str,
    symbol: str,
    payload: Mapping[str, Any],
) -> MarketQuote:
    normalized_market = normalize_market(market)
    normalized_symbol = normalize_symbol(normalized_market, symbol)
    quotes = parse_toss_prices_response(payload)
    quote = quotes.get((normalized_market, normalized_symbol))
    if quote is None:
        raise ValueError(f"Toss prices response did not include {normalized_symbol}")
    return quote


def _parse_price_item(item: Mapping[str, Any]) -> MarketQuote:
    raw_symbol = item.get("symbol")
    raw_price = item.get("lastPrice")
    if not raw_symbol:
        raise ValueError("Toss price item did not include symbol")
    if raw_price in (None, ""):
        raise ValueError("Toss price item did not include lastPrice price")

    symbol = str(raw_symbol).upper()
    market = _infer_market(symbol)
    return MarketQuote(
        market=market,
        symbol=normalize_symbol(market, symbol),
        name=symbol,
        current_price=_parse_decimal(raw_price),
        provider="toss",
    )


def _infer_market(symbol: str) -> str:
    if symbol.isdigit() and len(symbol) == 6:
        return "KR"
    return "US"


def _parse_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value).replace(",", ""))
    except (InvalidOperation, ValueError):
        raise ValueError("Toss quote response price was not numeric") from None
