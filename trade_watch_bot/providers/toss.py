from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from trade_watch_bot.providers.base import MarketDataProvider, MarketQuote
from trade_watch_bot.settings import Settings
from trade_watch_bot.validation import normalize_market, normalize_symbol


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
        self.api_token = settings.toss_api_token
        self.quote_path = settings.toss_quote_path
        self.timeout_seconds = settings.toss_timeout_seconds
        self.http_client = http_client or httpx.Client()

    def get_price(self, market: str, symbol: str) -> MarketQuote:
        normalized_market = normalize_market(market)
        normalized_symbol = normalize_symbol(normalized_market, symbol)
        response = self.http_client.get(
            self._quote_url(),
            headers=self._headers(),
            params={"market": normalized_market, "symbol": normalized_symbol},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        return parse_toss_quote_response(
            normalized_market,
            normalized_symbol,
            response.json(),
        )

    def _quote_url(self) -> str:
        path = self.quote_path if self.quote_path.startswith("/") else f"/{self.quote_path}"
        return f"{self.base_url}{path}"

    def _headers(self) -> dict[str, str]:
        if not self.api_token:
            raise RuntimeError("TOSS_API_TOKEN is required for TossMarketDataProvider")
        return {"Authorization": f"Bearer {self.api_token}"}


def parse_toss_quote_response(
    market: str,
    symbol: str,
    payload: Mapping[str, Any],
) -> MarketQuote:
    normalized_market = normalize_market(market)
    normalized_symbol = normalize_symbol(normalized_market, symbol)
    data = _extract_quote_payload(payload)
    raw_price = _first_present(
        data,
        "currentPrice",
        "current_price",
        "price",
        "close",
        "last",
    )
    if raw_price is None:
        raise ValueError("Toss quote response did not include a price")

    raw_symbol = _first_present(data, "symbol", "code", "ticker") or normalized_symbol
    raw_name = _first_present(data, "name", "stockName", "companyName") or normalized_symbol

    return MarketQuote(
        market=normalized_market,
        symbol=normalize_symbol(normalized_market, str(raw_symbol)),
        name=str(raw_name),
        current_price=_parse_decimal(raw_price),
        provider="toss",
    )


def _extract_quote_payload(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    data = payload.get("data")
    if isinstance(data, Mapping):
        return data
    quote = payload.get("quote")
    if isinstance(quote, Mapping):
        return quote
    return payload


def _first_present(payload: Mapping[str, Any], *keys: str) -> Any | None:
    for key in keys:
        value = payload.get(key)
        if value not in (None, ""):
            return value
    return None


def _parse_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value).replace(",", ""))
    except (InvalidOperation, ValueError):
        raise ValueError("Toss quote response price was not numeric") from None
